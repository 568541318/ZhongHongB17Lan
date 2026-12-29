# Changelog

## [2.0.0] - 2026-12-29

### Breaking changes

- Integration domain renamed from `ZhongHongB17Lan` to lowercase `zhonghong_b17_lan` for HACS and Hassfest compliance.
- YAML platform setup (`climate: - platform: ZhongHongB17Lan`) is removed. Configure the gateway from **Settings → Devices & services → Add integration**.
- Entity unique IDs and device identifiers changed. Recreate dashboards and automations after upgrading.
- Climate entities now use the Home Assistant 2026.11+ native temperature API (`native_temperature_unit`, `native_current_temperature`, `native_target_temperature`). Minimum Home Assistant version is **2026.11.0**.

### Added

- UI Config Flow (host, port, gateway address) with connection validation and indoor-unit discovery.
- Options Flow for polling interval, experimental `0x50 0x04` ASCII fault query, custom Toshiba fault-code mapping, and the sidebar panel toggle.
- Device Registry: one gateway device plus one device per indoor unit (`via_device`).
- Fault monitoring: climate extra attributes, per-unit problem binary sensors, diagnostic fault-code / description sensors, gateway connectivity sensor.
- Gateway buttons: refresh status and rescan devices.
- Configurable low-frequency polling fallback (default 60s, `0` disables) alongside local push.
- `diagnostics.py` export of sanitized entry data, connection stats, unit states/faults, and recent raw HEX frames.
- Scheme B native Sections dashboard template: `dashboards/toshiba_vrf_sections.yaml`.
- Scheme C bundled VRF management panel (`东芝空调管理`) with WebSocket API, batch control, event timeline, Byte.11 HEX viewer, and inline fault mapping editor.
- In-memory ring buffer of recent reconnect/fault events and raw frames.

### Fixed

- Checksum validation compared the received checksum byte with itself and accepted corrupted frames.
- TCP split/sticky packets across `recv()` calls were dropped; a persistent receive buffer now reassembles frames.
- Unknown mode/fan bytes (including ZhongHong auto fan `0x00`) no longer abort parsing or drop `error_code`.
- Socket cleanup, reconnect storms, recursive `query_all_status()` inside `open_socket()`, missing thread lock, and aggressive TCP keepalive.

### Notes

- ZhongHong gateway fault codes are advisory. Confirm the real Toshiba fault on the indoor/outdoor unit display, then store verified mappings in Options or the Scheme C panel.
- Experimental `0x50 0x04` ASCII fault query is **off by default**.

## [1.0.0] - 2026-06-29

- Initial YAML climate platform for ZhongHong B17 LAN gateways.
