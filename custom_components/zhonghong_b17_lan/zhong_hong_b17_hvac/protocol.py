"""ZhongHong B17 binary protocol structures."""

from __future__ import annotations

import collections
import enum
import logging
import struct
from collections.abc import Iterator
from functools import reduce
from typing import Any

import attr

logger = logging.getLogger(__name__)


def bytes_debug_str(data: bytes) -> str:
    """Return a hex dump of raw bytes."""
    return "[{}]".format(" ".join(hex(x) for x in bytearray(data)))


def bytes_hex(data: bytes) -> str:
    """Return space-separated uppercase hex bytes."""
    return " ".join(f"{byte:02X}" for byte in data)


class ChecksumError(Exception):
    """Raised when a frame checksum does not match."""


class FuncCode(enum.Enum):
    """Gateway function codes."""

    STATUS = 0x50
    CTL_POWER = 0x31
    CTL_TEMPERATURE = 0x32
    CTL_OPERATION = 0x33
    CTL_FAN_MODE = 0x34


class CtlStatus(enum.Enum):
    """Status query control codes."""

    ONE = 0x01
    ONLINE = 0x02
    FAULT = 0x04
    MULTI = 0x0F
    ALL = 0xFF


class StatusSwitch(enum.Enum):
    """Power state."""

    ON = 0x01
    OFF = 0x00

    @classmethod
    def new_status_switch(cls, value: int) -> StatusSwitch:
        """Map any power byte to ON/OFF using the least-significant bit."""
        return cls(value % 2)


class StatusOperation(enum.Enum):
    """Indoor unit operation mode."""

    AUTO = 0x00
    COOL = 0x01
    DRY = 0x02
    FAN_ONLY = 0x04
    HEAT = 0x08


class StatusFanMode(enum.Enum):
    """Indoor unit fan speed."""

    AUTO = 0x00
    HIGH = 0x01
    MID = 0x02
    MIDHIGH = 0x03
    LOW = 0x04
    MIDLOW = 0x05
    BREEZE = 0x06


STATUS_PAYLOAD_LEN = 10
STATUS_ONLINE_PAYLOAD_LEN = 3
STATUS_FAULT_PAYLOAD_LEN = 10
AC_ADDR_LEN = 2
KEEPALIVE_FRAME = b"\x12\x34"


def enum_or_raw(enum_cls: type[enum.Enum], value: int) -> enum.Enum | int:
    """Return the enum member, or the raw integer when the value is unknown."""
    try:
        return enum_cls(value)
    except ValueError:
        logger.debug("Unknown %s value: 0x%02X", enum_cls.__name__, value)
        return value


def enum_name(value: Any) -> Any:
    """Return Enum.name when possible, otherwise the original value."""
    if isinstance(value, enum.Enum):
        return value.name
    return value


def normalize_ascii_fault(raw: Any) -> str | None:
    """Return a real ASCII fault code, or None for blank/all-zero placeholders."""
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        text = bytes(raw).split(b"\x00", 1)[0].decode("ascii", errors="ignore")
    else:
        text = str(raw).replace("\x00", "")
    text = text.strip()
    if not text or set(text) <= {"0"}:
        return None
    return text


@attr.s
class ZhongHongDataStruct:
    """Base class for encodable protocol structures."""

    @staticmethod
    def _to_value(element: Any) -> int:
        if isinstance(element, enum.Enum):
            return int(element.value)
        if isinstance(element, (bytes, bytearray)):
            raise TypeError("raw bytes must be exported by the subclass")
        return int(element)

    def export(self) -> list[int]:
        return list(map(self._to_value, attr.astuple(self)))

    @staticmethod
    def _sum(init: int, element: Any) -> int:
        return init + ZhongHongDataStruct._to_value(element)

    @property
    def checksum(self) -> int:
        return reduce(self._sum, self.export(), 0) % 256

    def encode(self) -> bytes:
        values = self.export()
        return struct.pack("B" * len(values), *values)


@attr.s(slots=True, hash=True)
class Header(ZhongHongDataStruct):
    """4-byte frame header."""

    gw_addr = attr.ib()
    _func_code = attr.ib(converter=ZhongHongDataStruct._to_value)
    _ctl_code = attr.ib(converter=ZhongHongDataStruct._to_value)
    ac_num = attr.ib(cmp=False)

    @property
    def is_valid(self) -> bool:
        try:
            self.check()
        except (ValueError, TypeError):
            logger.debug("header not valid: %s", self.export())
            return False
        return True

    def check(self) -> None:
        _ = self.func_code
        _ = self.payload_length

    @classmethod
    def get_header_from_frame(cls, data_frame: bytes) -> Header | None:
        if len(data_frame) < 4:
            return None
        return cls(*struct.unpack("BBBB", data_frame[:4]))

    @property
    def func_code(self) -> FuncCode:
        return FuncCode(self._func_code)

    @property
    def ctl_code(self) -> Any:
        if self.func_code == FuncCode.STATUS:
            return CtlStatus(self._ctl_code)
        if self.func_code == FuncCode.CTL_POWER:
            return StatusSwitch(self._ctl_code % 2)
        if self.func_code == FuncCode.CTL_TEMPERATURE:
            return self._ctl_code
        if self.func_code == FuncCode.CTL_FAN_MODE:
            return enum_or_raw(StatusFanMode, self._ctl_code)
        if self.func_code == FuncCode.CTL_OPERATION:
            return enum_or_raw(StatusOperation, self._ctl_code)
        return None

    def __str__(self) -> str:
        return f"Header: gw_addr {self.gw_addr}, func: {self.func_code}, ctl: {self.ctl_code}, ac_num: {self.ac_num}"

    def is_status_update(self) -> bool:
        if self.func_code != FuncCode.STATUS:
            return False
        return self.ctl_code in (CtlStatus.ALL, CtlStatus.ONE, CtlStatus.MULTI)

    @property
    def length(self) -> int:
        return 4

    @property
    def payload_length(self) -> int:
        if self.func_code == FuncCode.STATUS:
            if self.ctl_code in (CtlStatus.ONE, CtlStatus.MULTI, CtlStatus.ALL):
                return STATUS_PAYLOAD_LEN * self.ac_num
            if self.ctl_code == CtlStatus.ONLINE:
                return STATUS_ONLINE_PAYLOAD_LEN * self.ac_num
            if self.ctl_code == CtlStatus.FAULT:
                return STATUS_FAULT_PAYLOAD_LEN * self.ac_num
            raise ValueError(f"unknown ctrl code: {self.export()}")
        if self.func_code in (
            FuncCode.CTL_POWER,
            FuncCode.CTL_TEMPERATURE,
            FuncCode.CTL_OPERATION,
            FuncCode.CTL_FAN_MODE,
        ):
            return AC_ADDR_LEN * self.ac_num
        raise ValueError(f"unknown func code: {self.export()}")

    @property
    def checksum_position(self) -> int:
        return self.length + self.payload_length

    @property
    def total_length(self) -> int:
        return self.checksum_position + 1


@attr.s(slots=True, hash=True)
class AcAddr(ZhongHongDataStruct):
    """Indoor unit address."""

    addr_out = attr.ib()
    addr_in = attr.ib()

    def __str__(self) -> str:
        return f"AC {self.addr_out}-{self.addr_in}"


@attr.s(slots=True, hash=True)
class AcOnline(ZhongHongDataStruct):
    """Online-table record."""

    addr_out = attr.ib()
    addr_in = attr.ib()
    online_status = attr.ib(cmp=False)

    @property
    def ac_addr(self) -> AcAddr:
        return AcAddr(self.addr_out, self.addr_in)

    def __str__(self) -> str:
        return f"{self.ac_addr} online_status: {self.online_status}"


@attr.s(slots=True)
class AcStatus(ZhongHongDataStruct):
    """10-byte indoor unit status record."""

    addr_out = attr.ib()
    addr_in = attr.ib()
    switch_status = attr.ib(converter=StatusSwitch.new_status_switch)
    target_temperature = attr.ib()
    current_operation = attr.ib(
        converter=lambda value: enum_or_raw(StatusOperation, value)
    )
    current_fan_mode = attr.ib(
        converter=lambda value: enum_or_raw(StatusFanMode, value)
    )
    current_temperature = attr.ib()
    error_code = attr.ib()
    padding1 = attr.ib()
    padding2 = attr.ib()

    @property
    def ac_addr(self) -> AcAddr:
        return AcAddr(self.addr_out, self.addr_in)

    def __str__(self) -> str:
        return (
            f"AC {self.addr_out}-{self.addr_in} power {self.switch_status}, current_operation {self.current_operation}, speed {self.current_fan_mode}, "
            f"target_temp {self.target_temperature}, room_temp {self.current_temperature}, error {self.error_code}"
        )


@attr.s(slots=True)
class AcAsciiFault(ZhongHongDataStruct):
    """10-byte experimental 0x50/0x04 ASCII fault record."""

    addr_out = attr.ib()
    addr_in = attr.ib()
    ascii_bytes = attr.ib()

    def export(self) -> list[int]:
        raw = bytes(self.ascii_bytes)
        if len(raw) != 8:
            raw = raw[:8].ljust(8, b"\x00")
        return [int(self.addr_out), int(self.addr_in), *raw]

    @property
    def ac_addr(self) -> AcAddr:
        return AcAddr(self.addr_out, self.addr_in)

    @property
    def ascii_code(self) -> str | None:
        return normalize_ascii_fault(bytes(self.ascii_bytes))

    def __str__(self) -> str:
        return f"{self.ac_addr} ascii_fault: {self.ascii_code}"


@attr.s(slots=True)
class AcData(collections.abc.Iterable):
    """A complete request or response frame."""

    header = attr.ib(init=False)
    payload = attr.ib(attr.Factory(collections.deque), init=False)
    request = attr.ib(True)

    def add(self, data: ZhongHongDataStruct) -> None:
        self.payload.append(data)

    def __str__(self) -> str:
        return "\n".join([str(self.header)] + [str(x) for x in self.payload])

    def __iter__(self) -> Iterator[ZhongHongDataStruct]:
        yield from iter(self.payload)

    @property
    def ac_num(self) -> int:
        return self.header.ac_num

    @property
    def func_code(self) -> FuncCode:
        return self.header.func_code

    @property
    def ctl_code(self) -> Any:
        return self.header.ctl_code

    @property
    def checksum(self) -> int:
        return (
            self.header.checksum + sum(item.checksum for item in self.payload)
        ) % 256

    @property
    def bin_checksum(self) -> bytes:
        return struct.pack("B", self.checksum)

    def encode(self) -> bytes:
        return b"".join(
            [self.header.encode()]
            + [x.encode() for x in self.payload]
            + [self.bin_checksum]
        )

    def hex(self) -> str:
        return bytes_debug_str(self.encode())
