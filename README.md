# ZhongHong B17 LAN

Home Assistant custom integration for **Toshiba VRF central air conditioning** controlled through a **ZhongHong B17 LAN gateway**.

- Domain: `zhonghong_b17_lan`
- Version: `2.0.0`
- Minimum Home Assistant: **2026.11.0**
- Target runtime: Home Assistant OS 18.4, Core 2026.12.3

This release replaces the v1 YAML climate platform with a HACS-ready UI integration, fault monitoring, a native Sections dashboard template, and an optional VRF management panel.

## Features

- Local TCP push on port `9999`, plus optional fallback polling
- Automatic indoor-unit discovery
- Climate control: power, mode, target temperature, fan speed
- Fault monitoring from status Byte.11 (`error_code`), never treating unread values as normal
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
| Custom Toshiba fault mapping | empty | JSON or lines such as `0x1A=排水泵异常` |
| Enable VRF panel | On | Registers the **东芝空调管理** sidebar panel |

## Entities

For each indoor unit:

- `climate` — control and state, with `error_code`, `error_code_hex`, `has_fault`, `fault_description`
- `binary_sensor` (`problem`) — fault present
- `sensor` — raw fault code and mapped description (`diagnostic`)

For the gateway:

- `binary_sensor` (`connectivity`)
- `button` — 立即刷新状态 / 重新扫描设备

Unread fault values stay unknown. A numeric `0x00` is normal. Any non-zero code is a fault.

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

- Batch on/off and batch cool 25°C
- Indoor-unit status matrix with checkboxes
- Fault and reconnect timeline
- Raw HEX frame viewer with Byte.11 highlighted
- Inline editor that saves custom fault mappings into the config entry options

## Real-device Toshiba fault-code verification

ZhongHong gateways report a numeric fault byte. ZhongHong’s own documentation states that gateway codes are **reference only**. Always confirm the code on the Toshiba indoor or outdoor unit display.

Recommended procedure:

1. Trigger or observe a real fault.
2. Download diagnostics, or open the Scheme C panel and inspect the highlighted Byte.11 value.
3. Read the code shown on the Toshiba unit (for example `P01`, `E04`, or a service code).
4. Save a mapping such as `0x1A=排水泵异常` in Options or the panel editor.
5. Leave the experimental `0x50 0x04` query off unless you have confirmed that your B17 firmware returns ASCII fault records.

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
