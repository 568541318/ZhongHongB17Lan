"""One-shot 0x50/0x04 query: valid ASCII reply and timeout fallback."""

from __future__ import annotations

from tests.conftest import build_ascii_fault_frame
from zhong_hong_b17_hvac.hub import ZhongHongGateway
from zhong_hong_b17_hvac.hvac import HVAC


class FakeSocket:
    def __init__(self) -> None:
        self.sent: list[bytes] = []
        self.timeout = None

    def settimeout(self, value) -> None:
        self.timeout = value

    def send(self, data: bytes) -> None:
        self.sent.append(data)

    def recv(self, _size: int) -> bytes:
        return b""

    def shutdown(self, _how) -> None:
        return None

    def close(self) -> None:
        return None

    def setsockopt(self, *_args) -> None:
        return None

    def connect(self, *_args) -> None:
        return None


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _gateway(clock: Clock | None = None) -> tuple[ZhongHongGateway, FakeSocket]:
    sock = FakeSocket()
    kwargs = {
        "enable_ascii_fault_query": False,
        "socket_factory": lambda: sock,
    }
    if clock is not None:
        kwargs["monotonic"] = clock.monotonic
        kwargs["sleeper"] = clock.sleep
    gateway = ZhongHongGateway("127.0.0.1", 9999, 1, **kwargs)
    gateway.sock = sock
    gateway.connected = True
    return gateway, sock


def test_periodic_query_stays_disabled_but_force_sends() -> None:
    gateway, sock = _gateway()
    assert gateway.query_ascii_faults() is False
    assert sock.sent == []
    assert gateway.query_ascii_faults(force=True) is True
    assert sock.sent
    assert sock.sent[0][1] == 0x50
    assert sock.sent[0][2] == 0x04


def test_valid_ascii_reply_updates_unit_and_unblocks_wait() -> None:
    gateway, _sock = _gateway()
    device = HVAC(gateway, 1, 2)
    before = gateway.ascii_fault_reply_count()
    gateway._handle_frame(build_ascii_fault_frame([(1, 2, "A01")]))
    assert device.ascii_fault == "A01"
    assert gateway.ascii_fault_reply_count() == before + 1
    assert gateway.wait_for_ascii_fault_reply(before, timeout=0.2) is True


def test_no_reply_timeout_returns_false_without_raising() -> None:
    clock = Clock()
    gateway, _sock = _gateway(clock)
    before = gateway.ascii_fault_reply_count()
    assert gateway.query_ascii_faults(force=True) is True
    assert gateway.wait_for_ascii_fault_reply(before, timeout=0.2) is False
    assert gateway.ascii_fault_reply_count() == before
