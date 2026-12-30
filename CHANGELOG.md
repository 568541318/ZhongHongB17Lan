# Changelog

## [2.1.3] - 2026-12-30

### 中文

#### 变更

- 地暖水模块的 climate 实体只提供 `heat`（制热）和 `off`（关闭）。制冷、自动、除湿、送风不再出现在水模块上。
- 水模块开机时始终报告 `heat`，与对外公布的 `[heat, off]` 模式一致。开机时若残留非制热模式，会补发制热指令。
- 通过 climate 实体将水模块设为制冷、自动、除湿或送风时，立即报错 `水模块仅支持制热和关闭`，且不会向网关发送任何指令。`set_temperature` 若同时带有非法模式，会在写温度之前拒绝。
- 管理面板和 WebSocket `batch_control` 同样限制水模块：单机非法模式会被拒绝；批量制冷始终跳过水模块（即使已勾选），并在 `skipped_hydro` 中返回被跳过的地址。水模块的风速指令会被忽略或拒绝。
- VRF 空调内机仍保留 `[auto, cool, heat, dry, fan_only, off]`。

#### 兼容性

- 实体 unique ID 与设备标识符保持不变。
- 面板 JS 缓存刷新参数跟随 `?v=2.1.3`。

### English

#### Changed

- Floor-heating hydro / water modules now advertise only `heat` and `off` on the climate entity. Cool, auto, dry, and fan-only are no longer offered on those units.
- A hydro module that is on always reports `heat`, matching the advertised `[heat, off]` modes. Turning a hydro module on also forces `HEAT` when a leftover non-heat mode is still stored.
- Setting cool, auto, dry, or fan-only on a hydro climate entity raises `水模块仅支持制热和关闭` and sends no gateway command. `set_temperature` rejects an illegal mode before writing the setpoint.
- The management panel and WebSocket `batch_control` enforce the same rule: a single hydro unit rejects unsupported modes; batch cool always skips hydro modules, even when they are selected, and returns those addresses in `skipped_hydro`. Fan-mode commands for hydro units are ignored or rejected.
- VRF indoor units keep `[auto, cool, heat, dry, fan_only, off]`.

#### Compatibility

- Entity unique IDs and device identifiers are unchanged.
- Panel JS cache-busting URL now follows `?v=2.1.3`.

## [2.1.2] - 2026-12-30

### Added

- Clicking an indoor-unit or hydro-module name in the management panel opens Home Assistant's native more-info dialog. Snapshots now include the climate `entity_id`.
- Climate icons follow the resolved unit type: `mdi:air-conditioner` for VRF indoor units and `mdi:heating-coil` for hydro / floor-heating modules. The icon updates live after a type change.
- New climate, fault, and diagnostic entities use pinyin object IDs `kongtiao_XX_YY` instead of the slugified `kong_diao_XX_YY` form. Device friendly names stay `空调 XX-XX`.

### Changed

- Hydro / floor-heating climate entities no longer advertise fan mode, dry, or fan-only. The panel 风速 column shows `--` for those units.
- Unmapped non-zero Byte.11 codes without an ASCII letter now read `设备故障 (0xNN) · 请核对线控器`. Custom mappings, `0x00` 正常, `0xFF` communication loss, and ASCII-enriched faults are unchanged.
- Panel JS cache-busting URL now follows `?v=2.1.2`.

### Fixed

- A successful gateway reconnect now records event kind `reconnected`, which the panel shows as a green **已重连** badge. In-progress `reconnect` stays grey **重连中**.

### Compatibility

- Entity unique IDs and device identifiers are unchanged.
- On setup, existing registry entries whose object ID starts with `kong_diao_` are renamed to `kongtiao_` when the target ID is free, including entities Home Assistant restores during platform setup. User-customized IDs are left alone. Dashboards and automations that hard-code `kong_diao_*` entity IDs should be updated after the upgrade.
- Switching a unit between indoor AC and hydro does not change the `kongtiao_` prefix.

## [2.1.1] - 2026-12-29

### Fixed

- Management panel layout no longer lets the indoor-unit table overflow the left card into the fault-catalog column. Grid tracks use `minmax(0, …)`, cards contain overflow, and the status table stays inside the left card on desktop, tablet, and phone widths.
- Panel JS cache-busting URL now follows `?v=2.1.1`.
- Clicking a unit fault pill or catalog item now sets the lookup search, resets the family filter to 全部, and expands the matching hydro / VRF / central entry.
- The top **批量制冷 25°C** button always cools all indoor units. Selected-unit cooling stays on the batch bar, including the hydro confirmation.
- Fault lookup keeps its scroll position across the 5-second refresh unless a fault click needs to reveal a match.
- Rescan drops disappeared units from the selection so the batch-bar count stays accurate.
- Phone layout shows a select-all control, and row checkboxes have a larger hit area.
- Mapping textarea refreshes from the server when the local draft is clean, and still keeps an in-progress clear or edit.
- Rapid double-clicks no longer send overlapping panel commands. Row power buttons, type selects, and mapping save disable while a command is in flight.
- Shared fault codes such as `F10` highlight only the matching hydro / VRF / central catalog row.
- Fault-pill clicks still update the lookup search on Safari / Home Assistant iOS, where the search box may keep focus.
- Partial unit selection marks both select-all checkboxes as indeterminate.
- Detach and re-attach restart polling and the WebSocket subscription without leaking a pending subscribe.
- Null snapshots and missing `units` arrays no longer throw in the panel.
- Catalog clicks for shared codes such as `F10` open the matching family unit drawer, and clear a stale drawer when no live unit matches.

### Changed

- Redesigned the management panel for daily use: KPI strip, separated HVAC / diagnostic toolbars, contextual selection batch bar, dismissible ASCII notice, combined room/status columns, and a type-config mode that hides the per-unit type dropdown until needed.
- Left card title is **室内机与水模块状态**.
- Fault lookup uses divider lists with expandable cause/fix details. Connection history and raw HEX / mapping editor are collapsible so the dashboard fits a 1280×800 viewport.
- Light and dark themes follow Home Assistant CSS variables, with visible focus rings and larger mobile touch targets.

## [2.1.0] - 2026-12-29

### Added

- Management panel now reads Home Assistant device, climate entity, and area registries. Display-name priority is device `name_by_user`, renamed climate entity, device `name`, then `空调 xx-xx`. Snapshots keep the legacy `name` field and add `display_name`, `area_id`, `area_name`, and `device_id`.
- Listeners for device / entity / area registry updates refresh the panel without a manual reload, and are removed on unload.
- Split Toshiba fault knowledge base (`hydro` / `vrf` / `central`) with Chinese meaning, cause, self-check or repair guidance. `F10` and `F11` resolve differently for hydro modules and VRF indoor units.
- Structured fault fields on climate / sensor attributes, snapshots, and the event timeline: `fault_meaning`, `fault_cause`, `fault_action`, `fault_fix`.
- Built-in `0xFF` label: gateway communication loss after more than 15 minutes without data exchange.
- Clickable panel fault drawer, searchable fault catalog, and a one-shot **查询东芝故障码** button that sends `0x50 0x04` without enabling periodic polling.
- Per-unit device type in Options Flow and the panel (`auto` / `indoor` / `hydro`). Auto mode treats a target above 30°C as hydro and remembers that detection for the session.
- Configurable hydro temperature range, default 20–55°C. Indoor VRF units remain 16–30°C.
- Panel shows stored mode while a unit is off, and marks hydro rows with **水模块/地暖**.
- **批量制冷 25°C** skips hydro units unless the user explicitly selects them.

### Fixed

- Panel **保存** button in the fault-mapping row no longer wraps onto two lines.
- Fault column now shows `ascii_fault`, `fault_description`, and the built-in `0xFF` communication-loss text instead of only `0x00 正常` / `0xNN 故障`.

### Fixed after audit

- Climate `min_temp` / `max_temp` stay live properties so a hydro unit can accept 45°C after auto-detect or a type switch.
- Registry listeners ignore unrelated HA devices/entities/areas and always unsubscribe on unload or failed setup.
- Climate entity `area_id` now overrides the parent device area.
- Panel 5-second refresh keeps search text, mapping drafts, focus, drawer, checkboxes, and filter pills.
- Batch cool reports skipped hydro addresses. VRF `F11` and `L07` resolve separately from the hydro table.
- ASCII placeholders such as `00` / `0000` are treated as no fault, so normal panel rows stay green.
- Clearing the fault-mapping textarea is no longer overwritten by the 5-second panel refresh.
- Panel JS URLs include `?v=<manifest version>` so HACS upgrades do not keep serving cached v2.0.0 frontend code.
- Climate and panel control commands now report `网关离线，指令未发送` when the gateway send fails.
- Opening a fault drawer on a narrow screen scrolls the troubleshooting card into view.

### Compatibility

- No unique ID, device identifier, or existing snapshot field was removed. HACS can upgrade v2.0.0 to v2.1.0 without reconfiguration.
- Periodic `0x50 0x04` polling remains off by default.
- Raw Byte.11 values are still never guessed into Toshiba letter codes.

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
