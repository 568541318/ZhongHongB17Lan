"""TCP receive buffer reassembly tests."""

from __future__ import annotations

from tests.conftest import build_online_frame, build_status_frame
from zhong_hong_b17_hvac.helper import FrameBuffer, extract_frames


def test_fragmented_frame_is_reassembled() -> None:
    frame = build_status_frame([(1, 1, 1, 24, 1, 2, 25, 0x00)])
    buf = FrameBuffer()
    assert buf.feed(frame[:5]) == []
    assert buf.feed(frame[5:10]) == []
    frames = buf.feed(frame[10:])
    assert frames == [frame]
    assert buf.remainder == b""


def test_sticky_multi_frames_are_split() -> None:
    first = build_status_frame([(1, 1, 1, 24, 1, 2, 25, 0x00)])
    second = build_online_frame([(1, 1, 1), (1, 2, 1)])
    buf = FrameBuffer()
    frames = buf.feed(first + second)
    assert frames == [first, second]


def test_garbage_prefix_recovers_to_valid_frame() -> None:
    frame = build_status_frame([(1, 2, 0, 26, 4, 4, 26, 0x00)])
    frames, leftover = extract_frames(b"\x00\x99\xaa" + frame)
    assert frames == [frame]
    assert leftover == b""


def test_checksum_error_resyncs_and_keeps_following_frame() -> None:
    good = build_status_frame([(1, 1, 1, 24, 1, 1, 25, 0x00)])
    bad = bytearray(good)
    bad[-1] ^= 0x01
    frames, leftover = extract_frames(bytes(bad) + good)
    assert good in frames
    assert leftover == b""


def test_keepalive_bytes_are_stripped() -> None:
    frame = build_status_frame([(1, 1, 1, 24, 1, 1, 25, 0x00)])
    frames, leftover = extract_frames(b"\x12\x34" + frame + b"\x12\x34")
    assert frames == [frame]
    assert leftover == b""


def test_incomplete_tail_is_kept() -> None:
    frame = build_status_frame([(1, 1, 1, 24, 1, 1, 25, 0x00)])
    frames, leftover = extract_frames(frame[:8])
    assert frames == []
    assert leftover == frame[:8]


def test_corrupt_ac_num_does_not_hang_or_grow_forever() -> None:
    # 0x50 0xFF with ac_num 255 would claim a huge frame; oversized totals are skipped.
    garbage = bytes([0x01, 0x50, 0xFF, 0xFF]) + b"\x00" * 20
    frames, leftover = extract_frames(garbage)
    assert frames == []
    assert len(leftover) <= len(garbage)


def test_buffer_cap_drops_oldest_bytes() -> None:
    buf = FrameBuffer(max_size=32)
    buf.feed(b"\x00" * 40)
    assert len(buf) <= 32
