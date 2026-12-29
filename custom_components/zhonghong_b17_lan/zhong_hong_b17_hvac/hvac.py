"""Indoor unit model bound to a ZhongHong gateway."""

from __future__ import annotations

import enum
import json
import logging
from collections.abc import Callable

from . import hub, protocol

logger = logging.getLogger(__name__)


class HVAC:
    """One indoor AC unit."""

    def __init__(self, gw: hub.ZhongHongGateway, addr_out: int, addr_in: int) -> None:
        self.gw = gw
        self.addr_out = addr_out
        self.addr_in = addr_in
        self.ac_addr = protocol.AcAddr(self.addr_out, self.addr_in)
        self.gw.add_status_callback(self.ac_addr, self._status_update)
        self.status_callback: list[Callable] = []

        self.switch_status = None
        self.target_temperature = None
        self.current_operation = None
        self.current_fan_mode = None
        self.current_temperature = None
        self.error_code = None
        self.ascii_fault = None
        self.gw.add_device(self)

    def _call_status_update(self) -> None:
        for func in self.status_callback:
            if callable(func):
                func(self)

    def _status_update(self, ac_status: protocol.AcStatus) -> bool:
        assert self.ac_addr == ac_status.ac_addr
        dirty = False
        for attr_name in (
            "switch_status",
            "target_temperature",
            "current_operation",
            "current_fan_mode",
            "current_temperature",
            "error_code",
        ):
            value = getattr(ac_status, attr_name)
            if isinstance(value, enum.Enum):
                value = value.name
            if getattr(self, attr_name) != value:
                setattr(self, attr_name, value)
                dirty = True

        if dirty:
            logger.debug(
                "[callback]hvac %s status updated: %s", self.ac_addr, self.status()
            )
            self._call_status_update()
        else:
            logger.debug(
                "[callback]hvac %s status remains the same: %s",
                self.ac_addr,
                self.status(),
            )
        return dirty

    def set_ascii_fault(self, ascii_code: str | None) -> None:
        """Store an optional OEM ASCII fault string from 0x50/0x04."""
        ascii_code = protocol.normalize_ascii_fault(ascii_code)
        if self.ascii_fault != ascii_code:
            self.ascii_fault = ascii_code
            self._call_status_update()

    def set_attr(self, func_code, value) -> None:
        if func_code == protocol.FuncCode.CTL_POWER:
            self.switch_status = protocol.enum_name(value)
        elif func_code == protocol.FuncCode.CTL_TEMPERATURE:
            self.target_temperature = value
        elif func_code == protocol.FuncCode.CTL_OPERATION:
            self.current_operation = protocol.enum_name(value)
        elif func_code == protocol.FuncCode.CTL_FAN_MODE:
            self.current_fan_mode = protocol.enum_name(value)
        self._call_status_update()

    def register_update_callback(self, callback: Callable) -> bool:
        if callable(callback):
            self.status_callback.append(callback)
            return True
        return False

    def send(self, ac_data: protocol.AcData) -> bool:
        return bool(self.gw.send(ac_data))

    def update(self) -> bool:
        self.gw.query_status(self.ac_addr)
        return True

    def status(self) -> str:
        return json.dumps(
            {
                "switch_status": self.switch_status,
                "target_temperature": self.target_temperature,
                "current_operation": self.current_operation,
                "current_fan_mode": self.current_fan_mode,
                "current_temperature": self.current_temperature,
                "error_code": self.error_code,
                "ascii_fault": self.ascii_fault,
            }
        )

    @property
    def operation_list(self) -> list[str]:
        return [x.name for x in list(protocol.StatusOperation)]

    @property
    def fan_list(self) -> list[str]:
        return [x.name for x in list(protocol.StatusFanMode)]

    @property
    def gw_addr(self) -> int:
        return self.gw.gw_addr

    @property
    def is_on(self) -> bool:
        return self.switch_status == protocol.StatusSwitch.ON.name

    @property
    def min_temp(self) -> int:
        return 16

    @property
    def max_temp(self) -> int:
        return 30

    def _ctrl_ac(self, func_code, ctrl_code) -> bool:
        request_data = protocol.AcData()
        request_data.header = protocol.Header(
            self.gw_addr, func_code, ctrl_code, protocol.CtlStatus.ONE
        )
        request_data.add(self.ac_addr)
        return self.send(request_data)

    def turn_on(self) -> bool:
        return self._ctrl_ac(protocol.FuncCode.CTL_POWER, protocol.StatusSwitch.ON)

    def turn_off(self) -> bool:
        return self._ctrl_ac(protocol.FuncCode.CTL_POWER, protocol.StatusSwitch.OFF)

    def set_temperature(self, temperature: float) -> bool:
        return self._ctrl_ac(protocol.FuncCode.CTL_TEMPERATURE, int(temperature))

    def set_fan_mode(self, fan_mode: str) -> bool:
        if not fan_mode:
            logger.error("Refusing empty fan mode")
            return False
        try:
            mode = protocol.StatusFanMode[fan_mode]
        except KeyError:
            logger.error("Unsupported fan mode: %s", fan_mode)
            return False
        return self._ctrl_ac(protocol.FuncCode.CTL_FAN_MODE, mode)

    def set_operation_mode(self, operation_mode: str) -> bool:
        if not operation_mode:
            logger.error("Refusing empty operation mode")
            return False
        try:
            mode = protocol.StatusOperation[operation_mode]
        except KeyError:
            logger.error("Unsupported operation mode: %s", operation_mode)
            return False
        return self._ctrl_ac(protocol.FuncCode.CTL_OPERATION, mode)
