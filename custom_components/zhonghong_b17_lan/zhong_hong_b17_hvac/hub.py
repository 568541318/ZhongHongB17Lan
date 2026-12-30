"""TCP hub for a ZhongHong B17 LAN gateway."""

from __future__ import annotations

import contextlib
import logging
import socket
import time
from collections import defaultdict, deque
from collections.abc import Callable
from sys import platform
from threading import Lock, Thread
from typing import Any

import attr

from . import helper, protocol
from .helper import FrameBuffer

logger = logging.getLogger(__name__)

SOCKET_BUFSIZE = 1024
BACKOFF_SECONDS = (2, 5, 10, 30)
EVENT_BUFFER_SIZE = 50
FRAME_BUFFER_SIZE = 50
TCP_KEEPIDLE = 30
TCP_KEEPINTVL = 10
TCP_KEEPCNT = 3


class ZhongHongGateway:
    """Persistent TCP client for one B17 gateway."""

    def __init__(
        self,
        ip_addr: str,
        port: int,
        gw_addr: int,
        *,
        enable_ascii_fault_query: bool = False,
        socket_factory: Callable[[], socket.socket] | None = None,
        monotonic: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.gw_addr = gw_addr
        self.ip_addr = ip_addr
        self.port = port
        self.enable_ascii_fault_query = enable_ascii_fault_query
        self.sock: socket.socket | None = None
        self.ac_callbacks: dict[protocol.AcAddr, list[Callable]] = defaultdict(list)
        self.devices: dict[tuple[int, int], Any] = {}
        self._listening = False
        self._threads: list[Thread] = []
        self._lock = Lock()
        self._rx = FrameBuffer()
        self._socket_factory = socket_factory
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleeper or time.sleep

        self.connected = False
        self.reconnect_count = 0
        self.last_error: str | None = None
        self.last_rx_ts: float | None = None
        self.last_tx_ts: float | None = None
        self._backoff_index = 0
        self._next_retry_at = 0.0
        self._needs_resync = False
        self._ascii_faults: dict[tuple[int, int], str] = {}
        self._ascii_fault_replies = 0
        self._online_callbacks: list[Callable] = []
        self._event_callbacks: list[Callable] = []

        self.event_log: deque[dict[str, Any]] = deque(maxlen=EVENT_BUFFER_SIZE)
        self.raw_frames: deque[dict[str, Any]] = deque(maxlen=FRAME_BUFFER_SIZE)

    def add_event_callback(self, func: Callable) -> None:
        self._event_callbacks.append(func)

    def add_online_callback(self, func: Callable) -> None:
        self._online_callbacks.append(func)

    def snapshot_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.event_log)

    def snapshot_frames(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.raw_frames)

    def connection_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "connected": self.connected,
                "reconnect_count": self.reconnect_count,
                "last_error": self.last_error,
                "last_rx_ts": self.last_rx_ts,
                "last_tx_ts": self.last_tx_ts,
                "backoff_index": self._backoff_index,
                "next_retry_at": self._next_retry_at,
                "listening": self._listening,
                "rx_buffer_bytes": len(self._rx),
            }

    def _record_event(self, kind: str, message: str, **extra: Any) -> None:
        event = {
            "ts": time.time(),
            "kind": kind,
            "message": message,
            **extra,
        }
        self.event_log.append(event)
        for func in list(self._event_callbacks):
            try:
                func(event)
            except Exception:  # noqa: BLE001 - never break the listen thread
                logger.debug("event callback failed", exc_info=True)

    def _record_frame(self, direction: str, frame: bytes) -> None:
        item = {
            "ts": time.time(),
            "direction": direction,
            "hex": protocol.bytes_hex(frame),
            "length": len(frame),
            "fault_byte_indexes": helper.fault_byte_indexes(frame),
        }
        self.raw_frames.append(item)

    def _create_socket(self) -> socket.socket:
        if self._socket_factory is not None:
            return self._socket_factory()
        logger.debug("Opening socket to (%s, %s)", self.ip_addr, self.port)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if platform in ("linux", "linux2"):
            if hasattr(socket, "TCP_KEEPIDLE"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, TCP_KEEPIDLE)
            if hasattr(socket, "TCP_KEEPINTVL"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, TCP_KEEPINTVL)
            if hasattr(socket, "TCP_KEEPCNT"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, TCP_KEEPCNT)
        elif platform == "darwin":
            if hasattr(socket, "TCP_KEEPALIVE"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPALIVE, TCP_KEEPIDLE)
        sock.settimeout(10.0)
        sock.connect((self.ip_addr, self.port))
        # Keep a finite timeout so a concurrent send cannot leave recv blocked forever.
        sock.settimeout(5.0)
        return sock

    def _close_socket_locked(self) -> None:
        sock = self.sock
        self.connected = False
        self._rx.clear()
        if sock is None:
            self.sock = None
            return
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            sock.close()
        self.sock = None

    def _schedule_backoff_locked(self, error: str) -> None:
        delay = BACKOFF_SECONDS[min(self._backoff_index, len(BACKOFF_SECONDS) - 1)]
        self._backoff_index = min(self._backoff_index + 1, len(BACKOFF_SECONDS) - 1)
        self._next_retry_at = self._monotonic() + delay
        self.last_error = error
        logger.error(
            "Gateway %s:%s unavailable (%s); retry in %ss",
            self.ip_addr,
            self.port,
            error,
            delay,
        )

    def open_socket(self) -> socket.socket | None:
        """Open the TCP socket if needed. Does not query device status."""
        with self._lock:
            return self._open_socket_locked()

    def _open_socket_locked(self) -> socket.socket | None:
        if self.sock is not None:
            return self.sock
        now = self._monotonic()
        if now < self._next_retry_at:
            return None
        try:
            self.sock = self._create_socket()
        except OSError as err:
            self.sock = None
            self.connected = False
            self._schedule_backoff_locked(str(err))
            self._record_event("reconnect_failed", str(err))
            return None

        was_reconnect = self.reconnect_count > 0 or self.last_error is not None
        self.connected = True
        self._backoff_index = 0
        self._next_retry_at = 0.0
        self.last_error = None
        if was_reconnect or self._listening:
            self.reconnect_count += 1
            self._needs_resync = True
            self._record_event(
                "reconnected",
                f"socket connected to {self.ip_addr}:{self.port}",
                reconnect_count=self.reconnect_count,
            )
        else:
            self._record_event(
                "connected", f"socket connected to {self.ip_addr}:{self.port}"
            )
        return self.sock

    def add_status_callback(self, ac_addr: protocol.AcAddr, func: Callable) -> None:
        logger.debug("%s adding status callback", ac_addr)
        self.ac_callbacks[ac_addr].append(func)

    def add_device(self, device: Any) -> None:
        logger.debug("device %s add to hub %s", device.ac_addr, self.gw_addr)
        self.devices[attr.astuple(device.ac_addr)] = device

    def get_device(self, addr: protocol.AcAddr) -> Any:
        return self.devices.get(attr.astuple(addr))

    def query_status(self, ac_addr: protocol.AcAddr) -> bool:
        message = protocol.AcData()
        message.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS.value,
            protocol.CtlStatus.ONE.value,
            1,
        )
        message.add(ac_addr)
        return self.send(message)

    def send(self, ac_data: protocol.AcData) -> bool:
        payload = ac_data.encode()
        with self._lock:
            if self.sock is None and not self._open_socket_locked():
                return False
            sock = self.sock
        if sock is None:
            return False
        try:
            logger.debug("send >> %s", ac_data.hex())
            sock.send(payload)
        except OSError as err:
            logger.error(
                "Send error to gateway %s:%s: %s", self.ip_addr, self.port, err
            )
            with self._lock:
                if self.sock is sock:
                    self._close_socket_locked()
                    self._schedule_backoff_locked(str(err))
                    self._record_event("disconnect", f"send failed: {err}")
            return False
        with self._lock:
            self.last_tx_ts = time.time()
            self._record_frame("tx", payload)
        return True

    def _recv_chunk(self) -> bytes | None:
        with self._lock:
            sock = self.sock
        if sock is None:
            return None
        try:
            data = sock.recv(SOCKET_BUFSIZE)
        except TimeoutError:
            return None
        except OSError as err:
            logger.debug("Connection lost during recv: %s", err)
            with self._lock:
                self._close_socket_locked()
                self._schedule_backoff_locked(str(err))
                self._record_event("disconnect", f"recv failed: {err}")
            return None

        if data == b"":
            logger.warning("Received empty data, connection closed by peer")
            with self._lock:
                self._close_socket_locked()
                self._schedule_backoff_locked("peer closed connection")
                self._record_event("disconnect", "Received empty data")
            return None
        return data

    def _wait_for_backoff(self) -> None:
        with self._lock:
            remaining = self._next_retry_at - self._monotonic()
        if remaining > 0:
            self._sleep(min(remaining, 1.0))

    def _ensure_connected(self) -> bool:
        if self.open_socket():
            if self._needs_resync:
                self._needs_resync = False
                self.query_all_status()
                if self.enable_ascii_fault_query:
                    self.query_ascii_faults()
            return True
        self._wait_for_backoff()
        return False

    def thread_main(self) -> None:
        while self._listening:
            try:
                if not self._ensure_connected():
                    continue
                data = self._recv_chunk()
                if not data:
                    continue
                self.last_rx_ts = time.time()
                frames = self._rx.feed(data)
                for frame in frames:
                    self._handle_frame(frame)
            except Exception as err:  # noqa: BLE001
                logger.error("Unexpected error in thread_main: %s", err, exc_info=True)
                self._sleep(1)

    def _handle_frame(self, frame: bytes) -> None:
        logger.debug("recv data << %s", protocol.bytes_debug_str(frame))
        self._record_frame("rx", frame)
        try:
            ac_data = helper.parse_data(frame)
        except Exception as err:  # noqa: BLE001
            logger.debug("Failed to parse frame %s: %s", frame.hex(), err)
            return
        self._dispatch_ac_data(ac_data)

    def _dispatch_ac_data(self, ac_data: protocol.AcData) -> None:
        if ac_data.func_code == protocol.FuncCode.STATUS:
            if ac_data.ctl_code == protocol.CtlStatus.ONLINE:
                discovered = []
                for payload in ac_data:
                    if isinstance(payload, protocol.AcOnline):
                        discovered.append(
                            (payload.addr_out, payload.addr_in, payload.online_status)
                        )
                for func in list(self._online_callbacks):
                    func(discovered)
                return

            if ac_data.ctl_code == protocol.CtlStatus.FAULT:
                self._handle_ascii_faults(ac_data)
                return

            for payload in ac_data:
                if not isinstance(payload, protocol.AcStatus):
                    continue
                logger.debug("get payload << %s", payload)
                previous = None
                device = self.get_device(payload.ac_addr)
                if device is not None:
                    previous = device.error_code
                for func in self.ac_callbacks[payload.ac_addr]:
                    func(payload)
                self._maybe_record_fault(payload, previous)
            return

        if ac_data.func_code in (
            protocol.FuncCode.CTL_POWER,
            protocol.FuncCode.CTL_TEMPERATURE,
            protocol.FuncCode.CTL_OPERATION,
            protocol.FuncCode.CTL_FAN_MODE,
        ):
            header = ac_data.header
            for payload in ac_data:
                device = self.get_device(payload)
                if device:
                    device.set_attr(header.func_code, header.ctl_code)

    def _maybe_record_fault(
        self, payload: protocol.AcStatus, previous: int | None
    ) -> None:
        current = payload.error_code
        addr = f"{payload.addr_out:02d}-{payload.addr_in:02d}"
        if current and current != previous:
            self._record_event(
                "fault",
                f"{addr} fault 0x{current:02X}",
                addr_out=payload.addr_out,
                addr_in=payload.addr_in,
                error_code=current,
            )
        elif previous and not current:
            self._record_event(
                "recover",
                f"{addr} recovered",
                addr_out=payload.addr_out,
                addr_in=payload.addr_in,
                error_code=current,
            )

    def ascii_fault_reply_count(self) -> int:
        """Return how many 0x50/0x04 replies have been handled."""
        with self._lock:
            return self._ascii_fault_replies

    def wait_for_ascii_fault_reply(self, before: int, timeout: float = 3.0) -> bool:
        """Wait until a 0x50/0x04 reply arrives, or return False on timeout."""
        deadline = self._monotonic() + timeout
        while self._monotonic() < deadline:
            if self.ascii_fault_reply_count() > before:
                return True
            self._sleep(0.05)
        return self.ascii_fault_reply_count() > before

    def _handle_ascii_faults(self, ac_data: protocol.AcData) -> None:
        handled = False
        for payload in ac_data:
            if not isinstance(payload, protocol.AcAsciiFault):
                continue
            handled = True
            key = (payload.addr_out, payload.addr_in)
            code = protocol.normalize_ascii_fault(payload.ascii_code)
            self._ascii_faults[key] = code or ""
            device = self.get_device(payload.ac_addr)
            if device is not None:
                device.set_ascii_fault(code)
            if code:
                self._record_event(
                    "ascii_fault",
                    f"{payload.addr_out:02d}-{payload.addr_in:02d} ASCII {code}",
                    addr_out=payload.addr_out,
                    addr_in=payload.addr_in,
                    ascii_fault=code,
                )
        if handled:
            with self._lock:
                self._ascii_fault_replies += 1

    def start_listen(self) -> bool:
        if self._listening:
            logger.info("Hub %s is listening", self.gw_addr)
            return True
        if self.sock is None:
            self.open_socket()
        self._listening = True
        thread = Thread(target=self.thread_main, args=(), daemon=True)
        self._threads.append(thread)
        thread.start()
        logger.info("Start message listen thread %s", thread.ident)
        return True

    def stop_listen(self) -> None:
        logger.debug("Stopping hub %s", self.gw_addr)
        self._listening = False
        with self._lock:
            self._close_socket_locked()
        for thread in list(self._threads):
            if thread.is_alive() and thread is not Thread.current_thread():
                thread.join(timeout=2)
        self._threads.clear()

    def _collect_response_frames(self, timeout: float = 3.0) -> list[bytes]:
        deadline = self._monotonic() + timeout
        collected: list[bytes] = []
        while self._monotonic() < deadline:
            data = self._recv_chunk()
            if data:
                collected.extend(self._rx.feed(data))
                if collected:
                    return collected
            else:
                self._sleep(0.05)
        return collected

    def discovery_ac(self) -> list[tuple[int, int]]:
        if self._listening:
            raise RuntimeError("discovery_ac requires the listen thread to be stopped")
        if self.sock is None and not self.open_socket():
            return []

        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS,
            protocol.CtlStatus.ONLINE,
            protocol.CtlStatus.ALL,
        )
        request_data.add(protocol.AcAddr(0xFF, 0xFF))

        ret: list[tuple[int, int]] = []
        for _ in range(5):
            logger.debug("send discovery request: %s", request_data.hex())
            if not self.send(request_data):
                continue
            for frame in self._collect_response_frames():
                try:
                    ac_data = helper.parse_data(frame)
                except Exception:  # noqa: BLE001
                    continue
                if ac_data.header.func_code != protocol.FuncCode.STATUS:
                    continue
                if ac_data.ctl_code != protocol.CtlStatus.ONLINE:
                    continue
                for ac_online in ac_data:
                    if isinstance(ac_online, protocol.AcOnline):
                        ret.append((ac_online.addr_out, ac_online.addr_in))
                if ret:
                    return ret
        return ret

    def query_all_status(self) -> bool:
        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS,
            protocol.CtlStatus.ALL,
            protocol.CtlStatus.ALL,
        )
        request_data.add(
            protocol.AcAddr(protocol.CtlStatus.ALL, protocol.CtlStatus.ALL)
        )
        return self.send(request_data)

    def query_online(self) -> bool:
        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS,
            protocol.CtlStatus.ONLINE,
            protocol.CtlStatus.ALL,
        )
        request_data.add(protocol.AcAddr(0xFF, 0xFF))
        return self.send(request_data)

    def query_ascii_faults(self, *, force: bool = False) -> bool:
        """Send experimental GW 50 04 FF FF FF CS. Safe to ignore on failure.

        Periodic polling stays gated by enable_ascii_fault_query. A one-shot
        panel query can pass force=True without enabling the periodic probe.
        """
        if not force and not self.enable_ascii_fault_query:
            return False
        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS,
            protocol.CtlStatus.FAULT,
            protocol.CtlStatus.ALL,
        )
        request_data.add(protocol.AcAddr(0xFF, 0xFF))
        try:
            return self.send(request_data)
        except Exception as err:  # noqa: BLE001
            logger.debug("ASCII fault query failed: %s", err)
            return False
