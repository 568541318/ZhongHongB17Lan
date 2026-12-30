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
  reconnected: "已重连",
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

const LETTER_CODE_RE = /\b([A-Za-z][0-9]{2})\b/;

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

function extractLetterCode(unit) {
  const candidates = [
    asciiFaultActive(unit?.ascii_fault) ? unit.ascii_fault : "",
    unit?.fault_code_ascii || "",
    unit?.fault_meaning || "",
    unit?.fault_description || "",
  ];
  for (const raw of candidates) {
    const match = String(raw).toUpperCase().match(LETTER_CODE_RE);
    if (match) {
      return match[1].toUpperCase();
    }
  }
  return "";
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
    this._typeConfigMode = false;
    this._expandedFault = "";
    this._highlightFault = "";
    this._connOpen = true;
    this._hexOpen = false;
    this._catalogScrollTop = 0;
    this._scrollCatalogOnNextRender = false;
    this._disconnected = false;
    this._subscribing = false;
    this._skipSearchCapture = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (this.isConnected) {
      this._startLiveUpdates();
    }
  }

  set panel(_panel) {}

  connectedCallback() {
    this._disconnected = false;
    if (this._hass) {
      this._startLiveUpdates();
    }
  }

  disconnectedCallback() {
    this._disconnected = true;
    this._stopLiveUpdates();
  }

  _startLiveUpdates() {
    if (!this._hass || this._disconnected || !this.isConnected) {
      return;
    }
    if (!this._unsub && !this._subscribing) {
      this._subscribe();
    }
    if (!this._timer) {
      this._refresh();
      this._timer = window.setInterval(() => this._refresh(true), 5000);
    }
  }

  _stopLiveUpdates() {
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
    if (!this._hass?.connection?.subscribeMessage || this._unsub || this._subscribing) {
      return;
    }
    this._subscribing = true;
    try {
      const unsub = await this._hass.connection.subscribeMessage(
        (snapshot) => {
          if (this._disconnected || !this.isConnected) {
            return;
          }
          this._applySnapshot(snapshot);
          this._render();
        },
        { type: "zhonghong_b17_lan/subscribe" }
      );
      if (this._disconnected || !this.isConnected) {
        unsub?.();
        return;
      }
      this._unsub = unsub;
    } catch (_err) {
      this._unsub = null;
    } finally {
      this._subscribing = false;
    }
  }

  _applySnapshot(snapshot) {
    if (!snapshot || typeof snapshot !== "object") {
      return;
    }
    this._snapshot = snapshot;
    if (!this._mappingDraftDirty) {
      this._mappingDraft = this._mappingText(snapshot.fault_mapping || {});
    }
    this._pruneSelection();
  }

  _units() {
    return Array.isArray(this._snapshot?.units) ? this._snapshot.units : [];
  }

  _pruneSelection() {
    const keys = new Set(
      this._units().map((unit) => `${unit.addr_out}-${unit.addr_in}`)
    );
    for (const key of [...this._selected]) {
      if (!keys.has(key)) {
        this._selected.delete(key);
      }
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
    if (this._busy) {
      return;
    }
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
    return this._units().find(
      (unit) => `${unit.addr_out}-${unit.addr_in}` === key
    );
  }

  _toggleAll(checked) {
    this._selected.clear();
    const units = this._units();
    if (checked) {
      for (const unit of units) {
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

  _statusMeta(unit) {
    if (unit.is_on == null) {
      return { cls: "unknown", label: "未知" };
    }
    if (!unit.is_on) {
      const modeName = MODE_LABELS[unit.mode] || "";
      return { cls: "off", label: modeName ? `关机 · ${modeName}` : "关机" };
    }
    const mode = unit.mode;
    if (mode === "COOL") {
      return { cls: "cool", label: "制冷" };
    }
    if (mode === "HEAT") {
      return { cls: "heat", label: "制热" };
    }
    if (mode === "DRY") {
      return { cls: "dry", label: "除湿" };
    }
    if (mode === "FAN_ONLY") {
      return { cls: "fan", label: "送风" };
    }
    if (mode === "AUTO") {
      return { cls: "auto", label: "自动" };
    }
    return { cls: "on", label: MODE_LABELS[mode] || "运行" };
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

  _faultPill(unit) {
    const asciiActive = asciiFaultActive(unit.ascii_fault);
    const fault = unit.has_fault || asciiActive;
    if (unit.error_code == null && !asciiActive) {
      return { cls: "unknown", label: "未知", title: "尚未读取到故障码" };
    }
    if (!fault && unit.error_code === 0) {
      return { cls: "ok", label: "正常", title: "0x00 正常" };
    }
    const code = extractLetterCode(unit) || unit.error_code_hex || unit.ascii_fault || "故障";
    return { cls: "bad", label: code, title: this._faultText(unit) };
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

  _scrollHighlightIntoView() {
    const item = this.shadowRoot?.querySelector(".catalog-item.highlight");
    if (item) {
      item.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  _faultHighlightKey(family, code) {
    const normalized = String(code || "").toUpperCase();
    if (!normalized) {
      return "";
    }
    return family ? `${family}:${normalized}` : normalized;
  }

  _isHighlightMatch(item) {
    const highlight = String(this._highlightFault || "");
    if (!highlight) {
      return false;
    }
    if (highlight.includes(":")) {
      return `${item.family}:${item.code}`.toUpperCase() === highlight.toUpperCase();
    }
    return item.code.toUpperCase() === highlight.toUpperCase();
  }

  _prepareProgrammaticFaultSearch() {
    this._skipSearchCapture = true;
    this.shadowRoot?.getElementById("fault-search")?.blur();
  }

  _syncSelectAllState() {
    const units = this._units();
    const selectedCount = this._selected.size;
    const totalCount = units.length;
    const indeterminate = selectedCount > 0 && selectedCount < totalCount;
    this.shadowRoot?.querySelectorAll('input[data-act="select_all"]').forEach((el) => {
      el.indeterminate = indeterminate;
      el.checked = totalCount > 0 && selectedCount === totalCount;
    });
  }

  _kpi(units) {
    const list = Array.isArray(units) ? units : this._units();
    const running = list.filter((unit) => unit.is_on).length;
    const faults = list.filter(
      (unit) => unit.has_fault || asciiFaultActive(unit.ascii_fault)
    ).length;
    const hydro = list.filter((unit) => unit.is_hydro).length;
    return { running, faults, hydro, total: list.length };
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
          <button class="ghost" data-act="close_drawer">关闭</button>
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
    const conn = root.getElementById("conn-details");
    const hex = root.getElementById("hex-details");
    const catalog = root.querySelector(".catalog");
    if (search && root.activeElement === search && !this._skipSearchCapture) {
      this._faultQuery = search.value;
    }
    this._skipSearchCapture = false;
    if (mapCode) {
      this._mapCodeDraft = mapCode.value;
    }
    if (mapLabel) {
      this._mapLabelDraft = mapLabel.value;
    }
    if (mapAll && this._mappingDraftDirty) {
      this._mappingDraft = mapAll.value;
    }
    if (catalog) {
      this._catalogScrollTop = catalog.scrollTop;
    }
    if (conn) {
      this._connOpen = conn.open;
    }
    if (hex) {
      this._hexOpen = hex.open;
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
      act: active.dataset?.act || "",
      scope: active.dataset?.scope || "",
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
    } else if (state.key && state.tag === "INPUT") {
      active = root.querySelector(`input.unit-select[data-key="${CSS.escape(state.key)}"]`);
    } else if (state.out && state.in) {
      active = root.querySelector(
        `${state.tag === "SELECT" ? "select" : "button"}[data-out="${CSS.escape(state.out)}"][data-in="${CSS.escape(state.in)}"]`
      );
    } else if (state.act) {
      const scope = state.scope
        ? `[data-scope="${CSS.escape(state.scope)}"]`
        : "";
      active = root.querySelector(`[data-act="${CSS.escape(state.act)}"]${scope}`);
    }
    if (!active) {
      return;
    }
    active.focus();
    if (state.start != null && typeof active.setSelectionRange === "function") {
      active.setSelectionRange(state.start, state.end ?? state.start);
    }
  }

  _styles() {
    return `
      :host {
        --zh-bg: var(--primary-background-color, #f3f5f8);
        --zh-card: var(--card-background-color, #ffffff);
        --zh-soft: var(--secondary-background-color, #eef2f6);
        --zh-text: var(--primary-text-color, #1c2833);
        --zh-muted: var(--secondary-text-color, #5d6d7e);
        --zh-line: var(--divider-color, rgba(28, 40, 51, 0.10));
        --zh-primary: var(--primary-color, #039be5);
        --zh-error: var(--error-color, #db4437);
        --zh-ok: #2f9e44;
        --zh-heat: #e67700;
        --zh-cool: #1c7ed6;
        --zh-dry: #0c8599;
        --zh-fan: #0b7285;
        --zh-radius: 14px;
        --zh-radius-sm: 8px;
        --zh-shadow: 0 1px 2px rgba(15, 23, 42, 0.05), 0 10px 28px rgba(15, 23, 42, 0.04);
        display: block;
        min-height: 100%;
        max-width: 100%;
        box-sizing: border-box;
        background: var(--zh-bg);
        color: var(--zh-text);
        font-family: var(--paper-font-body1_-_font-family, "Segoe UI", "PingFang SC", sans-serif);
        color-scheme: light dark;
      }
      @media (prefers-color-scheme: dark) {
        :host {
          --zh-bg: var(--primary-background-color, #111418);
          --zh-card: var(--card-background-color, #1c2128);
          --zh-soft: var(--secondary-background-color, #262c34);
          --zh-text: var(--primary-text-color, #e8edf2);
          --zh-muted: var(--secondary-text-color, #9aa7b5);
          --zh-line: var(--divider-color, rgba(232, 237, 242, 0.12));
          --zh-shadow: 0 1px 2px rgba(0, 0, 0, 0.28), 0 12px 28px rgba(0, 0, 0, 0.22);
        }
      }
      * { box-sizing: border-box; }
      .wrap { padding: 12px 16px 16px; max-width: 100%; }
      .header {
        display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: flex-start;
        justify-content: space-between; margin-bottom: 10px;
      }
      h1 { font-size: 22px; margin: 0 0 6px; font-weight: 680; letter-spacing: 0.01em; }
      .status-pill {
        display: inline-flex; align-items: center; gap: 8px;
        padding: 4px 10px; border-radius: 999px;
        background: var(--zh-soft); color: var(--zh-muted); font-size: 13px;
        border: 1px solid var(--zh-line);
      }
      .kpi {
        display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px;
      }
      .kpi span {
        display: inline-flex; align-items: center; gap: 6px;
        padding: 4px 10px; border-radius: 999px; font-size: 12px;
        background: var(--zh-card); border: 1px solid var(--zh-line);
        color: var(--zh-muted); font-variant-numeric: tabular-nums;
      }
      .kpi strong { color: var(--zh-text); font-weight: 700; }
      .dot { width: 8px; height: 8px; border-radius: 50%; background: #9aa5b1; flex: 0 0 auto; }
      .dot.on { background: var(--zh-ok); }
      .dot.off { background: var(--zh-error); }
      .toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
      .cluster {
        display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
        padding: 6px; border-radius: 12px; background: var(--zh-card);
        border: 1px solid var(--zh-line);
      }
      .cluster.diag { background: transparent; }
      button, .btn {
        border: 1px solid var(--zh-line);
        background: var(--zh-card);
        color: var(--zh-text);
        border-radius: var(--zh-radius-sm);
        padding: 8px 12px; cursor: pointer; font-size: 13px;
        transition: background 150ms ease, border-color 150ms ease, color 150ms ease, box-shadow 150ms ease;
      }
      button:hover { border-color: color-mix(in srgb, var(--zh-primary) 35%, var(--zh-line)); }
      button:disabled { opacity: 0.55; cursor: default; }
      button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible {
        outline: 2px solid var(--zh-primary); outline-offset: 2px;
      }
      .soft {
        background: color-mix(in srgb, var(--zh-primary) 10%, var(--zh-card));
        border-color: color-mix(in srgb, var(--zh-primary) 22%, var(--zh-line));
        color: var(--zh-text);
      }
      .soft-warn {
        background: color-mix(in srgb, var(--zh-heat) 12%, var(--zh-card));
        border-color: color-mix(in srgb, var(--zh-heat) 28%, var(--zh-line));
      }
      .ghost {
        background: transparent; color: var(--zh-muted); border-color: transparent;
      }
      .ghost:hover { background: var(--zh-soft); color: var(--zh-text); }
      .grid {
        display: grid;
        grid-template-columns: minmax(0, 1.7fr) minmax(0, 0.9fr);
        gap: 16px;
        align-items: start;
      }
      .grid > * { min-width: 0; }
      .side { min-width: 0; display: flex; flex-direction: column; gap: 16px; }
      .card {
        background: var(--zh-card);
        border-radius: var(--zh-radius);
        box-shadow: var(--zh-shadow);
        border: 1px solid var(--zh-line);
        padding: 14px;
        min-width: 0;
        overflow: hidden;
      }
      .card-head {
        display: flex; justify-content: space-between; align-items: center;
        gap: 10px; margin-bottom: 12px;
      }
      .card h2 { margin: 0; font-size: 16px; font-weight: 680; }
      .table-wrap { overflow-x: auto; max-width: 100%; -webkit-overflow-scrolling: touch; }
      table { width: 100%; border-collapse: collapse; font-size: 13px; }
      th, td {
        padding: 10px 8px;
        border-bottom: 1px solid var(--zh-line);
        text-align: left;
        vertical-align: middle;
      }
      tbody tr { height: 52px; transition: background 150ms ease; }
      input[type="checkbox"] { accent-color: var(--zh-primary); width: 16px; height: 16px; }
      tbody tr:hover { background: color-mix(in srgb, var(--zh-primary) 6%, transparent); }
      tbody tr.running { background: color-mix(in srgb, var(--zh-primary) 4%, transparent); }
      tbody tr.fault-row { background: color-mix(in srgb, var(--zh-error) 8%, transparent); }
      th { color: var(--zh-muted); font-weight: 650; white-space: nowrap; font-size: 12px; }
      .col-check { width: 40px; padding: 0; }
      .check-hit {
        display: inline-flex; align-items: center; justify-content: center;
        width: 40px; height: 40px; cursor: pointer;
      }
      .mobile-select-all {
        display: none; align-items: center; gap: 4px;
        min-height: 40px; margin: 0 0 8px; color: var(--zh-muted); font-size: 13px;
      }
      .col-room { min-width: 120px; }
      .col-status, .col-temps, .col-fan, .col-fault, .col-ops { white-space: nowrap; }
      .room-name { display: block; font-weight: 700; }
      button.room-name {
        display: block; width: 100%; max-width: 100%;
        margin: 0; padding: 0; border: 0; border-radius: 0;
        background: transparent; color: inherit; font: inherit; font-weight: 700;
        text-align: left; min-height: 0; line-height: 1.3;
        overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        cursor: pointer;
      }
      button.room-name:hover {
        color: var(--zh-primary); text-decoration: underline; border-color: transparent;
      }
      .room-meta {
        display: block; margin-top: 2px; font-size: 12px; color: var(--zh-muted);
        font-variant-numeric: tabular-nums;
      }
      .badge {
        display: inline-block; margin-top: 4px; padding: 1px 8px; border-radius: 999px;
        background: color-mix(in srgb, var(--zh-heat) 14%, var(--zh-card));
        color: var(--zh-heat); font-size: 12px; font-weight: 650;
      }
      .status-pill-row, .fault-pill, .power-btn {
        display: inline-flex; align-items: center; gap: 6px;
        border-radius: 999px; font-size: 12px; font-weight: 650;
      }
      .status-pill-row { padding: 4px 10px; background: var(--zh-soft); color: var(--zh-muted); }
      .status-pill-row.cool { background: color-mix(in srgb, var(--zh-cool) 14%, var(--zh-card)); color: var(--zh-cool); }
      .status-pill-row.heat { background: color-mix(in srgb, var(--zh-heat) 14%, var(--zh-card)); color: var(--zh-heat); }
      .status-pill-row.dry { background: color-mix(in srgb, var(--zh-dry) 14%, var(--zh-card)); color: var(--zh-dry); }
      .status-pill-row.fan, .status-pill-row.auto, .status-pill-row.on {
        background: color-mix(in srgb, var(--zh-fan) 14%, var(--zh-card)); color: var(--zh-fan);
      }
      .temps { font-variant-numeric: tabular-nums; line-height: 1.25; }
      .temps .target { display: block; font-weight: 750; font-size: 14px; }
      .temps .room { display: block; color: var(--zh-muted); font-size: 12px; }
      .fault-pill {
        border: 0; cursor: pointer; padding: 4px 10px; min-height: 28px;
      }
      .fault-pill.ok {
        background: color-mix(in srgb, var(--zh-ok) 14%, var(--zh-card));
        color: var(--zh-ok);
      }
      .fault-pill.unknown { background: var(--zh-soft); color: var(--zh-muted); }
      .fault-pill.bad {
        background: color-mix(in srgb, var(--zh-error) 16%, var(--zh-card));
        color: var(--zh-error); font-weight: 750;
      }
      .ops-row { display: inline-flex; align-items: center; gap: 8px; }
      .power-btn {
        min-height: 36px; min-width: 68px; justify-content: center;
        padding: 0 14px; border-radius: 999px;
      }
      .power-btn.off {
        background: var(--zh-soft); color: var(--zh-text);
        border-color: color-mix(in srgb, var(--zh-text) 16%, var(--zh-line));
      }
      .power-btn.on {
        background: color-mix(in srgb, var(--zh-primary) 16%, var(--zh-card));
        color: var(--zh-primary);
        border-color: color-mix(in srgb, var(--zh-primary) 30%, var(--zh-line));
      }
      .batch-bar {
        display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
        margin: 0 0 12px; padding: 8px 10px; border-radius: 10px;
        background: color-mix(in srgb, var(--zh-primary) 8%, var(--zh-card));
        border: 1px solid color-mix(in srgb, var(--zh-primary) 18%, var(--zh-line));
      }
      .batch-bar .count { font-weight: 700; font-variant-numeric: tabular-nums; margin-right: 4px; }
      .ok { color: var(--zh-ok); }
      .bad { color: var(--zh-error); font-weight: 650; }
      .muted { color: var(--zh-muted); }
      .search-wrap { position: relative; }
      .search-wrap input { padding-right: 36px; }
      .search-clear {
        position: absolute; right: 6px; top: 50%; transform: translateY(-50%);
        width: 28px; height: 28px; padding: 0; border: 0; background: transparent;
        color: var(--zh-muted); border-radius: 999px;
      }
      .timeline { display: flex; flex-direction: column; gap: 8px; max-height: 112px; overflow: auto; }
      .event { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; gap: 8px; align-items: start; }
      .event > div { min-width: 0; overflow-wrap: anywhere; }
      .tag {
        font-size: 12px; padding: 2px 8px; border-radius: 999px;
        background: var(--zh-soft); white-space: nowrap;
      }
      .hex {
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        background: var(--zh-soft); border-radius: 8px; padding: 10px; line-height: 1.8;
        word-break: break-all; overflow-x: auto; max-width: 100%;
        font-variant-numeric: tabular-nums;
      }
      .hex-byte { padding: 1px 3px; border-radius: 4px; }
      .hex-byte.fault { background: color-mix(in srgb, var(--zh-error) 18%, var(--zh-card)); color: var(--zh-error); font-weight: 700; }
      .map-row { display: flex; gap: 8px; align-items: center; margin-top: 10px; }
      .map-row input[type="text"] { min-width: 0; flex: 1 1 auto; width: auto; }
      .map-row #map-code { flex: 0 0 90px; max-width: 90px; }
      .map-row button { white-space: nowrap; flex: 0 0 auto; }
      input[type="text"], textarea, select {
        width: 100%;
        border: 1px solid var(--zh-line);
        background: var(--zh-card);
        color: var(--zh-text);
        border-radius: var(--zh-radius-sm); padding: 8px 10px;
      }
      select.type-select {
        width: auto; min-width: 88px; max-width: 118px;
        padding: 6px 8px; font-size: 12px; flex: 0 0 auto;
      }
      textarea { min-height: 72px; resize: vertical; }
      .banner {
        display: flex; align-items: flex-start; gap: 10px;
        margin-bottom: 10px; padding: 8px 12px; border-radius: 10px;
        border: 1px solid var(--zh-line); background: var(--zh-card);
      }
      .banner.info {
        background: color-mix(in srgb, var(--zh-primary) 8%, var(--zh-card));
        border-color: color-mix(in srgb, var(--zh-primary) 20%, var(--zh-line));
      }
      .banner.error {
        background: color-mix(in srgb, var(--zh-error) 8%, var(--zh-card));
        border-color: color-mix(in srgb, var(--zh-error) 22%, var(--zh-line));
        color: var(--zh-error);
      }
      .banner .icon {
        width: 18px; height: 18px; border-radius: 999px; flex: 0 0 auto;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 12px; font-weight: 800; margin-top: 1px;
        background: color-mix(in srgb, var(--zh-primary) 16%, var(--zh-card));
        color: var(--zh-primary);
      }
      .banner.error .icon {
        background: color-mix(in srgb, var(--zh-error) 16%, var(--zh-card));
        color: var(--zh-error);
      }
      .banner .text { flex: 1 1 auto; min-width: 0; font-size: 13px; line-height: 1.45; }
      .banner button { white-space: nowrap; flex: 0 0 auto; }
      .hint { margin-top: 10px; font-size: 12px; color: var(--zh-muted); overflow-wrap: anywhere; }
      .filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
      .chip { border-radius: 999px; padding: 4px 10px; font-size: 12px; }
      .chip.active {
        background: color-mix(in srgb, var(--zh-primary) 16%, var(--zh-card));
        color: var(--zh-primary);
        border-color: color-mix(in srgb, var(--zh-primary) 28%, var(--zh-line));
      }
      .catalog {
        max-height: 168px; overflow: auto; display: flex; flex-direction: column;
        border-top: 1px solid var(--zh-line);
        scrollbar-width: thin;
      }
      .catalog-item { border-bottom: 1px solid var(--zh-line); }
      .catalog-item.highlight {
        background: color-mix(in srgb, var(--zh-primary) 10%, transparent);
      }
      .catalog-item > button {
        width: 100%; text-align: left; border: 0; background: transparent;
        border-radius: 0; padding: 10px 4px;
      }
      .catalog-detail {
        padding: 0 4px 10px; color: var(--zh-muted); font-size: 12px; line-height: 1.5;
      }
      .catalog-detail strong { color: var(--zh-text); }
      details.fold {
        border: 1px solid var(--zh-line); border-radius: var(--zh-radius);
        background: var(--zh-card); box-shadow: var(--zh-shadow); overflow: hidden;
      }
      details.fold > summary {
        list-style: none; cursor: pointer; padding: 12px 14px;
        font-weight: 680; display: flex; justify-content: space-between; gap: 8px;
      }
      details.fold > summary::-webkit-details-marker { display: none; }
      details.fold > summary::after { content: "展开"; color: var(--zh-muted); font-weight: 500; font-size: 12px; }
      details.fold[open] > summary::after { content: "收起"; }
      details.fold .fold-body { padding: 0 16px 16px; }
      .drawer {
        border: 1px solid var(--zh-line); border-radius: var(--zh-radius); padding: 14px;
        background: var(--zh-card); min-width: 0; overflow: hidden;
      }
      .drawer-head { display: flex; justify-content: space-between; gap: 8px; align-items: start; }
      .drawer-block { margin-top: 10px; }
      .drawer-note {
        margin-top: 12px; padding: 10px; border-radius: 8px;
        background: color-mix(in srgb, var(--zh-heat) 12%, var(--zh-card));
        color: var(--zh-heat); font-size: 13px;
      }
      .num { font-variant-numeric: tabular-nums; }
      @media (max-width: 1100px) {
        .grid { grid-template-columns: minmax(0, 1fr); }
      }
      @media (max-width: 720px) {
        .wrap { padding: 12px 12px 20px; }
        .card, details.fold > summary, details.fold .fold-body { padding-left: 12px; padding-right: 12px; }
        .card { padding: 12px; }
        h1 { font-size: 18px; }
        .table-wrap { overflow: visible; }
        table, thead, tbody, tr, th, td { display: block; width: 100%; }
        thead { display: none; }
        tbody { display: flex; flex-direction: column; gap: 10px; }
        tbody tr {
          height: auto; border: 1px solid var(--zh-line); border-radius: 12px;
          padding: 10px; 
        }
        td {
          display: flex; justify-content: space-between; align-items: center;
          gap: 10px; padding: 8px 0; border-bottom: 0; white-space: normal;
        }
        td.col-check { width: auto; padding: 0 0 4px; justify-content: flex-start; }
        .mobile-select-all { display: inline-flex; }
        .check-hit { width: 40px; height: 40px; }
        td[data-label]::before {
          content: attr(data-label); color: var(--zh-muted); font-weight: 650; flex: 0 0 auto;
        }
        td.col-room { display: block; }
        td.col-ops { justify-content: flex-end; }
        .ops-row { width: 100%; justify-content: flex-end; }
        .power-btn { min-height: 40px; min-width: 76px; }
        .map-row { flex-wrap: wrap; }
        .map-row #map-label { flex: 1 1 140px; }
        button, .chip { min-height: 40px; }
        button.room-name { min-height: 0; white-space: normal; }
      }
    `;
  }

  _render() {
    const uiState = this._captureUiState();
    this._pruneSelection();
    const snap = this._snapshot;
    const connected = snap?.gateway?.connected;
    const units = this._units();
    const events = [...(snap?.events || [])].reverse().slice(0, 20);
    const frames = [...(snap?.frames || [])].reverse();
    const latestRx = frames.find((item) => item.direction === "rx") || frames[0];
    const allSelected = units.length > 0 && this._selected.size === units.length;
    const catalog = this._filteredCatalog();
    const hydroCount = units.filter((unit) => unit.is_hydro).length;
    const kpi = this._kpi(units);
    const selectedCount = this._selected.size;

    this.shadowRoot.innerHTML = `
      <style>${this._styles()}</style>
      <div class="wrap">
        <div class="header">
          <div>
            <h1>东芝 VRF 中央空调管理面板</h1>
            <div class="status-pill">
              <span class="dot ${connected ? "on" : "off"}"></span>
              B17 网关${connected ? "在线" : "离线"} · ${snap ? `${escapeHtml(snap.host)}:${escapeHtml(snap.port)}` : "加载中"}
            </div>
            <div class="kpi">
              <span>运行中 <strong>${kpi.running}</strong> / ${kpi.total} 台</span>
              <span>故障 <strong>${kpi.faults}</strong> 台</span>
              <span>地暖水模块 <strong>${kpi.hydro}</strong> 台</span>
            </div>
          </div>
          <div class="toolbar">
            <div class="cluster daily">
              <button data-act="all_off" ${this._busy ? "disabled" : ""}>一键全关</button>
              <button class="soft" data-act="batch_cool_all" data-scope="toolbar" ${this._busy ? "disabled" : ""}>批量制冷 25°C</button>
              <button class="soft-warn" data-act="all_on" ${this._busy ? "disabled" : ""}>一键全开</button>
            </div>
            <div class="cluster diag">
              <button class="ghost" data-act="query_ascii" ${this._busy ? "disabled" : ""}>查故障码</button>
              <button class="ghost" data-act="rescan" ${this._busy ? "disabled" : ""}>重新扫描</button>
              <button class="ghost" data-act="refresh" ${this._busy ? "disabled" : ""}>刷新</button>
            </div>
          </div>
        </div>
        ${
          this._error
            ? `<div class="banner error"><span class="icon">!</span><div class="text">${escapeHtml(this._error)}</div></div>`
            : ""
        }
        ${
          this._notice
            ? `<div class="banner info"><span class="icon">i</span><div class="text">${escapeHtml(this._notice)}</div><button class="ghost" data-act="dismiss_notice" aria-label="关闭提示">关闭</button></div>`
            : ""
        }
        <div class="grid">
          <section class="card matrix-card">
            <div class="card-head">
              <h2>室内机与水模块状态</h2>
              <button class="ghost" data-act="toggle_type_config">${this._typeConfigMode ? "完成配置" : "配置设备类型"}</button>
            </div>
            ${
              selectedCount
                ? `<div class="batch-bar">
                    <span class="count">已选 ${selectedCount} 台</span>
                    <button data-act="selected_on" ${this._busy ? "disabled" : ""}>批量开启</button>
                    <button data-act="selected_off" ${this._busy ? "disabled" : ""}>批量关闭</button>
                    <button class="soft" data-act="batch_cool_selected" data-scope="batch" ${this._busy ? "disabled" : ""}>批量制冷 25°C</button>
                    <button class="ghost" data-act="clear_selection">取消选择</button>
                  </div>`
                : ""
            }
            <label class="mobile-select-all">
              <span class="check-hit"><input type="checkbox" data-act="select_all" data-scope="mobile" ${allSelected ? "checked" : ""}></span>
              全选
            </label>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th class="col-check"><label class="check-hit"><input type="checkbox" data-act="select_all" data-scope="header" ${allSelected ? "checked" : ""}></label></th>
                    <th class="col-room">房间</th>
                    <th class="col-status">运行状态</th>
                    <th class="col-temps">设定/室温</th>
                    <th class="col-fan">风速</th>
                    <th class="col-fault">故障状态</th>
                    <th class="col-ops">${this._typeConfigMode ? "类型 / 电源" : "操作"}</th>
                  </tr>
                </thead>
                <tbody>
                  ${units.map((unit) => this._unitRow(unit)).join("") || `<tr><td colspan="7" class="muted">尚未发现室内机</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="hint">勾选后可用批量栏控制所选设备。未勾选时，批量制冷会跳过水模块${hydroCount ? `（当前 ${hydroCount} 台）` : ""}。</div>
          </section>
          <div class="side">
            ${this._renderDrawer()}
            <section class="card catalog-card">
              <div class="card-head"><h2>东芝故障码速查</h2></div>
              <div class="search-wrap">
                <input type="text" id="fault-search" placeholder="输入故障码，如 A01 / P10" value="${escapeHtml(this._faultQuery)}">
                ${this._faultQuery ? `<button class="search-clear" data-act="clear_fault_search" aria-label="清除搜索">×</button>` : ""}
              </div>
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
                    .map((item) => {
                      const key = `${item.family}:${item.code}`;
                      const expanded = this._expandedFault === key;
                      const highlight = this._isHighlightMatch(item);
                      return `
                        <div class="catalog-item ${highlight ? "highlight" : ""}" data-fault-key="${escapeHtml(key)}">
                          <button data-act="pick_fault" data-code="${escapeHtml(item.code)}" data-family="${escapeHtml(item.family)}">
                            <strong class="num">${escapeHtml(item.code)}</strong> · ${escapeHtml(item.family_label)} · ${escapeHtml(item.name)}
                          </button>
                          ${
                            expanded
                              ? `<div class="catalog-detail">
                                  <div><strong>可能原因</strong> ${escapeHtml(item.cause)}</div>
                                  <div><strong>排查建议</strong> ${escapeHtml(item.fix)}</div>
                                </div>`
                              : ""
                          }
                        </div>`;
                    })
                    .join("") || `<div class="muted" style="padding:10px 4px;">没有匹配的故障码</div>`
                }
              </div>
              <div class="hint">同一代码在水模块与 VRF 上含义可能不同，请按设备类型查看。</div>
            </section>
            <details class="fold" id="conn-details" ${this._connOpen ? "open" : ""}>
              <summary>连接状态与记录</summary>
              <div class="fold-body">
                <div class="timeline">
                  ${events
                    .map(
                      (event) => `
                    <div class="event">
                      <span class="dot ${event.kind === "fault" ? "off" : event.kind === "recover" || event.kind === "connected" || event.kind === "reconnected" ? "on" : ""}"></span>
                      <div>
                        <div class="muted num">${this._formatTime(event.ts)}</div>
                        <div>${escapeHtml(event.message)}</div>
                      </div>
                      <span class="tag">${escapeHtml(EVENT_LABELS[event.kind] || event.kind)}</span>
                    </div>`
                    )
                    .join("") || `<div class="muted">暂无记录</div>`}
                </div>
                <div class="hint">最近 ${events.length} 条记录</div>
              </div>
            </details>
            <details class="fold" id="hex-details" ${this._hexOpen ? "open" : ""}>
              <summary>原始协议报文与故障码映射</summary>
              <div class="fold-body">
                <div class="muted">报文帧 (HEX)</div>
                <div class="hex">${latestRx ? this._hexBytes(latestRx) : "暂无报文"}</div>
                <div class="map-row"><div>故障码映射 (Byte.11)</div></div>
                <div class="map-row">
                  <input type="text" id="map-code" placeholder="0x1A" value="${escapeHtml(this._mapCodeDraft)}">
                  <span>→</span>
                  <input type="text" id="map-label" placeholder="东芝实机故障说明" value="${escapeHtml(this._mapLabelDraft)}">
                  <button data-act="add_map" ${this._busy ? "disabled" : ""}>保存</button>
                </div>
                <textarea id="map-all" placeholder="0x1A=排水泵异常">${escapeHtml(this._mappingDraft)}</textarea>
                <div class="hint">说明：Byte.11 为故障码字段，高亮显示当前故障码。请以东芝室内机/室外机显示为准后写入映射。映射说明中若含 A01 这类字母码，会自动补全知识库。</div>
              </div>
            </details>
          </div>
        </div>
      </div>
    `;

    this.shadowRoot.querySelectorAll("button[data-act], input[data-act]").forEach((el) => {
      el.addEventListener("click", (ev) => this._onAction(ev));
    });
    this.shadowRoot.querySelectorAll("td.col-room").forEach((el) => {
      el.addEventListener("click", (ev) => this._onRoomCellClick(ev));
    });
    this.shadowRoot.querySelectorAll("input.unit-select").forEach((el) => {
      el.addEventListener("change", (ev) => {
        const key = ev.target.dataset.key;
        if (ev.target.checked) {
          this._selected.add(key);
        } else {
          this._selected.delete(key);
        }
        this._render();
      });
    });
    this.shadowRoot.querySelectorAll("select.unit-type").forEach((el) => {
      el.addEventListener("change", (ev) => this._onUnitTypeChange(ev));
    });
    const search = this.shadowRoot.getElementById("fault-search");
    if (search) {
      search.addEventListener("input", () => {
        this._faultQuery = search.value;
        this._highlightFault = "";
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
    this._syncSelectAllState();
    const catalogEl = this.shadowRoot.querySelector(".catalog");
    if (this._scrollCatalogOnNextRender) {
      this._scrollHighlightIntoView();
      this._scrollCatalogOnNextRender = false;
    } else if (catalogEl) {
      catalogEl.scrollTop = this._catalogScrollTop;
    }
  }

  _unitRow(unit) {
    const key = `${unit.addr_out}-${unit.addr_in}`;
    const fault = unit.has_fault || asciiFaultActive(unit.ascii_fault);
    const status = this._statusMeta(unit);
    const fan = FAN_LABELS[unit.fan_mode] || unit.fan_mode || "--";
    const fanText = unit.is_hydro || !unit.is_on ? "--" : fan;
    const pill = this._faultPill(unit);
    const target =
      unit.target_temperature == null ? "--" : `${unit.target_temperature}°C`;
    const roomTemp =
      unit.current_temperature == null ? "室温 --" : `室温 ${unit.current_temperature}°C`;
    const meta = [unit.area_name, unit.address].filter(Boolean).join(" · ");
    const entityId = String(unit.entity_id || "").trim();
    const displayName = this._displayName(unit);
    const roomName = escapeHtml(displayName);
    const roomNameHtml = entityId
      ? `<button type="button" class="room-name" data-act="more_info" data-entity-id="${escapeHtml(entityId)}" title="点击打开设备控制页" aria-label="打开 ${roomName} 控制页">${roomName}</button>`
      : `<span class="room-name">${roomName}</span>`;
    return `
      <tr class="${fault ? "fault-row" : unit.is_on ? "running" : ""}">
        <td class="col-check"><label class="check-hit"><input class="unit-select" type="checkbox" data-key="${escapeHtml(key)}" ${this._selected.has(key) ? "checked" : ""}></label></td>
        <td class="col-room">
          ${roomNameHtml}
          <span class="room-meta">${escapeHtml(meta)}</span>
          ${unit.is_hydro ? `<span class="badge">水模块/地暖</span>` : ""}
        </td>
        <td class="col-status" data-label="运行状态">
          <span class="status-pill-row ${status.cls}"><span class="dot ${unit.is_on ? "on" : ""}"></span>${escapeHtml(status.label)}</span>
        </td>
        <td class="col-temps" data-label="设定/室温">
          <div class="temps"><span class="target">${escapeHtml(target)}</span><span class="room">${escapeHtml(roomTemp)}</span></div>
        </td>
        <td class="col-fan num" data-label="风速">${escapeHtml(fanText)}</td>
        <td class="col-fault" data-label="故障状态">
          <button class="fault-pill ${pill.cls}" data-act="open_fault" data-key="${escapeHtml(key)}" title="${escapeHtml(pill.title)}">${escapeHtml(pill.label)}</button>
        </td>
        <td class="col-ops" data-label="操作">
          <div class="ops-row">
            ${
              this._typeConfigMode
                ? `<select class="type-select unit-type" data-out="${escapeHtml(unit.addr_out)}" data-in="${escapeHtml(unit.addr_in)}" ${this._busy ? "disabled" : ""}>
                    ${["auto", "indoor", "hydro"]
                      .map(
                        (value) =>
                          `<option value="${value}" ${unit.unit_type === value ? "selected" : ""}>${TYPE_LABELS[value]}</option>`
                      )
                      .join("")}
                  </select>`
                : ""
            }
            <button class="power-btn ${unit.is_on ? "on" : "off"}" data-act="toggle" data-out="${escapeHtml(unit.addr_out)}" data-in="${escapeHtml(unit.addr_in)}" data-on="${unit.is_on ? "1" : "0"}" ${this._busy ? "disabled" : ""}>${unit.is_on ? "关闭" : "开启"}</button>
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

  async _batchSelected(turnOn) {
    const units = this._selectedUnits();
    if (!units.length) {
      return;
    }
    await this._run(() =>
      this._call("zhonghong_b17_lan/batch_control", {
        action: "set_selected",
        units,
        turn_on: turnOn,
        skip_hydro: false,
      })
    );
  }

  _openMoreInfo(entityId) {
    const id = String(entityId || "").trim();
    if (!id) {
      return;
    }
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        bubbles: true,
        composed: true,
        detail: { entityId: id },
      })
    );
  }

  _onRoomCellClick(ev) {
    if (ev.target.closest("button, input, select, a, label")) {
      return;
    }
    const button = ev.currentTarget.querySelector("button[data-act='more_info']");
    this._openMoreInfo(button?.dataset?.entityId);
  }

  async _onAction(ev) {
    const act = ev.currentTarget.dataset.act;
    if (act === "more_info") {
      ev.stopPropagation();
      this._openMoreInfo(ev.currentTarget.dataset.entityId);
      return;
    }
    if (act === "select_all") {
      this._toggleAll(ev.currentTarget.checked);
      return;
    }
    if (act === "clear_selection") {
      this._selected.clear();
      this._render();
      return;
    }
    if (act === "toggle_type_config") {
      this._typeConfigMode = !this._typeConfigMode;
      this._render();
      return;
    }
    if (act === "dismiss_notice") {
      this._notice = "";
      this._render();
      return;
    }
    if (act === "clear_fault_search") {
      this._faultQuery = "";
      this._highlightFault = "";
      this._expandedFault = "";
      this._prepareProgrammaticFaultSearch();
      this._render();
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
    if (act === "selected_on") {
      await this._batchSelected(true);
      return;
    }
    if (act === "selected_off") {
      await this._batchSelected(false);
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
    if (act === "batch_cool_all" || act === "batch_cool_selected") {
      const selectedOnly = act === "batch_cool_selected";
      const units = selectedOnly ? this._selectedUnits() : [];
      if (selectedOnly && !units.length) {
        return;
      }
      const selectedHydro = selectedOnly
        ? this._units().filter((unit) => {
            const key = `${unit.addr_out}-${unit.addr_in}`;
            return unit.is_hydro && this._selected.has(key);
          })
        : [];
      if (selectedHydro.length) {
        const names = selectedHydro.map((unit) => this._displayName(unit)).join("、");
        const confirmed = window.confirm(
          `已选中水模块 ${names}。批量制冷会向这些水模块下发 25°C 制冷，确认继续？`
        );
        if (!confirmed) {
          return;
        }
      } else if (!selectedOnly) {
        this._notice = "批量制冷 25°C 已默认跳过水模块。若要包含水模块，请先勾选对应行。";
      }
      await this._run(async () => {
        const result = await this._call("zhonghong_b17_lan/batch_control", {
          action: selectedOnly ? "set_selected" : "all_on",
          units,
          hvac_mode: "cool",
          temperature: 25,
          turn_on: true,
          skip_hydro: !selectedOnly,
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
      const key = ev.currentTarget.dataset.key;
      const unit = this._unitByKey(key);
      this._drawerKey = key;
      const code = unit ? extractLetterCode(unit) : "";
      if (code) {
        this._faultFamily = "all";
        this._faultQuery = code;
        const family = unit?.fault_family || (unit?.is_hydro ? "hydro" : "vrf");
        this._highlightFault = this._faultHighlightKey(family, code);
        this._expandedFault = `${family}:${code}`;
        this._scrollCatalogOnNextRender = true;
      }
      this._prepareProgrammaticFaultSearch();
      this._render();
      this._scrollDrawerIntoView();
      this._scrollHighlightIntoView();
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
      const code = ev.currentTarget.dataset.code || "";
      const family = ev.currentTarget.dataset.family || "";
      const key = `${family}:${code}`;
      this._faultFamily = "all";
      this._faultQuery = code;
      this._highlightFault = this._faultHighlightKey(family, code);
      this._expandedFault = key;
      this._scrollCatalogOnNextRender = true;
      this._prepareProgrammaticFaultSearch();
      const match = this._units().find((unit) => {
        const unitCode = extractLetterCode(unit);
        const unitFamily = unit?.fault_family || (unit?.is_hydro ? "hydro" : "vrf");
        if (unitCode !== String(code).toUpperCase()) {
          return false;
        }
        if (family === "central") {
          return unit?.fault_family === "central";
        }
        return unitFamily === family;
      });
      if (match) {
        this._drawerKey = `${match.addr_out}-${match.addr_in}`;
      } else {
        this._drawerKey = "";
      }
      this._render();
      this._scrollDrawerIntoView();
      this._scrollHighlightIntoView();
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
