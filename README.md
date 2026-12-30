# ZhongHong B17 LAN

Home Assistant custom integration for **Toshiba VRF central air conditioning** controlled through a **ZhongHong B17 LAN gateway**.

- Domain: `zhonghong_b17_lan`
- Version: `2.1.3`
- Minimum Home Assistant: **2026.11.0**
- Target runtime: Home Assistant OS 18.4, Core 2026.12.3

v2.1.3 is a HACS-compatible upgrade from v2.1.2, v2.1.1, v2.1.0, and v2.0.0. Entity unique IDs and device identifiers stay the same. Floor-heating hydro modules now expose only heat and off.

## 概述 / Overview

ZhongHong B17 LAN 是通过中弘 B17 局域网网关控制东芝 VRF 中央空调的 Home Assistant 自定义集成。v2.1.3 起，地暖水模块只支持制热和关闭；空调内机仍支持自动、制冷、制热、除湿、送风和关闭。

This integration controls Toshiba VRF equipment through a ZhongHong B17 LAN gateway. Starting with v2.1.3, floor-heating hydro modules support only heat and off. VRF indoor units still support auto, cool, heat, dry, fan-only, and off.

## v2.1.3 地暖水模块 / Floor-heating hydro modules

- 中文：水模块 climate 实体只公布制热和关闭。开机时报告制热；若开机前残留制冷等模式，打开电源时会改回制热。通过 Home Assistant 服务、管理面板或 WebSocket 将水模块设为制冷、自动、除湿或送风都会被拒绝或跳过，且不会误发网关指令。批量制冷始终跳过水模块，即使已经勾选。
- English: Hydro climate entities advertise only heat and off. An on hydro module reports heat, and turning it on restores heat if a leftover non-heat mode is stored. Home Assistant services, the management panel, and WebSocket `batch_control` reject or skip cool / auto / dry / fan-only for hydro units. Batch cool always skips hydro modules, even when they are selected.

## Features

- Local TCP push on port `9999`, plus optional fallback polling
- Automatic indoor-unit discovery
- Climate control: power, target temperature, and fan speed on VRF indoor units; hydro / floor-heating modules support only heat, off, and target temperature
- 气候控制：空调内机支持电源、模式、设定温度和风速；地暖水模块仅支持制热、关闭和设定温度
- Fault monitoring from status Byte.11 (`error_code`), never treating unread values as normal
- Built-in Toshiba fault knowledge base split by hydro / VRF / central control
- Optional one-shot `0x50 0x04` ASCII fault query from the management panel
- Per-unit indoor / hydro classification, including auto-detect when the target is above 30°C
- Device Registry (gateway + one device per indoor unit)
- Diagnostics download with recent raw HEX frames and reconnect/fault history
- Scheme A: Config Flow / Options Flow
- Scheme B: native Sections dashboard YAML
- Scheme C: sidebar panel **东芝空调管理**

## HACS installation (HAOS 18.4)

1. Open HACS → Integrations → Custom repositories.
2. Add `https://github.com/568541318/ZhongHongB17Lan` as an **Integration**.
3. Install **ZhongHong B17 LAN**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration**, search for **ZhongHong B17 LAN**.
6. Enter gateway IP, port (`9999`), and gateway address (`1`).

HACS requires Home Assistant 2026.11.0 or newer.

## Manual installation

Copy `custom_components/zhonghong_b17_lan` into your Home Assistant `config/custom_components/` directory:

```text
config/
└── custom_components/
    └── zhonghong_b17_lan/
        ├── __init__.py
        ├── manifest.json
        ├── climate.py
        ├── frontend/zhonghong-vrf-panel.js
        └── zhong_hong_b17_hvac/
```

Restart Home Assistant, then add the integration from the UI.

## Upgrade from v2.0.0 / v2.1.0 / v2.1.1 / v2.1.2

HACS can update v2.0.0, v2.1.0, v2.1.1, or v2.1.2 to v2.1.3 in place. Restart Home Assistant after the update. Existing unique IDs and device identifiers keep working. On startup, entity IDs whose object ID still starts with `kong_diao_` are renamed to `kongtiao_` when that target is free. User-renamed entity IDs are left unchanged. Update dashboards and automations that hard-code `climate.kong_diao_*`, `sensor.kong_diao_*`, or `binary_sensor.kong_diao_*`. Hydro / floor-heating climate entities now offer only heat and off, and batch cool always skips those modules. New options use defaults: unit type `auto`, hydro range `20–55°C`, and periodic `0x50 0x04` polling remains off.

HACS 可将 v2.0.0 / v2.1.0 / v2.1.1 / v2.1.2 直接升级到 v2.1.3。升级后请重启 Home Assistant。原有 unique ID 和设备标识符保持不变。地暖水模块现在只提供制热和关闭，批量制冷会始终跳过水模块。

## v1.0.0 YAML → v2.0.0 UI migration

v1 used:

```yaml
climate:
  - platform: ZhongHongB17Lan
    host: 192.168.8.99
    port: 9999
    gateway_address: 1
```

To upgrade:

1. Remove the YAML platform block from `configuration.yaml`.
2. Delete the old `custom_components/ZhongHongB17Lan` folder if it still exists.
3. Install v2.0.0 (HACS or manual) and restart.
4. Add **ZhongHong B17 LAN** from the UI using the same host/port/gateway address.
5. Update dashboards and automations. Entity unique IDs changed with the domain rename.

## Configuration

### Config Flow

| Field | Default | Description |
| --- | --- | --- |
| Gateway IP | required | B17 LAN address |
| Port | `9999` | TCP port |
| Gateway address | `1` | Protocol gateway address |

The flow connects to the gateway and discovers indoor units before creating the entry.

### Options Flow

| Option | Default | Description |
| --- | --- | --- |
| Polling interval | `60` seconds | Fallback query of all units. `0` disables polling. |
| Experimental `0x50 0x04` ASCII fault query | Off | Opt-in OEM ASCII fault probe. Ignored if the gateway does not support it. |
| Custom Toshiba fault mapping | empty | JSON or lines such as `0x1A=排水泵异常`. If the label contains a letter code such as `A01`, the knowledge base fills in cause and fix steps. |
| Enable VRF panel | On | Registers the **东芝空调管理** sidebar panel |
| Per-unit device type | `auto` | `auto` / `indoor` / `hydro`. Auto treats a target above 30°C as a hydro / floor-heating module. |
| Hydro minimum temperature | `20` °C | Climate range for units resolved as hydro |
| Hydro maximum temperature | `55` °C | Indoor VRF units stay at 16–30°C |

## Entities

For each indoor unit:

- `climate` — control and state, with `error_code`, `error_code_hex`, `has_fault`, `fault_description`, `fault_meaning`, `fault_cause`, `fault_action`, `fault_fix`, and `unit_type`. New entities use `climate.kongtiao_01_01`. Hydro / floor-heating modules advertise only heat and off, hide fan mode, and use `mdi:heating-coil`. VRF indoor units keep auto, cool, heat, dry, fan-only, and off.
- 中文：地暖水模块 climate 实体只提供制热和关闭，不提供风速；空调内机仍提供自动、制冷、制热、除湿、送风和关闭。
- `binary_sensor` (`problem`) — fault present (`binary_sensor.kongtiao_01_01_fault`)
- `sensor` — raw fault code and mapped description (`diagnostic`), for example `sensor.kongtiao_01_01_fault_code`

The Chinese device name stays `空调 01-01`. Unique IDs are independent of the entity ID and do not change when a unit is switched between indoor AC and hydro.

For the gateway:

- `binary_sensor` (`connectivity`)
- `button` — 立即刷新状态 / 重新扫描设备

Unread fault values stay unknown. A numeric `0x00` is normal. Any non-zero code is a fault. Built-in `0xFF` means the ZhongHong gateway has had no data exchange with that unit for more than 15 minutes. Raw Byte.11 values are never guessed into Toshiba letter codes.

## Scheme B: Sections dashboard

Import or paste [`dashboards/toshiba_vrf_sections.yaml`](dashboards/toshiba_vrf_sections.yaml) into a Sections dashboard.

The template includes:

- Conditional fault alert banner
- Gateway connectivity plus refresh / rescan actions
- Room climate tiles
- Fault logbook and diagnostic sensors

Replace the example entity IDs with the IDs created on your system (**Developer tools → States**).

## Scheme C: VRF management panel

When **Enable VRF panel** is on, Home Assistant shows **东芝空调管理** in the sidebar. The panel is a bundled ES-module Web Component; HAOS users do not need a Node server.

The panel provides:

- Home Assistant device / entity names, with area and address on a second line. Click the name to open the native more-info dialog
- KPI strip for running, faulted, and hydro units
- Hydro / floor-heating badges, semantic run-state pills, hidden fan speed for hydro modules, and a **配置设备类型** mode for the per-unit type switch
- Separated daily HVAC actions and diagnostic actions, plus a selection batch bar
- Batch on/off and batch cool 25°C; batch cool always skips hydro / floor-heating modules, even when they are selected
- 批量开关与批量制冷 25°C；批量制冷始终跳过地暖水模块（仅支持制热和关闭），即使已经勾选
- Fault pills with ASCII codes, mapped descriptions, and `0xFF` communication loss
- Clickable fault drawer with meaning, causes, self-check steps, and repair boundary
- Searchable Toshiba fault catalog filtered by 地暖水模块 / VRF 多联机 / 中央控制
- One-shot **查故障码** (`0x50 0x04`) that leaves periodic polling off
- Collapsible connection history and raw HEX / mapping editor

## Real-device Toshiba fault-code verification

ZhongHong gateways report a numeric fault byte. ZhongHong’s own documentation states that gateway codes are **reference only**. Always confirm the code on the Toshiba indoor or outdoor unit display.

Recommended procedure:

1. Trigger or observe a real fault.
2. Download diagnostics, or open the Scheme C panel and inspect the highlighted Byte.11 value.
3. Read the code shown on the Toshiba unit (for example `P01`, `E04`, or a service code).
4. Save a mapping such as `0x1A=排水泵异常` in Options or the panel editor.
5. Leave periodic experimental `0x50 0x04` polling off unless you have confirmed that your B17 firmware returns ASCII fault records. Use the panel **查故障码** button for a single probe. If the gateway does not answer, the panel reports that the firmware may not support `0x50 0x04`.

## Protocol reliability fixes in 2.0.0

- Checksum is the modulo-256 sum of all preceding bytes.
- TCP receive buffer reassembles split and sticky frames.
- Unknown mode/fan values, including auto fan `0x00`, keep the rest of the status payload.
- Reconnect closes the old socket, uses a lock, exponential backoff (`2s → 5s → 10s → 30s`), and relaxed TCP keepalive.

## Development

```bash
python3 -m pip install ruff pytest attrs
ruff check .
ruff format --check .
pytest
```

## License

MIT. See [LICENSE](LICENSE).
