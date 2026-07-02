"""Library to handle connection with ZhongHong Gateway."""

import logging
import socket
import time
from collections import defaultdict
from sys import platform
from threading import Thread
from typing import Callable, DefaultDict, List

import attr

from . import helper, protocol

logger = logging.getLogger(__name__)

SOCKET_BUFSIZE = 1024


class ZhongHongGateway:
    def __init__(self, ip_addr: str, port: int, gw_addr: int):
        self.gw_addr = gw_addr
        self.ip_addr = ip_addr
        self.port = port
        self.sock = None
        self.ac_callbacks = defaultdict(
            list
        )  # type DefaultDict[protocol.AcAddr, List[Callable]]
        self.devices = {}
        self._listening = False
        self._threads = []
        self.max_retry = 5

    def __get_socket(self) -> socket.socket:
        logger.debug("Opening socket to (%s, %s)", self.ip_addr, self.port)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if platform in ("linux", "linux2"):
            s.setsockopt(
                socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 1
            )  # pylint: disable=E1101
        if platform in ("darwin", "linux", "linux2"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 3)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 5)
        
        s.settimeout(10.0)
        s.connect((self.ip_addr, self.port))
        s.settimeout(None)
        return s

    def open_socket(self):
        if self.sock:
            try:
                # 修改处：确保彻底关闭旧连接并释放资源
                self.sock.shutdown(socket.SHUT_RDWR)
                self.sock.close()
            except Exception:
                pass
            self.sock = None
            time.sleep(1)

        try:
            self.sock = self.__get_socket()
            # 修改处：重连成功后，主动查询一次所有设备状态，确保数据同步
            if self.sock and self._listening:
                logger.info("Socket reconnected, querying all status...")
                self.query_all_status()
            return self.sock
        except (socket.timeout, OSError) as e:
            logger.error("Failed to open socket to %s:%s: %s", self.ip_addr, self.port, e)
            self.sock = None
            return None

    def add_status_callback(self, ac_addr: protocol.AcAddr, func: Callable) -> None:
        logger.debug("%s adding status callback", ac_addr)
        self.ac_callbacks[ac_addr].append(func)

    def add_device(self, device) -> None:
        logger.debug("device %s add to hub %s", device.ac_addr, self.gw_addr)
        self.devices[attr.astuple(device.ac_addr)] = device

    def get_device(self, addr: protocol.AcAddr):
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

    def send(self, ac_data: protocol.AcData) -> None:
        def _send(retry_count):
            if not self.sock:
                if not self.open_socket():
                    return

            try:
                self.sock.settimeout(5.0)
                logger.debug("send >> %s", ac_data.hex())
                self.sock.send(ac_data.encode())
                self.sock.settimeout(None)

            except (socket.timeout, BrokenPipeError, ConnectionResetError, OSError) as e:
                # 修改处：捕获更多发送异常，强制触发重连
                logger.error("Send error to gateway %s:%s: %s", self.ip_addr, self.port, e)
                if retry_count < self.max_retry:
                    retry_count += 1
                    # 修改处：先置空 sock 确保 open_socket 重新建立连接
                    self.sock = None 
                    if self.open_socket():
                        _send(retry_count)

        _send(0)

    def _validate_data(self, data):
        if data is None:
            logger.error("No data in response from hub %s", data)
            return False

        return True

    def _get_data(self):
        if self.sock is None:
            if not self.open_socket():
                time.sleep(5)
                return None

        try:
            self.sock.settimeout(5.0)
            data = self.sock.recv(SOCKET_BUFSIZE)
            self.sock.settimeout(None)
            
            # 修改处：TCP 收到空数据表示连接已断开
            if data == b"":
                logger.warning("Received empty data, connection might be closed by peer.")
                self.sock = None
                self.open_socket()
                return None
                
            return data

        except socket.timeout:
            return None

        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            # 修改处：捕获更多连接断开异常
            logger.debug("Connection lost during recv")
            self.sock = None
            self.open_socket()

        except OSError as e:
            if e.errno == 9:
                logger.debug("OSError 9 raise, socket is closed")
            elif e.errno == 110:
                logger.error("Socket operation timed out (Errno 110)")
            else:
                logger.error("unknown error when recv", exc_info=e)
            self.sock = None
            self.open_socket()

        except Exception as e:
            logger.error("unknown error when recv", exc_info=e)
            self.sock = None
            self.open_socket()

        return None

    def thread_main(self):
        while self._listening:
            try:
                data = self._get_data()
                if not data:
                    continue
                self._listen_to_msg(data)
            except Exception as e:
                logger.error("Unexpected error in thread_main: %s", e, exc_info=True)
                time.sleep(5)

    def _listen_to_msg(self, data):
        logger.debug("recv data << %s", protocol.bytes_debug_str(data))

        for ac_data in helper.get_ac_data(data):
            logger.debug("get ac_data << %s", ac_data)

            if ac_data.func_code == protocol.FuncCode.STATUS:
                for payload in ac_data:
                    if not isinstance(payload, protocol.AcStatus):
                        continue

                    logger.debug("get payload << %s", payload)
                    for func in self.ac_callbacks[payload.ac_addr]:
                        func(payload)

            elif ac_data.func_code in (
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

    def start_listen(self):
        """Start listening."""
        if self._listening:
            logger.info("Hub %s is listening", self.gw_addr)
            return True

        if self.sock is None:
            self.open_socket()

        self._listening = True
        thread = Thread(target=self.thread_main, args=())
        self._threads.append(thread)
        thread.daemon = True
        thread.start()
        logger.info("Start message listen thread %s", thread.ident)
        return True

    def stop_listen(self):
        logger.debug("Stopping hub %s", self.gw_addr)
        self._listening = False
        if self.sock:
            logger.info("Closing socket.")
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def discovery_ac(self):
        assert not self._listening

        if self.sock is None:
            if not self.open_socket():
                return []

        ret = []
        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr,
            protocol.FuncCode.STATUS,
            protocol.CtlStatus.ONLINE,
            protocol.CtlStatus.ALL,
        )
        request_data.add(protocol.AcAddr(0xFF, 0xFF))

        discovered = False
        count_down = 10
        while not discovered and count_down >= 0:
            count_down -= 1
            logger.debug("send discovery request: %s", request_data.hex())
            self.send(request_data)
            data = self._get_data()

            if data is None:
                logger.error("No response from gateway")
                continue

            for ac_data in helper.get_ac_data(data):
                if ac_data.header != request_data.header:
                    logger.debug(
                        "header not match: %s != %s",
                        request_data.header,
                        ac_data.header,
                    )
                    continue

                for ac_online in ac_data:
                    assert isinstance(ac_online, protocol.AcOnline)
                    ret.append((ac_online.addr_out, ac_online.addr_in))

                discovered = True

        return ret

    def query_all_status(self) -> None:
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

        self.send(request_data)
