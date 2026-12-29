"""Offline gateway command failure tests."""

from __future__ import annotations

from const import GATEWAY_OFFLINE_MESSAGE, gateway_command_error
from zhong_hong_b17_hvac.hub import ZhongHongGateway
from zhong_hong_b17_hvac.hvac import HVAC


def test_offline_climate_command_reports_send_failure() -> None:
    gateway = ZhongHongGateway("127.0.0.1", 9999, 1)
    device = HVAC(gateway, 1, 2)
    assert gateway.connected is False
    assert device.turn_on() is False
    assert device.set_temperature(45) is False
    assert device.set_operation_mode("HEAT") is False
    assert gateway_command_error(gateway.connected, False) == GATEWAY_OFFLINE_MESSAGE
    assert GATEWAY_OFFLINE_MESSAGE == "网关离线，指令未发送"


def test_offline_batch_control_does_not_look_successful() -> None:
    gateway = ZhongHongGateway("127.0.0.1", 9999, 1)
    units = [HVAC(gateway, 1, 1), HVAC(gateway, 1, 2)]
    results = [device.turn_on() for device in units]
    assert results == [False, False]
    assert gateway_command_error(False, all(results)) == "网关离线，指令未发送"
    assert gateway_command_error(True, True) is None
