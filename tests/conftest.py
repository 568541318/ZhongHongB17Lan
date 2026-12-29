"""Shared fixtures and frame builders for driver tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER_ROOT = ROOT / "custom_components" / "zhonghong_b17_lan"
if str(DRIVER_ROOT) not in sys.path:
    sys.path.insert(0, str(DRIVER_ROOT))


def checksum(payload: bytes) -> int:
    return sum(payload) % 256


def build_frame(header: bytes, payload: bytes) -> bytes:
    body = header + payload
    return body + bytes([checksum(body)])


def build_status_frame(
    units: list[tuple[int, int, int, int, int, int, int, int]],
    gw: int = 1,
    ctl: int = 0xFF,
) -> bytes:
    """Build a 0x50 status frame.

    Each unit tuple is:
    (addr_out, addr_in, power, target, mode, fan, room, error)
    """
    payload = bytearray()
    for addr_out, addr_in, power, target, mode, fan, room, error in units:
        payload.extend(
            [addr_out, addr_in, power, target, mode, fan, room, error, 0x00, 0x00]
        )
    header = bytes([gw, 0x50, ctl, len(units)])
    return build_frame(header, bytes(payload))


def build_online_frame(units: list[tuple[int, int, int]], gw: int = 1) -> bytes:
    payload = bytearray()
    for addr_out, addr_in, online in units:
        payload.extend([addr_out, addr_in, online])
    header = bytes([gw, 0x50, 0x02, len(units)])
    return build_frame(header, bytes(payload))


def build_ascii_fault_frame(records: list[tuple[int, int, str]], gw: int = 1) -> bytes:
    payload = bytearray()
    for addr_out, addr_in, text in records:
        raw = text.encode("ascii")[:8].ljust(8, b"\x00")
        payload.extend([addr_out, addr_in, *raw])
    header = bytes([gw, 0x50, 0x04, len(records)])
    return build_frame(header, bytes(payload))
