"""Frame validation, TCP reassembly, and payload parsing."""

from __future__ import annotations

import logging
import struct
from collections.abc import Iterator

from .protocol import (
    KEEPALIVE_FRAME,
    AcAddr,
    AcAsciiFault,
    AcData,
    AcOnline,
    AcStatus,
    ChecksumError,
    CtlStatus,
    FuncCode,
    Header,
)

logger = logging.getLogger(__name__)

MAX_BUFFER_SIZE = 65536


def compute_checksum(data_frame: bytes, checksum_position: int) -> int:
    """Return the modulo-256 sum of all bytes before the checksum."""
    return sum(data_frame[:checksum_position]) % 256


def validate(data_frame: bytes) -> bool:
    """Return True when the frame header and checksum are valid."""
    if len(data_frame) < 5:
        return False
    header = Header.get_header_from_frame(data_frame)
    if header is None or not header.is_valid:
        return False
    pos = header.checksum_position
    if len(data_frame) < pos + 1:
        return False
    expected = compute_checksum(data_frame, pos)
    received = data_frame[pos]
    return expected == received


class FrameBuffer:
    """Persistent TCP receive buffer that reassembles split and sticky frames."""

    def __init__(self, max_size: int = MAX_BUFFER_SIZE) -> None:
        self._buf = bytearray()
        self._max_size = max_size

    def __len__(self) -> int:
        return len(self._buf)

    @property
    def remainder(self) -> bytes:
        return bytes(self._buf)

    def clear(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes) -> list[bytes]:
        """Append bytes and return every complete valid frame found so far."""
        if not data:
            return []
        self._buf.extend(data)
        if len(self._buf) > self._max_size:
            overflow = len(self._buf) - self._max_size
            logger.warning("Receive buffer overflow, dropping %s bytes", overflow)
            del self._buf[:overflow]
        frames, leftover = extract_frames(bytes(self._buf))
        self._buf = bytearray(leftover)
        return frames


def extract_frames(data: bytes) -> tuple[list[bytes], bytes]:
    """Extract complete frames from a byte stream.

    Invalid headers and checksum failures skip a single byte so the parser can
    resynchronise. Incomplete trailing data is returned as leftover.
    """
    frames: list[bytes] = []
    buf = bytearray(data)

    while buf:
        if buf.startswith(KEEPALIVE_FRAME):
            del buf[:2]
            continue

        if len(buf) < 4:
            break

        try:
            header = Header.get_header_from_frame(bytes(buf[:4]))
            if header is None:
                break
            header.check()
        except (ValueError, TypeError):
            logger.debug("header code unknown: %s", bytes(buf[:4]))
            del buf[0]
            continue

        total_length = header.total_length
        if total_length < 5 or total_length > 4096:
            logger.debug("implausible frame length %s, skipping byte", total_length)
            del buf[0]
            continue

        if len(buf) < total_length:
            break

        frame = bytes(buf[:total_length])
        if validate(frame):
            frames.append(frame)
            del buf[:total_length]
        else:
            logger.error("checksum error, resyncing: %s", frame.hex())
            del buf[0]

    return frames, bytes(buf)


def get_data_frame(data: bytes) -> Iterator[bytes]:
    """Yield valid frames from a complete buffer (legacy helper)."""
    frames, _leftover = extract_frames(data)
    yield from frames


def parse_data(data_frame: bytes) -> AcData:
    """Parse a validated frame into an AcData object."""
    if not validate(data_frame):
        raise ChecksumError("checksum error")

    ac_data = AcData(request=False)
    ac_data.header = header = Header.get_header_from_frame(data_frame)
    if header is None:
        raise ChecksumError("missing header")
    logger.debug(str(header))

    if header.func_code == FuncCode.STATUS:
        if header.ctl_code in (CtlStatus.ONE, CtlStatus.MULTI, CtlStatus.ALL):
            for idx in range(header.ac_num):
                start = 4 + idx * 10
                end = 4 + (idx + 1) * 10
                ac_status = AcStatus(*struct.unpack("B" * 10, data_frame[start:end]))
                ac_data.add(ac_status)
        elif header.ctl_code == CtlStatus.ONLINE:
            for idx in range(header.ac_num):
                start = 4 + idx * 3
                end = 4 + (idx + 1) * 3
                ac_address = AcOnline(*struct.unpack("BBB", data_frame[start:end]))
                ac_data.add(ac_address)
        elif header.ctl_code == CtlStatus.FAULT:
            for idx in range(header.ac_num):
                start = 4 + idx * 10
                record = data_frame[start : start + 10]
                if len(record) < 10:
                    raise ValueError("truncated ASCII fault record")
                ac_data.add(
                    AcAsciiFault(record[0], record[1], bytes(record[2:10])),
                )
        else:
            raise TypeError(f"not support type: {header}")

    elif header.func_code in (
        FuncCode.CTL_POWER,
        FuncCode.CTL_OPERATION,
        FuncCode.CTL_FAN_MODE,
        FuncCode.CTL_TEMPERATURE,
    ):
        if header.ac_num < 1:
            raise TypeError(f"control frame missing address: {header.ac_num}")
        for idx in range(header.ac_num):
            start = 4 + idx * 2
            end = start + 2
            ac_addr = AcAddr(*struct.unpack("BB", data_frame[start:end]))
            ac_data.add(ac_addr)
    else:
        raise TypeError(f"not support type: {header}")

    return ac_data


def get_ac_data(data: bytes) -> Iterator[AcData]:
    """Yield parsed AcData objects from a byte buffer."""
    for data_frame in get_data_frame(data):
        try:
            yield parse_data(data_frame)
        except (ChecksumError, TypeError, ValueError, struct.error) as err:
            logger.debug("skipping unparsable frame %s: %s", data_frame.hex(), err)


def parse_ascii_fault_frame(data_frame: bytes) -> list[AcAsciiFault] | None:
    """Parse an experimental 0x50/0x04 response.

    Returns None when the frame is not a well-formed ASCII fault response so
    callers can ignore unexpected gateway replies.
    """
    try:
        ac_data = parse_data(data_frame)
    except (ChecksumError, TypeError, ValueError, struct.error):
        return None
    if ac_data.func_code != FuncCode.STATUS or ac_data.ctl_code != CtlStatus.FAULT:
        return None
    records = [item for item in ac_data if isinstance(item, AcAsciiFault)]
    if len(records) != ac_data.header.ac_num:
        return None
    return records


def fault_byte_indexes(frame: bytes) -> list[int]:
    """Return 0-based indexes of Byte.11-style error_code fields in a status frame."""
    header = Header.get_header_from_frame(frame)
    if header is None or not header.is_valid:
        return []
    if header.func_code != FuncCode.STATUS:
        return []
    if header.ctl_code not in (CtlStatus.ONE, CtlStatus.MULTI, CtlStatus.ALL):
        return []
    indexes = []
    for idx in range(header.ac_num):
        # Header(4) + record offset 7 (error_code) => first unit is index 11.
        indexes.append(4 + idx * 10 + 7)
    return indexes
