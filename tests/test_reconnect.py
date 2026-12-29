"""Reconnect lifecycle, backoff, locking, and no recursive status query."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock

from zhong_hong_b17_hvac.hub import BACKOFF_SECONDS, ZhongHongGateway


class FakeSocket:
    def __init__(self) -> None:
        self.closed = False
        self.shutdown_called = False
        self.sent: list[bytes] = []
        self.timeout = None

    def settimeout(self, value) -> None:
        self.timeout = value

    def send(self, data: bytes) -> None:
        if self.closed:
            raise OSError("closed")
        self.sent.append(data)

    def recv(self, _size: int) -> bytes:
        return b""

    def shutdown(self, _how) -> None:
        self.shutdown_called = True

    def close(self) -> None:
        self.closed = True

    def setsockopt(self, *_args) -> None:
        return None

    def connect(self, *_args) -> None:
        return None


def test_old_socket_is_closed_before_clearing() -> None:
    sockets: list[FakeSocket] = []

    def factory() -> FakeSocket:
        sock = FakeSocket()
        sockets.append(sock)
        return sock

    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=factory)
    assert gw.open_socket() is sockets[0]
    gw._close_socket_locked()
    assert sockets[0].shutdown_called is True
    assert sockets[0].closed is True
    assert gw.sock is None


def test_open_socket_does_not_query_all_status() -> None:
    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=lambda: FakeSocket())
    gw.query_all_status = MagicMock()  # type: ignore[method-assign]
    gw._listening = True
    assert gw.open_socket() is not None
    gw.query_all_status.assert_not_called()


def test_exponential_backoff_caps_at_30_seconds() -> None:
    clock = {"now": 100.0}

    def monotonic() -> float:
        return clock["now"]

    def factory() -> FakeSocket:
        raise OSError(113, "Host is unreachable")

    gw = ZhongHongGateway(
        "127.0.0.1",
        9999,
        1,
        socket_factory=factory,
        monotonic=monotonic,
        sleeper=lambda _delay: None,
    )
    delays = []
    for _ in range(5):
        assert gw.open_socket() is None
        delays.append(gw._next_retry_at - clock["now"])
        clock["now"] = gw._next_retry_at
    assert delays[0] == BACKOFF_SECONDS[0]
    assert delays[1] == BACKOFF_SECONDS[1]
    assert delays[2] == BACKOFF_SECONDS[2]
    assert delays[3] == BACKOFF_SECONDS[3]
    assert delays[4] == BACKOFF_SECONDS[3]


def test_backoff_blocks_immediate_retry() -> None:
    clock = {"now": 10.0}
    attempts = {"count": 0}

    def factory() -> FakeSocket:
        attempts["count"] += 1
        raise OSError("timed out")

    gw = ZhongHongGateway(
        "127.0.0.1",
        9999,
        1,
        socket_factory=factory,
        monotonic=lambda: clock["now"],
    )
    assert gw.open_socket() is None
    assert gw.open_socket() is None
    assert attempts["count"] == 1
    clock["now"] += BACKOFF_SECONDS[0]
    assert gw.open_socket() is None
    assert attempts["count"] == 2


def test_lock_serializes_concurrent_open_and_close() -> None:
    created = []

    def factory() -> FakeSocket:
        sock = FakeSocket()
        created.append(sock)
        return sock

    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=factory)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(20):
                gw.open_socket()
                with gw._lock:
                    gw._close_socket_locked()
        except BaseException as err:  # noqa: BLE001
            errors.append(err)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert gw.sock is None
    assert all(sock.closed for sock in created)


def test_empty_recv_closes_socket_and_records_disconnect() -> None:
    sock = FakeSocket()
    gw = ZhongHongGateway(
        "127.0.0.1",
        9999,
        1,
        socket_factory=lambda: sock,
        sleeper=lambda _delay: None,
    )
    gw.open_socket()
    assert gw._recv_chunk() is None
    assert sock.closed is True
    assert gw.sock is None
    assert any(event["kind"] == "disconnect" for event in gw.snapshot_events())


def test_send_is_not_blocked_by_recv() -> None:
    started = threading.Event()
    release = threading.Event()

    class BlockingSocket(FakeSocket):
        def recv(self, _size: int) -> bytes:
            started.set()
            release.wait(timeout=2)
            raise TimeoutError()

    sock = BlockingSocket()
    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=lambda: sock)
    gw.open_socket()

    def _recv() -> None:
        gw._recv_chunk()

    thread = threading.Thread(target=_recv)
    thread.start()
    assert started.wait(timeout=1)
    send_done = threading.Event()

    def _send() -> None:
        gw.query_all_status()
        send_done.set()

    sender = threading.Thread(target=_send)
    sender.start()
    assert send_done.wait(timeout=0.5)
    release.set()
    thread.join(timeout=1)
    sender.join(timeout=1)
    assert sock.sent


def test_send_error_does_not_recurse_into_query() -> None:
    sock = FakeSocket()

    def boom(_data: bytes) -> None:
        raise BrokenPipeError("pipe")

    sock.send = boom  # type: ignore[method-assign]
    gw = ZhongHongGateway(
        "127.0.0.1",
        9999,
        1,
        socket_factory=lambda: sock,
        sleeper=lambda _delay: None,
    )
    gw.query_all_status = MagicMock(wraps=gw.query_all_status)  # type: ignore[method-assign]
    gw.open_socket()
    # Direct send path: a failed query should close the socket without recursion.
    original = ZhongHongGateway.query_all_status
    gw.query_all_status = original.__get__(gw, ZhongHongGateway)  # type: ignore[method-assign]
    assert gw.query_all_status() is False
    assert gw.sock is None
