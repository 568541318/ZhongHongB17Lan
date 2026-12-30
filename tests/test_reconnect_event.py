"""Successful reconnect records reconnected, not reconnect-in-progress."""

from __future__ import annotations

from zhong_hong_b17_hvac.hub import ZhongHongGateway


class FakeSocket:
    def __init__(self) -> None:
        self.closed = False

    def settimeout(self, _value) -> None:
        return None

    def send(self, _data: bytes) -> None:
        return None

    def recv(self, _size: int) -> bytes:
        return b""

    def shutdown(self, _how) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    def setsockopt(self, *_args) -> None:
        return None

    def connect(self, *_args) -> None:
        return None


def test_first_connect_records_connected() -> None:
    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=lambda: FakeSocket())
    assert gw.open_socket() is not None
    kinds = [event["kind"] for event in gw.snapshot_events()]
    assert kinds == ["connected"]


def test_successful_reconnect_records_reconnected() -> None:
    sockets: list[FakeSocket] = []

    def factory() -> FakeSocket:
        sock = FakeSocket()
        sockets.append(sock)
        return sock

    gw = ZhongHongGateway("127.0.0.1", 9999, 1, socket_factory=factory)
    gw.open_socket()
    gw._listening = True
    with gw._lock:
        gw._close_socket_locked()
    gw.last_error = "peer closed connection"
    assert gw.open_socket() is sockets[1]
    events = gw.snapshot_events()
    assert events[-1]["kind"] == "reconnected"
    assert "socket connected to 127.0.0.1:9999" in events[-1]["message"]
    assert events[-1]["reconnect_count"] == 1
