"""Unknown mode/fan enum tolerance tests."""

from __future__ import annotations

from tests.conftest import build_status_frame
from zhong_hong_b17_hvac.helper import parse_data
from zhong_hong_b17_hvac.protocol import StatusFanMode, StatusOperation


def test_auto_fan_0x00_is_accepted() -> None:
    frame = build_status_frame([(1, 2, 1, 24, 0x01, 0x00, 25, 0x1A)])
    parsed = parse_data(frame)
    status = next(iter(parsed))
    assert status.current_fan_mode == StatusFanMode.AUTO
    assert status.error_code == 0x1A


def test_unknown_mode_and_fan_do_not_drop_error_code() -> None:
    frame = build_status_frame([(1, 3, 1, 22, 0x10, 0x07, 27, 0x2B)])
    parsed = parse_data(frame)
    status = next(iter(parsed))
    assert status.current_operation == 0x10
    assert status.current_fan_mode == 0x07
    assert status.error_code == 0x2B
    assert status.current_temperature == 27


def test_known_modes_still_parse_as_enums() -> None:
    frame = build_status_frame([(1, 1, 1, 24, 0x08, 0x01, 25, 0x00)])
    status = next(iter(parse_data(frame)))
    assert status.current_operation == StatusOperation.HEAT
    assert status.current_fan_mode == StatusFanMode.HIGH
    assert status.error_code == 0x00
