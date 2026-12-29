"""Checksum validation tests."""

from __future__ import annotations

from tests.conftest import build_status_frame
from zhong_hong_b17_hvac.helper import compute_checksum, validate


def test_valid_frame_checksum_passes() -> None:
    frame = build_status_frame([(1, 2, 1, 23, 1, 2, 26, 0x1A)])
    assert validate(frame) is True
    assert compute_checksum(frame, len(frame) - 1) == frame[-1]


def test_corrupted_checksum_is_rejected() -> None:
    frame = bytearray(build_status_frame([(1, 2, 1, 23, 1, 2, 26, 0x00)]))
    frame[-1] ^= 0xFF
    assert validate(bytes(frame)) is False


def test_corrupted_payload_is_rejected() -> None:
    frame = bytearray(build_status_frame([(1, 1, 1, 24, 1, 1, 25, 0x00)]))
    frame[11] = 0x1A  # Byte.11 error_code without updating checksum
    assert validate(bytes(frame)) is False


def test_checksum_compares_computed_sum_not_itself() -> None:
    frame = build_status_frame([(1, 1, 0, 26, 4, 4, 26, 0x00)])
    received = frame[-1]
    computed = sum(frame[:-1]) & 0xFF
    assert computed == received
    assert computed == (sum(frame[:-1]) % 256)
    tampered = frame[:-1] + bytes([(received + 1) % 256])
    assert validate(tampered) is False
