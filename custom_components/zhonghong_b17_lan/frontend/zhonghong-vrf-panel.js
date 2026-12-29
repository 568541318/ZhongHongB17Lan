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
    this._mappingDraft = "";
    this._timer = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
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
  }

  async _call(type, extra = {}) {
    if (!this._hass) {
      return null;
    }
    return this._hass.connection.sendMessagePromise({ type, ...extra });
  }

  async _refresh(silent = false) {
    if (!this._hass || this._busy) {
      return;
    }
    try {
      const snapshot = await this._call("zhonghong_b17_lan/snapshot");
      this._snapshot = snapshot;
      if (!this._mappingDraft) {
        this._mappingDraft = this._mappingText(snapshot.fault_mapping || {});
      }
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

  _render() {
    const snap = this._snapshot;
    const connected = snap?.gateway?.connected;
    const units = snap?.units || [];
    const events = [...(snap?.events || [])].reverse().slice(0, 20);
    const frames = [...(snap?.frames || [])].reverse();
    const latestRx = frames.find((item) => item.direction === "rx") || frames[0];
    const allSelected = units.length > 0 && this._selected.size === units.length;

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          min-height: 100%;
          background: var(--primary-background-color, #f4f6f8);
          color: var(--primary-text-color, #1f2933);
          font-family: var(--paper-font-body1_-_font-family, "Segoe UI", sans-serif);
        }
        .wrap { padding: 16px 20px 28px; }
        .header {
          display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
          justify-content: space-between; margin-bottom: 16px;
        }
        h1 { font-size: 22px; margin: 0; font-weight: 650; }
        .status-pill {
          display: inline-flex; align-items: center; gap: 8px;
          color: var(--secondary-text-color, #52606d); font-size: 13px;
        }
        .dot { width: 8px; height: 8px; border-radius: 50%; background: #9aa5b1; }
        .dot.on { background: #2f9e44; }
        .dot.off { background: #e03131; }
        .toolbar { display: flex; flex-wrap: wrap; gap: 8px; }
        button, .btn {
          border: 1px solid var(--divider-color, #d9e2ec);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #1f2933);
          border-radius: 8px; padding: 8px 12px; cursor: pointer; font-size: 13px;
        }
        button.primary { background: var(--primary-color, #03a9f4); color: #fff; border-color: transparent; }
        button:disabled { opacity: 0.55; cursor: default; }
        .grid {
          display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(280px, 0.9fr);
          gap: 16px;
        }
        .card {
          background: var(--card-background-color, #fff);
          border-radius: 12px;
          box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(15, 23, 42, 0.08));
          padding: 16px;
        }
        .card h2 { margin: 0 0 12px; font-size: 16px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { padding: 10px 8px; border-bottom: 1px solid var(--divider-color, #e4e7eb); text-align: left; }
        th { color: var(--secondary-text-color, #52606d); font-weight: 600; }
        tr.fault-row { background: color-mix(in srgb, var(--error-color, #e03131) 10%, transparent); }
        .ok { color: #2f9e44; }
        .bad { color: var(--error-color, #e03131); font-weight: 650; }
        .muted { color: var(--secondary-text-color, #7b8794); }
        .timeline { display: flex; flex-direction: column; gap: 10px; max-height: 280px; overflow: auto; }
        .event { display: grid; grid-template-columns: 10px 1fr auto; gap: 8px; align-items: start; }
        .tag { font-size: 12px; padding: 2px 8px; border-radius: 999px; background: var(--secondary-background-color, #f0f4f8); }
        .hex {
          font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
          background: var(--secondary-background-color, #f8fafc);
          border-radius: 8px; padding: 10px; line-height: 1.8; word-break: break-all;
        }
        .hex-byte { padding: 1px 3px; border-radius: 4px; }
        .hex-byte.fault { background: #ffe3e3; color: #c92a2a; font-weight: 700; }
        .map-row { display: flex; gap: 8px; align-items: center; margin-top: 10px; }
        input[type="text"], textarea {
          width: 100%; box-sizing: border-box;
          border: 1px solid var(--divider-color, #d9e2ec);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #1f2933);
          border-radius: 8px; padding: 8px;
        }
        textarea { min-height: 72px; resize: vertical; }
        .error { color: var(--error-color, #e03131); margin-bottom: 12px; }
        .hint { margin-top: 10px; font-size: 12px; color: var(--secondary-text-color, #7b8794); }
        @media (max-width: 980px) {
          .grid { grid-template-columns: 1fr; }
          table { display: block; overflow-x: auto; }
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
            <button data-act="rescan" ${this._busy ? "disabled" : ""}>重新扫描</button>
            <button data-act="refresh" ${this._busy ? "disabled" : ""}>立即刷新</button>
          </div>
        </div>
        ${this._error ? `<div class="error">${escapeHtml(this._error)}</div>` : ""}
        <div class="grid">
          <section class="card">
            <h2>室内机状态矩阵</h2>
            <table>
              <thead>
                <tr>
                  <th><input type="checkbox" data-act="select_all" ${allSelected ? "checked" : ""}></th>
                  <th>房间</th>
                  <th>外/内机地址</th>
                  <th>开关</th>
                  <th>模式</th>
                  <th>设定/室温</th>
                  <th>风速</th>
                  <th>故障状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                ${units.map((unit) => this._unitRow(unit)).join("") || `<tr><td colspan="9" class="muted">尚未发现室内机</td></tr>`}
              </tbody>
            </table>
            <div class="hint">提示：点击勾选室内机，可进行批量控制。未读取到的故障码显示为未知，不会当成正常。</div>
          </section>
          <div>
            <section class="card" style="margin-bottom:16px;">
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
                <input type="text" id="map-code" placeholder="0x1A" style="max-width:90px;">
                <span>→</span>
                <input type="text" id="map-label" placeholder="东芝实机故障说明">
                <button data-act="add_map">保存</button>
              </div>
              <textarea id="map-all" placeholder="0x1A=排水泵异常">${escapeHtml(this._mappingDraft)}</textarea>
              <div class="hint">说明：Byte.11 为故障码字段，高亮显示当前故障码。请以东芝室内机/室外机显示为准后写入映射。</div>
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
    const mapAll = this.shadowRoot.getElementById("map-all");
    if (mapAll) {
      mapAll.addEventListener("change", () => {
        this._mappingDraft = mapAll.value;
        this._run(() =>
          this._call("zhonghong_b17_lan/save_fault_mapping", { mapping: mapAll.value })
        );
      });
    }
  }

  _unitRow(unit) {
    const key = `${unit.addr_out}-${unit.addr_in}`;
    const fault = unit.has_fault;
    const faultText =
      unit.error_code == null
        ? "未知"
        : `${unit.error_code_hex || ""} ${fault ? "故障" : "正常"}`;
    const mode = unit.is_on ? MODE_LABELS[unit.mode] || unit.mode || "--" : "关机";
    const fan = FAN_LABELS[unit.fan_mode] || unit.fan_mode || "--";
    const temps =
      unit.target_temperature == null && unit.current_temperature == null
        ? "--"
        : `${unit.target_temperature ?? "--"}°C/${unit.current_temperature ?? "--"}°C`;
    return `
      <tr class="${fault ? "fault-row" : ""}">
        <td><input class="unit-select" type="checkbox" data-key="${escapeHtml(key)}" ${this._selected.has(key) ? "checked" : ""}></td>
        <td>${escapeHtml(unit.name)}</td>
        <td>${escapeHtml(unit.address)}</td>
        <td>${unit.is_on == null ? "未知" : unit.is_on ? "开启" : "关闭"}</td>
        <td>${escapeHtml(mode)}</td>
        <td>${escapeHtml(temps)}</td>
        <td>${unit.is_on ? escapeHtml(fan) : "--"}</td>
        <td class="${fault ? "bad" : unit.error_code == null ? "muted" : "ok"}">${escapeHtml(faultText)}</td>
        <td><button data-act="toggle" data-out="${escapeHtml(unit.addr_out)}" data-in="${escapeHtml(unit.addr_in)}" data-on="${unit.is_on ? "1" : "0"}">${unit.is_on ? "关闭" : "开启"}</button></td>
      </tr>
    `;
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
    if (act === "batch_cool") {
      const units = this._selectedUnits();
      await this._run(() =>
        this._call("zhonghong_b17_lan/batch_control", {
          action: units.length ? "set_selected" : "all_on",
          units,
          hvac_mode: "cool",
          temperature: 25,
          turn_on: true,
        })
      );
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
    if (act === "add_map") {
      const code = this.shadowRoot.getElementById("map-code")?.value?.trim();
      const label = this.shadowRoot.getElementById("map-label")?.value?.trim();
      if (!code || !label) {
        return;
      }
      const next = `${this._mappingDraft ? `${this._mappingDraft}\n` : ""}${code}=${label}`;
      this._mappingDraft = next;
      await this._run(() =>
        this._call("zhonghong_b17_lan/save_fault_mapping", { mapping: next })
      );
    }
  }
}

customElements.define("zhonghong-vrf-panel", ZhonghongVrfPanel);
