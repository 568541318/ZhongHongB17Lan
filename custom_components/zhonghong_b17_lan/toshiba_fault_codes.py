"""Split Toshiba fault-code knowledge base for Hydro, VRF, and central control.

Hydro (Estia/HWS) and VRF (SMMS) reuse some letter codes with different
meanings, so lookups must use the unit's resolved product family.
"""

from __future__ import annotations

import re
from typing import Any, Literal

Family = Literal["hydro", "vrf", "central"]
Action = Literal["self", "repair"]

FAMILY_LABELS: dict[str, str] = {
    "hydro": "地暖水模块",
    "vrf": "VRF 多联机",
    "central": "中央控制",
}

ACTION_LABELS: dict[str, str] = {
    "self": "用户可自查",
    "repair": "建议直接报修",
}

COMM_LOSS_CODE = 0xFF
COMM_LOSS_MEANING = "网关与空调通信超时/失联"
COMM_LOSS_DESCRIPTION = "网关与空调通信失联（超过 15 分钟无数据交互）"
COMM_LOSS_CAUSE = "中弘网关超过 15 分钟未与该室内机或水模块交换数据。"
COMM_LOSS_FIX = (
    "检查室内机或水模块供电、通信线与中弘网关状态；恢复通信后故障会自动清除。"
)

_CODE_RE = re.compile(r"\b([A-Za-z][0-9]{2})\b")

# Each entry: code, family, name, cause, fix, action
_RAW_FAULTS: tuple[tuple[str, Family, str, str, str, Action], ...] = (
    # Hydro (Toshiba Estia / HWS)
    (
        "A01",
        "hydro",
        "水泵或水流量不足",
        "几乎无水或流量很小：管路积气、水路脏堵、管路过长、缓冲水箱与二次泵配置；水流开关无信号、抖动或接头断开",
        "看水压表，低于安装设定值则补水；确认分集水器与总阀未关闭；清理回水 Y 型滤网并排气；断电 5 分钟复位。仍复现则报修水泵或水流开关",
        "self",
    ),
    (
        "A02",
        "hydro",
        "制热升温异常",
        "TWI、TWO、THO 任一传感器超过 70°C；可能是进出水/加热器出口传感器或辅助电加热自动复位温控器故障",
        "报修检查 TWI、TWO、THO 传感器与辅助电加热",
        "repair",
    ),
    (
        "A03",
        "hydro",
        "生活热水升温异常",
        "热水水箱传感器 TTW 超过 85°C",
        "报修检查 TTW 传感器与水箱热保护器",
        "repair",
    ),
    (
        "A04",
        "hydro",
        "防冻保护（1）",
        "水量很少或无水流；电加热供电异常（电压、断路器、接线）；辅助电加热有无设置不当；TWI/TWO/TC 传感器异常",
        "检查配电箱中辅助电加热断路器是否跳闸、水压是否正常；仍报警则报修",
        "self",
    ),
    (
        "A05",
        "hydro",
        "管路防冻保护",
        "加热器启动后 30 分钟内 TWO、TWI、THO 未达到 5°C；电加热供电异常、传感器异常或辅助电加热断开",
        "检查辅助电加热断路器是否合闸；已合闸仍报警则报修",
        "self",
    ),
    (
        "A07",
        "hydro",
        "压力开关动作 / 组合错误（随机型不同）",
        "HWS 系列 4 手册：热泵运行中压力开关连续动作 300 秒；Estia 系列 5 资料：水力模块型号组合错误",
        "以本机型号对应手册为准，报修检查",
        "repair",
    ),
    (
        "A08",
        "hydro",
        "低压传感器动作",
        "低压传感器检测到 0.2 MPa 或以下；水量不足、水流开关故障、带负荷制冷或长时间除霜、低压传感器故障，也可能漏氟",
        "报修，可能涉及冷媒泄漏",
        "repair",
    ),
    (
        "A09",
        "hydro",
        "辅助电加热过热保护",
        "无水（干烧）或无水流；水流开关故障；辅助电加热自动复位温控器故障",
        "报修；报警期间不要继续使用应急运行",
        "repair",
    ),
    (
        "A10",
        "hydro",
        "防冻保护 2",
        "水量很少或无水流，或 TWO、TC 传感器故障",
        "报修检查水路与传感器",
        "repair",
    ),
    (
        "A11",
        "hydro",
        "出水保护动作",
        "几乎无水流；水流开关故障；出水温度传感器 TWO 故障",
        "报修检查水路、水流开关与 TWO",
        "repair",
    ),
    (
        "A12",
        "hydro",
        "采暖 / 热水电加热异常",
        "采暖或热水负荷过大触发；辅助电加热或水箱电加热供电异常（电压、断路器、接线）",
        "检查配电箱中电加热断路器是否跳闸；仍报警则报修",
        "self",
    ),
    (
        "A13",
        "hydro",
        "水泵故障",
        "水泵因低电压、水泵电控盒湿度高或电路板结露而停转；系列 5 还需检查水流开关",
        "手册建议切断系统电源后重新上电启动；复现则报修",
        "repair",
    ),
    (
        "A14",
        "hydro",
        "水泵故障",
        "供电电压偏低，或水泵被污物卡住（见于 R32 机型资料）",
        "报修，由安装人员解锁水泵轴",
        "repair",
    ),
    (
        "A15",
        "hydro",
        "区域 2 水泵故障",
        "供电电压偏低，或水泵被污物卡住（见于 R32 机型资料）",
        "报修检查区域 2 水泵",
        "repair",
    ),
    (
        "F10",
        "hydro",
        "进水温度传感器 TWI 故障",
        "水模块 F10 指进水温度传感器 TWI；VRF 多联机的 F10 是室内环境传感器 TA，两者不同",
        "报修检查 TWI 阻值与接线",
        "repair",
    ),
    (
        "F11",
        "hydro",
        "出水温度传感器 TWO 故障",
        "水模块 F11 指出水温度传感器 TWO；VRF 多联机的 F11 是室内 TF 传感器",
        "报修检查 TWO 阻值与接线",
        "repair",
    ),
    (
        "F14",
        "hydro",
        "热水水箱传感器 TTW 故障",
        "热水水箱温度传感器 TTW 异常",
        "报修检查 TTW 阻值与接线",
        "repair",
    ),
    (
        "L07",
        "hydro",
        "通信错误 / 群控接线（随机型不同）",
        "系列 5 / HWS 资料：通信错误，需更换水力模块主板；R32 资料：独立水力模块接了群控线",
        "报修，按机型核对",
        "repair",
    ),
    (
        "L09",
        "hydro",
        "容量未设置 / 通信错误（随机型不同）",
        "HWS 资料：通信错误，检查 FC01 容量规格设置；R32 资料：水力模块容量未设置",
        "报修或由安装调试人员设置",
        "repair",
    ),
    # VRF (Toshiba SMMS)
    (
        "E01",
        "vrf",
        "室内机与线控器通信故障（线控器侧检测）",
        "线控器收不到室内机信号；主线控器未设置（含双线控器控制）",
        "可先将室内外机同步断电约 5 分钟后复位；持续报警则报修检查线控器连线、室内机供电与线控器",
        "self",
    ),
    (
        "E02",
        "vrf",
        "线控器发送故障",
        "线控器无法向室内机发送信号",
        "可先断电复位；持续则报修",
        "self",
    ),
    (
        "E03",
        "vrf",
        "室内机与线控器通信故障（室内机侧检测）",
        "室内机与线控器之间周期性通信异常",
        "可先断电复位；持续则报修检查线控器连线",
        "self",
    ),
    (
        "E04",
        "vrf",
        "室内外通信故障（室内机侧检测）",
        "室内机收不到室外机信号",
        "核对上电顺序；持续则报修检查室内机地址、室内外通信线与室外机终端电阻设置",
        "self",
    ),
    (
        "E06",
        "vrf",
        "室内机信号缺失",
        "原本通信正常的室内机在规定时间内没有返回信号",
        "检查室内机是否断电；持续则报修检查室内外通信线、接头与室内外主板",
        "self",
    ),
    (
        "E07",
        "vrf",
        "室内外通信故障（室外机侧检测）",
        "室外机连续 30 秒无法向室内机发送信号",
        "报修检查室外机终端电阻设置与室内外通信线路",
        "repair",
    ),
    (
        "E08",
        "vrf",
        "室内机地址重复",
        "多台室内机被设置为相同地址",
        "报修重新设置室内机地址",
        "repair",
    ),
    (
        "E09",
        "vrf",
        "主线控器重复",
        "双线控器控制中两个线控器都被设为主线控器",
        "报修调整线控器主从设置",
        "repair",
    ),
    (
        "E18",
        "vrf",
        "室内主机与从机通信故障",
        "室内主机与从机之间的周期性通信无法维持",
        "可先断电复位；持续则报修检查线控器连线、室内机供电与主板",
        "self",
    ),
    (
        "E31",
        "vrf",
        "IPDU 通信故障",
        "变频箱内 IPDU 电路板之间，或 MCU 与副 MCU 之间通信中断",
        "报修检查 IPDU 与接口板连线、室外主板及外部干扰",
        "repair",
    ),
    (
        "F01",
        "vrf",
        "室内 TCJ 传感器故障",
        "室内 TCJ 温度传感器开路或短路",
        "报修测量传感器并检查接线",
        "repair",
    ),
    (
        "F02",
        "vrf",
        "室内 TC2 传感器故障",
        "室内 TC2 温度传感器开路或短路",
        "报修测量传感器并检查接线",
        "repair",
    ),
    (
        "F04",
        "vrf",
        "室外 TD1 排气温度传感器故障",
        "TD1 传感器阻值为无穷大或零（开路或短路）",
        "报修检查 TD1 接头、阻值与室外接口板",
        "repair",
    ),
    (
        "F05",
        "vrf",
        "室外 TD2 排气温度传感器故障",
        "TD2 传感器异常",
        "报修检查传感器与接线",
        "repair",
    ),
    (
        "F06",
        "vrf",
        "室外 TE1/TE2 换热器传感器故障",
        "TE1 或 TE2 传感器开路或短路",
        "报修检查接头、阻值与室外接口板",
        "repair",
    ),
    (
        "F07",
        "vrf",
        "室外 TL 液管温度传感器故障",
        "TL1/TL2/TL3 传感器开路或短路",
        "报修检查接头、阻值与室外接口板",
        "repair",
    ),
    (
        "F08",
        "vrf",
        "室外 TO 环境温度传感器故障",
        "室外环境温度传感器异常",
        "报修检查传感器与接线",
        "repair",
    ),
    (
        "F10",
        "vrf",
        "室内 TA 环境温度传感器故障",
        "室内环境温度传感器 TA 异常；水模块的 F10 是进水传感器 TWI，含义不同",
        "报修检查传感器与接线",
        "repair",
    ),
    (
        "F11",
        "vrf",
        "室内 TF 出风温度传感器故障",
        "室内出风温度传感器 TF 开路或短路；水模块的 F11 是出水传感器 TWO，含义不同",
        "报修检查 TF 接头、阻值与室内机主板",
        "repair",
    ),
    (
        "F12",
        "vrf",
        "室外 TS 吸气温度传感器故障",
        "TS1/TS3 吸气温度传感器异常",
        "报修检查传感器与接线",
        "repair",
    ),
    (
        "F23",
        "vrf",
        "Ps 低压传感器故障",
        "Ps 传感器输出电压为零",
        "报修检查 Ps/Pd 接头、传感器、压缩机输出、四通阀与接口板",
        "repair",
    ),
    (
        "F24",
        "vrf",
        "Pd 高压传感器故障",
        "Pd 传感器输出电压为零（开路），或压缩机停机时 Pd 超过 4.15 MPa",
        "报修检查 Pd 接头、传感器与室外接口板",
        "repair",
    ),
    (
        "F29",
        "vrf",
        "室内机其他故障（EEPROM）",
        "室内机 EEPROM 异常",
        "报修检查或更换室内机主板",
        "repair",
    ),
    (
        "F31",
        "vrf",
        "室外 EEPROM 故障",
        "室外机 EEPROM 异常",
        "报修检查或更换室外主板",
        "repair",
    ),
    (
        "H01",
        "vrf",
        "压缩机故障",
        "变频电流检测电路检测到过流并停机",
        "直接报修；先确认外机散热无遮挡，不要反复强行重启",
        "repair",
    ),
    (
        "H02",
        "vrf",
        "压缩机堵转 / 压缩机异常",
        "变频压缩机启动数秒后检测到过流",
        "直接报修检查压缩机、电源电压、压缩机接线与缺相",
        "repair",
    ),
    (
        "H03",
        "vrf",
        "电流检测电路故障",
        "室外变频板电流检测电路异常",
        "直接报修",
        "repair",
    ),
    (
        "H04",
        "vrf",
        "压缩机壳体温度开关动作",
        "冷媒泄漏、壳体温度开关或接头异常、截止阀未全开、电子膨胀阀异常或管路弯折",
        "直接报修",
        "repair",
    ),
    (
        "H06",
        "vrf",
        "低压保护动作",
        "Ps 低压传感器检测到运行压力低于 0.02 MPa",
        "直接报修检查截止阀、电子膨胀阀、冷媒量与室内滤网",
        "repair",
    ),
    (
        "H07",
        "vrf",
        "低油位保护",
        "运行中的压缩机连续约 2 小时检测到低油位",
        "直接报修检查均油管截止阀、油位传感器与漏油漏氟",
        "repair",
    ),
    (
        "L03",
        "vrf",
        "室内主机重复",
        "室内主机重复设置",
        "报修检查室内机设置",
        "repair",
    ),
    (
        "L04",
        "vrf",
        "室外系统地址重复",
        "不同冷媒系统的室外机系统地址重复",
        "报修检查系统地址",
        "repair",
    ),
    (
        "L07",
        "vrf",
        "独立室内机接入了群控线",
        "独立运行的室内机连接了群控线；水模块 L07 在不同机型上可能是通信错误或群控接线，含义不同",
        "报修检查室内机地址与群控接线",
        "repair",
    ),
    (
        "L08",
        "vrf",
        "室内机组或地址未设置",
        "室内机尚未设置地址，新装系统首次上电时显示",
        "报修或由安装调试人员设置地址",
        "repair",
    ),
    (
        "L09",
        "vrf",
        "室内机容量未设置",
        "室内机容量未设置",
        "报修或由安装调试人员设置",
        "repair",
    ),
    (
        "L29",
        "vrf",
        "IPDU 数量异常",
        "上电时检测到 IPDU 数量不足",
        "报修检查室外接口板机型设置、通信接头与各电路板",
        "repair",
    ),
    (
        "L30",
        "vrf",
        "室内机外部联锁",
        "外部故障输入端子（CN80）持续 1 分钟有信号",
        "报修检查外部联锁设备与室内机主板",
        "repair",
    ),
    (
        "P01",
        "vrf",
        "室内风机电机故障（交流风机）",
        "室内交流风机电机异常",
        "报修检查室内风机",
        "repair",
    ),
    (
        "P03",
        "vrf",
        "排气温度 TD1 异常",
        "排气温度 TD1 超过 115°C",
        "直接报修检查截止阀、电子膨胀阀、TD1 传感器与冷媒量",
        "repair",
    ),
    (
        "P04",
        "vrf",
        "高压开关动作",
        "高压开关动作",
        "直接报修；先确认外机散热无遮挡",
        "repair",
    ),
    (
        "P05",
        "vrf",
        "缺相或变频直流电压异常",
        "上电时检测到缺相，或变频直流电压过高/过低",
        "直接报修检查室外供电线路与接口板",
        "repair",
    ),
    (
        "P07",
        "vrf",
        "散热片过热",
        "IPM 内置温度传感器 TH 过热",
        "直接报修；先确认外机通风无遮挡",
        "repair",
    ),
    (
        "P10",
        "vrf",
        "室内机排水溢出",
        "室内机排水水位异常，浮子开关动作",
        "检查冷凝水排水管是否堵塞、排水泵是否异响；无法疏通则报修",
        "self",
    ),
    (
        "P12",
        "vrf",
        "室内风机电机故障（直流风机）",
        "室内直流风机电机异常",
        "报修检查室内风机",
        "repair",
    ),
    (
        "P15",
        "vrf",
        "漏氟检测",
        "吸气温度 TS1 或排气温度 TD1/TD2 持续达到判定条件并多次出现后保护停机",
        "直接报修检查冷媒量、截止阀与电子膨胀阀",
        "repair",
    ),
    (
        "P19",
        "vrf",
        "四通阀换向异常",
        "制热运行中采集到异常的制冷循环数据",
        "直接报修检查四通阀阀体、线圈、接头与相关传感器",
        "repair",
    ),
    (
        "P20",
        "vrf",
        "高压保护动作",
        "Pd 传感器检测到制冷 3.85 MPa 或制热 3.6 MPa 以上",
        "直接报修；先确认外机散热无遮挡",
        "repair",
    ),
    (
        "P22",
        "vrf",
        "室外风机 IPDU 故障",
        "室外风机驱动异常",
        "直接报修",
        "repair",
    ),
    (
        "P26",
        "vrf",
        "IPM 短路保护",
        "压缩机启动时瞬间检测到过流",
        "直接报修检查变频板与压缩机",
        "repair",
    ),
    (
        "P29",
        "vrf",
        "压缩机位置检测电路故障",
        "压缩机位置检测未正常进行",
        "直接报修检查接线、接头、压缩机与变频板",
        "repair",
    ),
    (
        "P31",
        "vrf",
        "组控从机故障",
        "组控中的从属室内机故障，主线控器上显示该机编号与详细代码",
        "查看对应从机的详细故障码后按该码处理",
        "repair",
    ),
    # Central control
    (
        "C05",
        "central",
        "集中控制器发送故障",
        "集中控制器因重复设置而无法发送信号",
        "检查集中控制器设置与中弘网关接线",
        "repair",
    ),
    (
        "C06",
        "central",
        "集中控制器接收故障",
        "集中控制器无法接收信号",
        "检查中弘网关与集中控制通信接线",
        "repair",
    ),
    (
        "C12",
        "central",
        "通用接口外部设备报警",
        "连接到 TCC-LINK 通用设备控制接口的设备故障",
        "检查外部联锁设备与接口接线",
        "repair",
    ),
)


def _entry(
    code: str, family: Family, name: str, cause: str, fix: str, action: Action
) -> dict[str, str]:
    return {
        "code": code,
        "family": family,
        "name": name,
        "cause": cause,
        "fix": fix,
        "action": action,
        "family_label": FAMILY_LABELS[family],
        "action_label": ACTION_LABELS[action],
    }


FAULT_CATALOG: tuple[dict[str, str], ...] = tuple(_entry(*item) for item in _RAW_FAULTS)

_FAULT_INDEX: dict[tuple[str, str], dict[str, str]] = {
    (item["family"], item["code"]): item for item in FAULT_CATALOG
}


def normalize_fault_code(raw: Any) -> str | None:
    """Return an uppercase Toshiba letter code such as A01, or None."""
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if not text:
        return None
    match = _CODE_RE.search(text)
    if match:
        return match.group(1).upper()
    if re.fullmatch(r"[A-Z][0-9]{2}", text):
        return text
    return None


def extract_fault_code(raw: Any) -> str | None:
    """Extract a Toshiba letter code from ASCII text or a mapping label.

    Raw Byte.11 integers are never converted into letter codes.
    """
    if raw is None or isinstance(raw, int):
        return None
    return normalize_fault_code(raw)


def lookup_fault(code: Any, family: str | None = None) -> dict[str, str] | None:
    """Look up a letter code in the unit family, then the central table."""
    normalized = extract_fault_code(code)
    if not normalized:
        return None
    resolved = family if family in ("hydro", "vrf", "central") else None
    if resolved:
        found = _FAULT_INDEX.get((resolved, normalized))
        if found:
            return dict(found)
    if resolved != "central":
        found = _FAULT_INDEX.get(("central", normalized))
        if found:
            return dict(found)
    return None


def catalog_as_list() -> list[dict[str, str]]:
    """Return a JSON-serializable copy of the built-in catalog."""
    return [dict(item) for item in FAULT_CATALOG]


def search_faults(query: str = "", family: str | None = None) -> list[dict[str, str]]:
    """Filter the catalog by family and a code or Chinese keyword."""
    needle = str(query or "").strip().lower()
    results: list[dict[str, str]] = []
    for item in FAULT_CATALOG:
        if family and family != "all" and item["family"] != family:
            continue
        if needle:
            haystack = " ".join(
                [
                    item["code"],
                    item["name"],
                    item["cause"],
                    item["fix"],
                    item["family_label"],
                    item["action_label"],
                ]
            ).lower()
            if needle not in haystack:
                continue
        results.append(dict(item))
    return results
