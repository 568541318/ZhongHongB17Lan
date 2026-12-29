"""Experimental 0x50/0x04 ASCII fault frame parsing."""

from __future__ import annotations

from tests.conftest import build_ascii_fault_frame, build_status_frame
from zhong_hong_b17_hvac.helper import parse_ascii_fault_frame, validate
from zhong_hong_b17_hvac.hub import ZhongHongGateway
from zhong_hong_b17_hvac.protocol import CtlStatus, FuncCode, Header


def test_ascii_fault_frame_parses_address_and_text() -> None:
    frame = build_ascii_fault_frame([(1, 2, "P01"), (1, 3, "")])
    assert validate(frame) is True
    records = parse_ascii_fault_frame(frame)
    assert records is not None
    assert records[0].addr_out == 1
    assert records[0].addr_in == 2
    assert records[0].ascii_code == "P01"
    assert records[1].ascii_code is None


def test_unexpected_status_frame_is_ignored() -> None:
    frame = build_status_frame([(1, 1, 1, 24, 1, 1, 25, 0x00)])
    assert parse_ascii_fault_frame(frame) is None


def test_truncated_or_corrupt_ascii_frame_is_ignored() -> None:
    frame = bytearray(build_ascii_fault_frame([(1, 2, "E04")]))
    frame[-1] ^= 0xFF
    assert parse_ascii_fault_frame(bytes(frame)) is None
    assert parse_ascii_fault_frame(b"\x01\x50\x04") is None


def test_ascii_query_header_matches_protocol() -> None:
    header = Header(1, FuncCode.STATUS, CtlStatus.FAULT, 0xFF)
    assert header.payload_length == 10 * 0xFF
    gateway = ZhongHongGateway("127.0.0.1", 9999, 1, enable_ascii_fault_query=False)
    assert gateway.query_ascii_faults() is False
    assert gateway.enable_ascii_fault_query is False


def test_all_zero_ascii_placeholders_are_not_faults() -> None:
    from faults import has_fault
    from zhong_hong_b17_hvac.hvac import HVAC
    from zhong_hong_b17_hvac.protocol import AcAsciiFault, normalize_ascii_fault

    for raw in ("00", "0000", "\x00\x00", "   ", "", None):
        assert normalize_ascii_fault(raw) is None

    gateway = ZhongHongGateway("127.0.0.1", 9999, 1, enable_ascii_fault_query=False)
    device = HVAC(gateway, 1, 2)
    device.error_code = 0
    for raw in ("00", "0000", "\x00\x00", "   "):
        gateway._handle_frame(build_ascii_fault_frame([(1, 2, raw)]))
        assert device.ascii_fault is None
        assert has_fault(device.error_code) is False

    record = AcAsciiFault(1, 2, b"\x00\x00\x00\x00\x00\x00\x00\x00")
    assert record.ascii_code is None
    device.set_ascii_fault("00")
    assert device.ascii_fault is None
    device.set_ascii_fault("0000")
    assert device.ascii_fault is None
    device.set_ascii_fault("\x00\x00")
    assert device.ascii_fault is None
    device.set_ascii_fault("   ")
    assert device.ascii_fault is None
    assert has_fault(0) is False
