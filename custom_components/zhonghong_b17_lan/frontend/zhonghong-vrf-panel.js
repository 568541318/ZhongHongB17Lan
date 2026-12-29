const MODE_LABELS = {
  COOL: "制冷",
  HEAT: "制热",
  DRY: "除湿",
  FAN_ONLY: "送风",
  AUTO: "自动",
  OFF: "关机",
};

const FAN_LABELS = {
  AUTO: "自动",
  HIGH: "高风",
  MID: "中风",
  LOW: "低风",
  MIDHIGH: "中高",
  MIDLOW: "中低",
  BREEZE: "微风",
};

const EVENT_LABELS = {
  fault: "故障",
  recover: "恢复",
  reconnect: "重连中",
  reconnect_failed: "重连失败",
  disconnect: "断开",
  connected: "在线",
  ascii_fault: "ASCII故障",
};

const FAMILY_LABELS = {
  hydro: "地暖水模块",
  vrf: "VRF 多联机",
  central: "中央控制",
};

const TYPE_LABELS = {
  auto: "自动",
  indoor: "空调内机",
  hydro: "地暖水模块",
};

function asciiFaultActive(value) {
  const text = String(value ?? "")
    .replaceAll("\0", "")
    .trim();
  return Boolean(text) && !/^0+$/.test(text);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

class ZhonghongVrfPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._snapshot = null;
    this._selected = new Set();
    this._busy = false;
    this._error = "";
    this._notice = "";
    this._mappingDraft = "";
    this._mappingDraftDirty = false;
    this._timer = null;
    this._unsub = null;
    this._drawerKey = "";
    this._faultQuery = "";
    this._faultFamily = "all";
    this._mapCodeDraft = "";
    this._mapLabelDraft = "";
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._subscribe();
      this._refresh();
      this._timer = window.setInterval(() => this._refresh(true), 5000);
    }
  }

  set panel(_panel) {}

  disconnectedCallback() {
    if (this._timer) {
      window.clearInterval(this._timer);
      this._timer = null;
    }
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
  }

  async _call(type, extra = {}) {
    if (!this._hass) {
      return null;
    }
    return this._hass.connection.sendMessagePromise({ type, ...extra });
  }

  async _subscribe() {
    if (!this._hass?.connection?.subscribeMessage) {
      return;
    }
    try {
      this._unsub = await this._hass.connection.subscribeMessage(
        (snapshot) => {
          this._applySnapshot(snapshot);
          this._render();
        },
        { type: "zhonghong_b17_lan/subscribe" }
      );
    } catch (_err) {
      this._unsub = null;
    }
  }

  _applySnapshot(snapshot) {
    this._snapshot = snapshot;
    if (!this._mappingDraftDirty) {
      this._mappingDraft = this._mappingText(snapshot.fault_mapping || {});
    }
  }

  async _refresh(silent = false) {
    if (!this._hass || this._busy) {
      return;
    }
    try {
      const snapshot = await this._call("zhonghong_b17_lan/snapshot");
      this._applySnapshot(snapshot);
      this._error = "";
      this._render();
    } catch (err) {
      if (!silent) {
        this._error = err?.message || "无法读取网关状态";
        this._render();
      }
    }
  }

  _mappingText(mapping) {
    return Object.entries(mapping)
      .map(([code, label]) => `${code}=${label}`)
      .join("\n");
  }

  async _run(action) {
    this._busy = true;
    this._render();
    try {
      await action();
      this._busy = false;
      await this._refresh();
    } catch (err) {
      this._busy = false;
      this._error = err?.message || "操作失败";
      this._render();
    }
  }

  _selectedUnits() {
    return [...this._selected].map((key) => {
      const [addr_out, addr_in] = key.split("-").map(Number);
      return { addr_out, addr_in };
    });
  }

  _unitByKey(key) {
    return (this._snapshot?.units || []).find(
      (unit) => `${unit.addr_out}-${unit.addr_in}` === key
    );
  }

  _toggleAll(checked) {
    this._selected.clear();
    if (checked && this._snapshot) {
      for (const unit of this._snapshot.units) {
        this._selected.add(`${unit.addr_out}-${unit.addr_in}`);
      }
    }
    this._render();
  }

  _formatTime(ts) {
    if (!ts) {
      return "--";
    }
    const date = new Date(ts * 1000);
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
  }

  _hexBytes(frame) {
    const bytes = (frame.hex || "").split(" ").filter(Boolean);
    const highlights = new Set(frame.fault_byte_indexes || []);
    return bytes
      .map((byte, index) => {
        const cls = highlights.has(index) ? "hex-byte fault" : "hex-byte";
        return `<span class="${cls}" title="Byte.${index}">${escapeHtml(byte)}</span>`;
      })
      .join(" ");
  }

  _displayName(unit) {
    return unit.display_name || unit.name || unit.address;
  }

  _modeText(unit) {
    const modeName = MODE_LABELS[unit.mode] || unit.mode || "";
    if (unit.is_on) {
      return modeName || "--";
    }
    if (modeName) {
      return `关机（${modeName}）`;
    }
    return "关机";
  }

  _faultText(unit) {
    const asciiActive = asciiFaultActive(unit.ascii_fault);
    if (unit.error_code == null && !asciiActive) {
      return "未知";
    }
    if (unit.error_code === 0 && !asciiActive) {
      return "0x00 正常";
    }
    const parts = [];
    if (asciiActive) {
      parts.push(unit.ascii_fault);
    } else if (unit.error_code_hex) {
      parts.push(unit.error_code_hex);
    }
    const meaning =
      unit.fault_meaning ||
      unit.fault_description ||
      (unit.error_code === 255 || unit.error_code_hex === "0xFF"
        ? "网关与空调通信超时/失联"
        : "");
    if (meaning && meaning !== "正常") {
      parts.push(meaning);
    } else if (unit.has_fault) {
      parts.push("故障");
    }
    return parts.join(" ") || "未知";
  }

  _filteredCatalog() {
    const catalog = this._snapshot?.fault_catalog || [];
    const query = this._faultQuery.trim().toLowerCase();
    return catalog.filter((item) => {
      if (this._faultFamily !== "all" && item.family !== this._faultFamily) {
        return false;
      }
      if (!query) {
        return true;
      }
      const hay = `${item.code} ${item.name} ${item.cause} ${item.fix} ${item.family_label || ""}`.toLowerCase();
      return hay.includes(query);
    });
  }

  _selfCheckSteps(unit) {
    const fix = unit?.fault_fix || "";
    if (!fix) {
      return [];
    }
    return fix
      .split(/[；;。]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }

  _scrollDrawerIntoView() {
    const drawer = this.shadowRoot?.querySelector(".drawer");
    if (drawer) {
      drawer.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  _renderDrawer() {
    const unit = this._drawerKey ? this._unitByKey(this._drawerKey) : null;
    if (!unit) {
      return "";
    }
    const steps = this._selfCheckSteps(unit);
    const actionLabel =
      unit.fault_action_label ||
      (unit.fault_action === "self" ? "用户可自查" : unit.fault_action === "repair" ? "建议直接报修" : "");
    return `
      <aside class="drawer">
        <div class="drawer-head">
          <div>
            <div class="muted">${escapeHtml(unit.address)} · ${escapeHtml(this._displayName(unit))}</div>
            <h2>${escapeHtml(this._faultText(unit))}</h2>
          </div>
          <button data-act="close_drawer">关闭</button>
        </div>
        <div class="drawer-block">
          <div class="muted">含义</div>
          <div>${escapeHtml(unit.fault_meaning || unit.fault_description || "暂无内置说明")}</div>
        </div>
        <div class="drawer-block">
          <div class="muted">可能原因</div>
          <div>${escapeHtml(unit.fault_cause || "请以本机显示和对应手册为准。")}</div>
        </div>
        <div class="drawer-block">
          <div class="muted">用户自查步骤</div>
          ${
            steps.length
              ? `<ol>${steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>`
              : `<div>${escapeHtml(unit.fault_fix || "暂无自查步骤。")}</div>`
          }
        </div>
        <div class="drawer-note">
          ${escapeHtml(actionLabel || "处理建议")}：${escapeHtml(unit.fault_fix || "确认本机故障码后，按手册自查或报修。")}
          何时报修：自查后仍反复出现，或知识库标记为建议直接报修。
        </div>
      </aside>
    `;
  }

  _captureUiState() {
    const root = this.shadowRoot;
    if (!root) {
      return null;
    }
    const search = root.getElementById("fault-search");
    const mapCode = root.getElementById("map-code");
    const mapLabel = root.getElementById("map-label");
    const mapAll = root.getElementById("map-all");
    if (search) {
      this._faultQuery = search.value;
    }
    if (mapCode) {
      this._mapCodeDraft = mapCode.value;
    }
    if (mapLabel) {
      this._mapLabelDraft = mapLabel.value;
    }
    if (mapAll) {
      this._mappingDraft = mapAll.value;
    }
    const active = root.activeElement;
    if (!active) {
      return null;
    }
    return {
      id: active.id || "",
      key: active.dataset?.key || "",
      out: active.dataset?.out || "",
      in: active.dataset?.in || "",
      tag: active.tagName,
      start: typeof active.selectionStart === "number" ? active.selectionStart : null,
      end: typeof active.selectionEnd === "number" ? active.selectionEnd : null,
    };
  }

  _restoreUiState(state) {
    const root = this.shadowRoot;
    const search = root.getElementById("fault-search");
    if (search) {
      search.value = this._faultQuery;
    }
    const mapCode = root.getElementById("map-code");
    if (mapCode) {
      mapCode.value = this._mapCodeDraft || "";
    }
    const mapLabel = root.getElementById("map-label");
    if (mapLabel) {
      mapLabel.value = this._mapLabelDraft || "";
    }
    const mapAll = root.getElementById("map-all");
    if (mapAll) {
      mapAll.value = this._mappingDraft || "";
    }
    if (!state) {
      return;
    }
    let active = null;
    if (state.id) {
      active = root.getElementById(state.id);
    } else if (state.key) {
      active = root.querySelector(`input.unit-select[data-key="${CSS.escape(state.key)}"]`);
    } else if (state.out && state.in) {
      active = root.querySelector(
        `${state.tag === "SELECT" ? "select" : "button"}[data-out="${CSS.escape(state.out)}"][data-in="${CSS.escape(state.in)}"]`
      );
    }
    if (!active) {
      return;
    }
    active.focus();
    if (state.start != null && typeof active.setSelectionRange === "function") {
      active.setSelectionRange(state.start, state.end ?? state.start);
    }
  }

  _render() {
    const uiState = this._captureUiState();
    const snap = this._snapshot;
    const connected = snap?.gateway?.connected;
    const units = snap?.units || [];
    const events = [...(snap?.events || [])].reverse().slice(0, 20);
    const frames = [...(snap?.frames || [])].reverse();
    const latestRx = frames.find((item) => item.direction === "rx") || frames[0];
    const allSelected = units.length > 0 && this._selected.size === units.length;
    const catalog = this._filteredCatalog();
    const hydroCount = units.filter((unit) => unit.is_hydro).length;

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          min-height: 100%;
          max-width: 100%;
          box-sizing: border-box;
          background: var(--primary-background-color, #f4f6f8);
          color: var(--primary-text-color, #1f2933);
          font-family: var(--paper-font-body1_-_font-family, "Segoe UI", sans-serif);
        }
        .wrap { padding: 16px 20px 28px; max-width: 100%; box-sizing: border-box; }
        .header {
          display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
          justify-content: space-between; margin-bottom: 16px;
        }
        h1 { font-size: 22px; margin: 0; font-weight: 650; }
        .status-pill {
          display: inline-flex; align-items: center; gap: 8px;
          color: var(--secondary-text-color, #52606d); font-size: 13px;
        }
        .dot { width: 8px; height: 8px; border-radius: 50%; background: #9aa5b1; flex: 0 0 auto; }
        .dot.on { background: #2f9e44; }
        .dot.off { background: #e03131; }
        .toolbar { display: flex; flex-wrap: wrap; gap: 8px; }
        button, .btn {
          border: 1px solid var(--divider-color, #d9e2ec);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #1f2933);
          border-radius: 8px; padding: 8px 12px; cursor: pointer; font-size: 13px;
          box-sizing: border-box;
        }
        button.primary { background: var(--primary-color, #03a9f4); color: #fff; border-color: transparent; }
        button:disabled { opacity: 0.55; cursor: default; }
        .grid {
          display: grid;
          grid-template-columns: minmax(0, 1.7fr) minmax(0, 0.9fr);
          gap: 16px;
          align-items: start;
        }
        .grid > * { min-width: 0; }
        .side {
          min-width: 0;
          display: flex;
          flex-direction: column;
          gap: 16px;
        }
        .card {
          background: var(--card-background-color, #fff);
          border-radius: 12px;
          box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(15, 23, 42, 0.08));
          padding: 16px;
          min-width: 0;
          overflow: hidden;
          box-sizing: border-box;
        }
        .card h2 { margin: 0 0 12px; font-size: 16px; }
        .table-wrap {
          overflow-x: auto;
          max-width: 100%;
          -webkit-overflow-scrolling: touch;
        }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td {
          padding: 8px 6px;
          border-bottom: 1px solid var(--divider-color, #e4e7eb);
          text-align: left;
          vertical-align: middle;
        }
        th { color: var(--secondary-text-color, #52606d); font-weight: 600; white-space: nowrap; }
        .col-check { width: 28px; padding-left: 2px; padding-right: 4px; }
        .col-room { min-width: 92px; }
        .col-addr, .col-power, .col-mode, .col-temps, .col-fan, .col-fault, .col-ops {
          white-space: nowrap;
        }
        tr.fault-row { background: color-mix(in srgb, var(--error-color, #e03131) 10%, transparent); }
        .ok { color: #2f9e44; }
        .bad { color: var(--error-color, #e03131); font-weight: 650; }
        .muted { color: var(--secondary-text-color, #7b8794); }
        .area { display: block; margin-top: 2px; font-size: 12px; color: var(--secondary-text-color, #7b8794); }
        .badge {
          display: inline-block; margin-top: 4px; padding: 1px 8px; border-radius: 999px;
          background: #fff4e6; color: #d9480f; font-size: 12px; font-weight: 650;
        }
        .fault-btn {
          border: 0; background: transparent; padding: 0; color: inherit; font: inherit;
          cursor: pointer; text-align: left;
        }
        .fault-btn.bad {
          background: #e03131; color: #fff; border-radius: 8px; padding: 4px 8px;
        }
        .ops-row {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          max-width: 100%;
        }
        .ops-row button {
          padding: 4px 10px;
          font-size: 12px;
          white-space: nowrap;
          flex: 0 0 auto;
        }
        .timeline { display: flex; flex-direction: column; gap: 10px; max-height: 220px; overflow: auto; }
        .event { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; gap: 8px; align-items: start; }
        .event > div { min-width: 0; overflow-wrap: anywhere; }
        .tag {
          font-size: 12px; padding: 2px 8px; border-radius: 999px;
          background: var(--secondary-background-color, #f0f4f8); white-space: nowrap;
        }
        .hex {
          font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
          background: var(--secondary-background-color, #f8fafc);
          border-radius: 8px; padding: 10px; line-height: 1.8; word-break: break-all;
          overflow-x: auto; max-width: 100%; box-sizing: border-box;
        }
        .hex-byte { padding: 1px 3px; border-radius: 4px; }
        .hex-byte.fault { background: #ffe3e3; color: #c92a2a; font-weight: 700; }
        .map-row { display: flex; gap: 8px; align-items: center; margin-top: 10px; }
        .map-row input[type="text"] { min-width: 0; flex: 1 1 auto; width: auto; }
        .map-row #map-code { flex: 0 0 90px; max-width: 90px; }
        .map-row button { white-space: nowrap; flex: 0 0 auto; }
        input[type="text"], textarea, select {
          width: 100%; box-sizing: border-box;
          border: 1px solid var(--divider-color, #d9e2ec);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #1f2933);
          border-radius: 8px; padding: 8px;
        }
        select.type-select {
          width: auto;
          min-width: 88px;
          max-width: 106px;
          padding: 4px 8px;
          font-size: 12px;
          flex: 0 0 auto;
        }
        textarea { min-height: 72px; resize: vertical; }
        .error { color: var(--error-color, #e03131); margin-bottom: 12px; }
        .notice { color: #0b7285; margin-bottom: 12px; }
        .hint { margin-top: 10px; font-size: 12px; color: var(--secondary-text-color, #7b8794); overflow-wrap: anywhere; }
        .filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0; }
        .chip {
          border-radius: 999px; padding: 4px 10px; font-size: 12px;
        }
        .chip.active { background: var(--primary-color, #03a9f4); color: #fff; border-color: transparent; }
        .catalog { max-height: 180px; overflow: auto; display: flex; flex-direction: column; gap: 6px; }
        .catalog button {
          text-align: left; width: 100%; overflow-wrap: anywhere;
        }
        .drawer {
          position: sticky; top: 12px;
          border: 1px solid var(--divider-color, #d9e2ec); border-radius: 12px; padding: 14px;
          background: var(--card-background-color, #fff);
          min-width: 0; overflow: hidden; box-sizing: border-box;
        }
        .drawer-head { display: flex; justify-content: space-between; gap: 8px; align-items: start; }
        .drawer-block { margin-top: 10px; }
        .drawer-note {
          margin-top: 12px; padding: 10px; border-radius: 8px; background: #fff4e6; color: #d9480f; font-size: 13px;
        }
        @media (max-width: 1100px) {
          .grid { grid-template-columns: minmax(0, 1fr); }
        }
        @media (max-width: 720px) {
          .wrap { padding: 12px 12px 20px; }
          .card { padding: 12px; }
          h1 { font-size: 18px; }
          .table-wrap { overflow: visible; }
          table, thead, tbody, tr, th, td { display: block; width: 100%; }
          thead { display: none; }
          tbody { display: flex; flex-direction: column; gap: 10px; }
          tr {
            border: 1px solid var(--divider-color, #e4e7eb);
            border-radius: 10px;
            padding: 8px 10px;
            box-sizing: border-box;
          }
          td {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            padding: 6px 0;
            border-bottom: 0;
            white-space: normal;
          }
          td.col-check { width: auto; padding: 0 0 4px; justify-content: flex-start; }
          td[data-label]::before {
            content: attr(data-label);
            color: var(--secondary-text-color, #52606d);
            font-weight: 600;
            flex: 0 0 auto;
          }
          td.col-room { display: block; }
          td.col-ops { justify-content: flex-end; }
          .ops-row { width: 100%; justify-content: flex-end; }
          .map-row { flex-wrap: wrap; }
          .map-row #map-label { flex: 1 1 140px; }
        }
      </style>
      <div class="wrap">
        <div class="header">
          <div>
            <h1>东芝 VRF 中央空调管理面板</h1>
            <div class="status-pill">
              <span class="dot ${connected ? "on" : "off"}"></span>
              B17 网关${connected ? "在线" : "离线"} · ${snap ? `${escapeHtml(snap.host)}:${escapeHtml(snap.port)}` : "加载中"}
            </div>
          </div>
          <div class="toolbar">
            <button class="primary" data-act="all_on" ${this._busy ? "disabled" : ""}>一键全开</button>
            <button data-act="all_off" ${this._busy ? "disabled" : ""}>一键全关</button>
            <button data-act="batch_cool" ${this._busy ? "disabled" : ""}>批量制冷 25°C</button>
            <button data-act="query_ascii" ${this._busy ? "disabled" : ""}>查询东芝故障码</button>
            <button data-act="rescan" ${this._busy ? "disabled" : ""}>重新扫描</button>
            <button data-act="refresh" ${this._busy ? "disabled" : ""}>立即刷新</button>
          </div>
        </div>
        ${this._error ? `<div class="error">${escapeHtml(this._error)}</div>` : ""}
        ${this._notice ? `<div class="notice">${escapeHtml(this._notice)}</div>` : ""}
        <div class="grid">
          <section class="card matrix-card">
            <h2>室内机与水模块状态矩阵</h2>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th class="col-check"><input type="checkbox" data-act="select_all" ${allSelected ? "checked" : ""}></th>
                    <th class="col-room">房间</th>
                    <th class="col-addr">地址</th>
                    <th class="col-power">开关</th>
                    <th class="col-mode">模式</th>
                    <th class="col-temps">设定/室温</th>
                    <th class="col-fan">风速</th>
                    <th class="col-fault">故障状态</th>
                    <th class="col-ops">操作</th>
                  </tr>
                </thead>
                <tbody>
                  ${units.map((unit) => this._unitRow(unit)).join("") || `<tr><td colspan="9" class="muted">尚未发现室内机</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="hint">提示：点击勾选室内机，可进行批量控制。批量制冷默认跳过水模块${hydroCount ? `（当前 ${hydroCount} 台）` : ""}。未读取到的故障码显示为未知，不会当成正常。</div>
          </section>
          <div class="side">
            ${this._renderDrawer()}
            <section class="card">
              <h2>东芝故障码速查</h2>
              <input type="text" id="fault-search" placeholder="输入故障码，如 A01 / P10" value="${escapeHtml(this._faultQuery)}">
              <div class="filters">
                ${["all", "hydro", "vrf", "central"]
                  .map((family) => {
                    const label = family === "all" ? "全部" : FAMILY_LABELS[family];
                    return `<button class="chip ${this._faultFamily === family ? "active" : ""}" data-act="fault_family" data-family="${family}">${label}</button>`;
                  })
                  .join("")}
              </div>
              <div class="catalog">
                ${
                  catalog
                    .slice(0, 12)
                    .map(
                      (item) => `
                        <button data-act="pick_fault" data-code="${escapeHtml(item.code)}" data-family="${escapeHtml(item.family)}">
                          <strong>${escapeHtml(item.code)}</strong> · ${escapeHtml(item.family_label)} · ${escapeHtml(item.name)}
                        </button>`
                    )
                    .join("") || `<div class="muted">没有匹配的故障码</div>`
                }
              </div>
              <div class="hint">同一代码在水模块与 VRF 上含义可能不同，请按设备类型查看。</div>
            </section>
            <section class="card">
              <h2>故障与重连记录</h2>
              <div class="timeline">
                ${events.map((event) => `
                  <div class="event">
                    <span class="dot ${event.kind === "fault" ? "off" : event.kind === "recover" || event.kind === "connected" ? "on" : ""}"></span>
                    <div>
                      <div class="muted">${this._formatTime(event.ts)}</div>
                      <div>${escapeHtml(event.message)}</div>
                    </div>
                    <span class="tag">${escapeHtml(EVENT_LABELS[event.kind] || event.kind)}</span>
                  </div>
                `).join("") || `<div class="muted">暂无记录</div>`}
              </div>
              <div class="hint">最近 ${events.length} 条记录</div>
            </section>
            <section class="card">
              <h2>原始协议报文与故障码映射</h2>
              <div class="muted">报文帧 (HEX)</div>
              <div class="hex">${latestRx ? this._hexBytes(latestRx) : "暂无报文"}</div>
              <div class="map-row">
                <div>故障码映射 (Byte.11)</div>
              </div>
              <div class="map-row">
                <input type="text" id="map-code" placeholder="0x1A" value="${escapeHtml(this._mapCodeDraft)}">
                <span>→</span>
                <input type="text" id="map-label" placeholder="东芝实机故障说明" value="${escapeHtml(this._mapLabelDraft)}">
                <button data-act="add_map">保存</button>
              </div>
              <textarea id="map-all" placeholder="0x1A=排水泵异常">${escapeHtml(this._mappingDraft)}</textarea>
              <div class="hint">说明：Byte.11 为故障码字段，高亮显示当前故障码。请以东芝室内机/室外机显示为准后写入映射。映射说明中若含 A01 这类字母码，会自动补全知识库。</div>
            </section>
          </div>
        </div>
      </div>
    `;

    this.shadowRoot.querySelectorAll("button[data-act], input[data-act]").forEach((el) => {
      el.addEventListener("click", (ev) => this._onAction(ev));
    });
    this.shadowRoot.querySelectorAll("input.unit-select").forEach((el) => {
      el.addEventListener("change", (ev) => {
        const key = ev.target.dataset.key;
        if (ev.target.checked) {
          this._selected.add(key);
        } else {
          this._selected.delete(key);
        }
      });
    });
    this.shadowRoot.querySelectorAll("select.unit-type").forEach((el) => {
      el.addEventListener("change", (ev) => this._onUnitTypeChange(ev));
    });
    const search = this.shadowRoot.getElementById("fault-search");
    if (search) {
      search.addEventListener("input", () => {
        this._faultQuery = search.value;
        this._render();
      });
    }
    const mapCode = this.shadowRoot.getElementById("map-code");
    if (mapCode) {
      mapCode.addEventListener("input", () => {
        this._mapCodeDraft = mapCode.value;
      });
    }
    const mapLabel = this.shadowRoot.getElementById("map-label");
    if (mapLabel) {
      mapLabel.addEventListener("input", () => {
        this._mapLabelDraft = mapLabel.value;
      });
    }
    const mapAll = this.shadowRoot.getElementById("map-all");
    if (mapAll) {
      mapAll.addEventListener("input", () => {
        this._mappingDraft = mapAll.value;
        this._mappingDraftDirty = true;
      });
      mapAll.addEventListener("change", () => {
        this._mappingDraft = mapAll.value;
        this._mappingDraftDirty = true;
        this._run(async () => {
          await this._call("zhonghong_b17_lan/save_fault_mapping", {
            mapping: mapAll.value,
          });
          this._mappingDraftDirty = false;
        });
      });
    }
    this._restoreUiState(uiState);
  }

  _unitRow(unit) {
    const key = `${unit.addr_out}-${unit.addr_in}`;
    const fault = unit.has_fault || asciiFaultActive(unit.ascii_fault);
    const faultText = this._faultText(unit);
    const mode = this._modeText(unit);
    const fan = FAN_LABELS[unit.fan_mode] || unit.fan_mode || "--";
    const temps =
      unit.target_temperature == null && unit.current_temperature == null
        ? "--"
        : `${unit.target_temperature ?? "--"}°C/${unit.current_temperature ?? "--"}°C`;
    const faultClass = fault ? "bad" : unit.error_code == null ? "muted" : "ok";
    return `
      <tr class="${fault ? "fault-row" : ""}">
        <td class="col-check"><input class="unit-select" type="checkbox" data-key="${escapeHtml(key)}" ${this._selected.has(key) ? "checked" : ""}></td>
        <td class="col-room">
          <strong>${escapeHtml(this._displayName(unit))}</strong>
          ${unit.area_name ? `<span class="area">${escapeHtml(unit.area_name)}</span>` : ""}
          ${unit.is_hydro ? `<span class="badge">水模块/地暖</span>` : ""}
        </td>
        <td class="col-addr" data-label="地址">${escapeHtml(unit.address)}</td>
        <td class="col-power" data-label="开关">${unit.is_on == null ? "未知" : unit.is_on ? "开启" : "关闭"}</td>
        <td class="col-mode" data-label="模式">${escapeHtml(mode)}</td>
        <td class="col-temps" data-label="设定/室温">${escapeHtml(temps)}</td>
        <td class="col-fan" data-label="风速">${unit.is_on ? escapeHtml(fan) : "--"}</td>
        <td class="col-fault" data-label="故障状态">
          <button class="fault-btn ${faultClass}" data-act="open_fault" data-key="${escapeHtml(key)}">${escapeHtml(faultText)}</button>
        </td>
        <td class="col-ops" data-label="操作">
          <div class="ops-row">
            <button data-act="toggle" data-out="${escapeHtml(unit.addr_out)}" data-in="${escapeHtml(unit.addr_in)}" data-on="${unit.is_on ? "1" : "0"}">${unit.is_on ? "关闭" : "开启"}</button>
            <select class="type-select unit-type" data-out="${escapeHtml(unit.addr_out)}" data-in="${escapeHtml(unit.addr_in)}">
              ${["auto", "indoor", "hydro"]
                .map(
                  (value) =>
                    `<option value="${value}" ${unit.unit_type === value ? "selected" : ""}>${TYPE_LABELS[value]}</option>`
                )
                .join("")}
            </select>
          </div>
        </td>
      </tr>
    `;
  }

  async _onUnitTypeChange(ev) {
    const addr_out = Number(ev.currentTarget.dataset.out);
    const addr_in = Number(ev.currentTarget.dataset.in);
    const unit_type = ev.currentTarget.value;
    await this._run(() =>
      this._call("zhonghong_b17_lan/set_unit_type", { addr_out, addr_in, unit_type })
    );
  }

  async _onAction(ev) {
    const act = ev.currentTarget.dataset.act;
    if (act === "select_all") {
      this._toggleAll(ev.currentTarget.checked);
      return;
    }
    if (act === "refresh") {
      await this._run(() => this._call("zhonghong_b17_lan/refresh"));
      return;
    }
    if (act === "rescan") {
      await this._run(() => this._call("zhonghong_b17_lan/rescan"));
      return;
    }
    if (act === "all_on") {
      await this._run(() => this._call("zhonghong_b17_lan/batch_control", { action: "all_on" }));
      return;
    }
    if (act === "all_off") {
      await this._run(() => this._call("zhonghong_b17_lan/batch_control", { action: "all_off" }));
      return;
    }
    if (act === "query_ascii") {
      this._busy = true;
      this._render();
      try {
        const result = await this._call("zhonghong_b17_lan/query_ascii_faults");
        this._busy = false;
        this._notice = result?.message || "";
        if (result?.snapshot) {
          this._applySnapshot(result.snapshot);
        }
        this._error = result?.ok === false ? result.message : "";
        this._render();
      } catch (err) {
        this._busy = false;
        this._error = err?.message || "查询东芝故障码失败";
        this._render();
      }
      return;
    }
    if (act === "batch_cool") {
      const units = this._selectedUnits();
      const selectedHydro = (this._snapshot?.units || []).filter((unit) => {
        const key = `${unit.addr_out}-${unit.addr_in}`;
        return unit.is_hydro && this._selected.has(key);
      });
      if (selectedHydro.length) {
        const names = selectedHydro.map((unit) => this._displayName(unit)).join("、");
        const confirmed = window.confirm(
          `已选中水模块 ${names}。批量制冷会向这些水模块下发 25°C 制冷，确认继续？`
        );
        if (!confirmed) {
          return;
        }
      } else if (!units.length) {
        this._notice = "批量制冷 25°C 已默认跳过水模块。若要包含水模块，请先勾选对应行。";
      }
      await this._run(async () => {
        const result = await this._call("zhonghong_b17_lan/batch_control", {
          action: units.length ? "set_selected" : "all_on",
          units,
          hvac_mode: "cool",
          temperature: 25,
          turn_on: true,
          skip_hydro: units.length === 0,
        });
        const skipped = result?.skipped_hydro || [];
        if (skipped.length) {
          const labels = skipped.map((item) => item.address).join("、");
          this._notice = `批量制冷 25°C 已跳过水模块 ${labels}。若要包含水模块，请先勾选对应行。`;
        }
        return result;
      });
      return;
    }
    if (act === "toggle") {
      const addr_out = Number(ev.currentTarget.dataset.out);
      const addr_in = Number(ev.currentTarget.dataset.in);
      const turn_on = ev.currentTarget.dataset.on !== "1";
      await this._run(() =>
        this._call("zhonghong_b17_lan/batch_control", {
          action: "unit",
          addr_out,
          addr_in,
          turn_on,
        })
      );
      return;
    }
    if (act === "open_fault") {
      this._drawerKey = ev.currentTarget.dataset.key;
      this._render();
      this._scrollDrawerIntoView();
      return;
    }
    if (act === "close_drawer") {
      this._drawerKey = "";
      this._render();
      return;
    }
    if (act === "fault_family") {
      this._faultFamily = ev.currentTarget.dataset.family || "all";
      this._render();
      return;
    }
    if (act === "pick_fault") {
      this._faultQuery = ev.currentTarget.dataset.code || "";
      const match = (this._snapshot?.units || []).find((unit) => {
        const code = (
          (asciiFaultActive(unit.ascii_fault) && unit.ascii_fault) ||
          unit.fault_code_ascii ||
          ""
        ).toUpperCase();
        return code === String(this._faultQuery).toUpperCase();
      });
      if (match) {
        this._drawerKey = `${match.addr_out}-${match.addr_in}`;
      }
      this._render();
      this._scrollDrawerIntoView();
      return;
    }
    if (act === "add_map") {
      const code = this.shadowRoot.getElementById("map-code")?.value?.trim();
      const label = this.shadowRoot.getElementById("map-label")?.value?.trim();
      if (!code || !label) {
        return;
      }
      const next = `${this._mappingDraft ? `${this._mappingDraft}\n` : ""}${code}=${label}`;
      this._mappingDraft = next;
      this._mappingDraftDirty = true;
      this._mapCodeDraft = "";
      this._mapLabelDraft = "";
      await this._run(async () => {
        await this._call("zhonghong_b17_lan/save_fault_mapping", { mapping: next });
        this._mappingDraftDirty = false;
      });
    }
  }
}

customElements.define("zhonghong-vrf-panel", ZhonghongVrfPanel);
