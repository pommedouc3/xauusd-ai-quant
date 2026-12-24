(() => {
  const state = {
    sleeve: "ALL",
    direction: "ALL",
    countdown: 10,
    equityPoints: [],
    timer: null,
    resizeRaf: null,
    hoverRaf: null,
    signatures: { status: "", equity: "", trades: "", events: "" },
  };

  const $ = (id) => document.getElementById(id);

  const fmtMoney = (v, signed = false) => {
    const n = Number(v || 0);
    const sign = signed ? (n > 0 ? "+" : n < 0 ? "-" : "") : (n < 0 ? "-" : "");
    return `${sign}$${Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  const fmtPrice = (v, d = 3) => (v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
  const fmtPf = (v, wins = 0) => (v == null ? (wins > 0 ? "∞" : "—") : Number(v).toFixed(3));
  const fmtTs = (iso) => (iso ? iso.replace("T", " ").slice(0, 16) : "—");
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");

  function setPill(el, text, cls) {
    el.textContent = text;
    el.className = `pill ${cls}`;
  }

  function renderStatus(data) {
    const modeBadge = $("mode-badge");
    const connBadge = $("conn-badge");
    if (!data.has_run) {
      setPill(modeBadge, "NO RUN", "pill-neutral");
      setPill(connBadge, "Waiting", "pill-subtle");
      $("last-updated").textContent = data.message || "Belum ada data run.";
      return;
    }

    const r = data.run;
    const k = data.kpis;
    const sw = data.swap_status;

    setPill(modeBadge, r.mode, r.mode === "DEMO_LIVE" ? "pill-warn" : "pill-safe");
    setPill(connBadge, `${r.server || "MT5"} · ${r.login_masked || ""}`, "pill-subtle");

    $("t-bidask").textContent = `${fmtPrice(r.last_bid)} / ${fmtPrice(r.last_ask)}`;
    $("t-spread").textContent = `${Number(r.spread_points || 0).toFixed(1)} pts`;
    const h4sa = r.last_h4_spread_atr != null ? Number(r.last_h4_spread_atr).toFixed(3) : "—";
    const d1sa = r.last_d1_spread_atr != null ? Number(r.last_d1_spread_atr).toFixed(3) : "—";
    $("t-spratr").textContent = `${h4sa} · ${d1sa}`;
    $("t-swap").textContent = sw.label;
    $("t-swap").className = `value mono ${sw.is_swap_free ? "pos" : ""}`;

    $("kpi-equity").textContent = fmtMoney(k.equity);
    const roiEl = $("kpi-roi");
    roiEl.textContent = `ROI ${k.roi_pct >= 0 ? "+" : ""}${Number(k.roi_pct).toFixed(2)}% (Init ${fmtMoney(k.initial_equity)})`;
    roiEl.className = `kpi-sub mono ${k.roi_pct > 0 ? "pos" : k.roi_pct < 0 ? "neg" : ""}`;

    const pnlEl = $("kpi-pnl");
    pnlEl.textContent = fmtMoney(k.realized_pnl, true);
    pnlEl.className = `kpi-value mono ${k.realized_pnl > 0 ? "pos" : k.realized_pnl < 0 ? "neg" : ""}`;
    $("kpi-swap").textContent = `Unreal ${fmtMoney(k.unrealized_pnl, true)} · Swap ${fmtMoney(k.swap_total, true)}`;

    const ov = data.audit.overall;
    $("kpi-wr").textContent = `${Number(k.win_rate_pct).toFixed(1)}%`;
    $("kpi-pf").textContent = `PF ${fmtPf(k.profit_factor, ov.wins)} · ${ov.trades} trades`;

    $("kpi-dd").textContent = `${Number(k.max_drawdown_pct).toFixed(2)}%`;
    setPill($("kpi-ks"), k.kill_switch_status, k.kill_switch_active ? "pill-danger" : "pill-safe");
    $("kpi-ks-sub").textContent = k.kill_switch_active
      ? (k.kill_switch_reason || "Kill switch triggered")
      : "Batas DD 10.0% · Daily 2.0%";

    $("last-updated").textContent = `Last update: ${fmtTs(r.updated_at_utc)} UTC`;

    renderHolding("hold-h4-body", data.active_positions.V2A_H4);
    renderHolding("hold-d1-body", data.active_positions.V2B_D1);

    const rows = [
      ["V2-A (H4)", data.audit.V2A_H4],
      ["V2-B (D1)", data.audit.V2B_D1],
      ["Combined", data.audit.overall],
    ];
    $("audit-body").innerHTML = rows
      .map(([name, s]) => {
        const pnlCls = s.realized_pnl > 0 ? "pos" : s.realized_pnl < 0 ? "neg" : "";
        return `<tr>
          <td><strong>${esc(name)}</strong></td>
          <td class="num mono">${s.trades}</td>
          <td class="num mono">${Number(s.win_rate_pct).toFixed(1)}%</td>
          <td class="num mono">${fmtPf(s.profit_factor, s.wins)}</td>
          <td class="num mono">${s.expectancy_r >= 0 ? "+" : ""}${Number(s.expectancy_r).toFixed(3)}R</td>
          <td class="num mono ${pnlCls}">${fmtMoney(s.realized_pnl, true)}</td>
        </tr>`;
      })
      .join("");

    $("bar-meta").innerHTML = `
      <div>H4 Closed: <span class="mono">${fmtTs(r.last_h4_bar_utc)} UTC</span></div>
      <div>D1 Closed: <span class="mono">${fmtTs(r.last_d1_bar_utc)} UTC</span></div>
    `;
  }

  function renderHolding(elId, pos) {
    const el = $(elId);
    if (!pos) {
      el.className = "holding-empty";
      el.textContent = "FLAT — Waiting for H4/D1 Signal";
      return;
    }
    const dirCls = pos.direction === "LONG" ? "pill-safe" : "pill-danger";
    const uCls = pos.unrealized_pnl_money > 0 ? "pos" : pos.unrealized_pnl_money < 0 ? "neg" : "";
    el.className = "";
    el.innerHTML = `<div class="pos-details">
      <div class="pos-stat"><span class="label">Direction / Lot</span><span class="value"><span class="pill ${dirCls}">${esc(pos.direction)}</span> <span class="mono">${Number(pos.lot).toFixed(2)}</span></span></div>
      <div class="pos-stat"><span class="label">Entry Price</span><span class="value mono">${fmtPrice(pos.entry_price)}</span></div>
      <div class="pos-stat"><span class="label">Unrealized / Swap</span><span class="value mono ${uCls}">${fmtMoney(pos.unrealized_pnl_money, true)} / ${fmtMoney(pos.swap_accrued_money, true)}</span></div>
      <div class="pos-stat"><span class="label">Initial SL</span><span class="value mono">${fmtPrice(pos.initial_sl)}</span></div>
      <div class="pos-stat"><span class="label">Trailing Stop</span><span class="value mono">${fmtPrice(pos.trailing_sl)}</span></div>
      <div class="pos-stat"><span class="label">Opened (UTC)</span><span class="value mono">${fmtTs(pos.entry_time_utc)}</span></div>
    </div>`;
  }

  function renderTrades(data) {
    const tbody = $("trades-body");
    const list = data.trades || [];
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="11" class="empty-cell">Belum ada trade tertutup untuk filter ini.</td></tr>';
      return;
    }
    tbody.innerHTML = list
      .map((t) => {
        const pnlCls = t.pnl_money > 0 ? "pos" : t.pnl_money < 0 ? "neg" : "";
        const dirCls = t.direction === "LONG" ? "pill-safe" : "pill-danger";
        return `<tr>
          <td class="mono">${esc(t.sleeve)}</td>
          <td><span class="pill ${dirCls}">${esc(t.direction)}</span></td>
          <td class="mono">${fmtTs(t.entry_time_utc)}</td>
          <td class="mono">${fmtTs(t.exit_time_utc)}</td>
          <td class="num mono">${Number(t.lot).toFixed(2)}</td>
          <td class="num mono">${fmtPrice(t.entry_price)}</td>
          <td class="num mono">${fmtPrice(t.exit_price)}</td>
          <td class="num mono">${fmtMoney(t.swap_money, true)}</td>
          <td class="num mono ${pnlCls}">${fmtMoney(t.pnl_money, true)}</td>
          <td class="num mono ${pnlCls}">${t.r_multiple >= 0 ? "+" : ""}${Number(t.r_multiple).toFixed(3)}R</td>
          <td><span class="pill pill-subtle mono">${esc(t.exit_reason)}</span></td>
        </tr>`;
      })
      .join("");
  }

  function renderEvents(data) {
    const el = $("events-list");
    const list = data.events || [];
    if (!list.length) {
      el.innerHTML = '<div class="empty-cell">Belum ada event tercatat.</div>';
      return;
    }
    el.innerHTML = list
      .map((ev) => {
        const cls = ev.level === "ERROR" ? "ERROR" : ev.level === "WARN" ? "WARN" : ev.event_type;
        return `<div class="event-item ${esc(cls)}">
          <div class="event-top mono">
            <span><strong>${esc(ev.event_type)}</strong> &middot; ${esc(ev.sleeve)}</span>
            <span>${fmtTs(ev.timestamp_utc)} UTC</span>
          </div>
          <div>${esc(ev.message)}</div>
        </div>`;
      })
      .join("");
  }

  function drawEquityChart(points) {
    const canvas = $("equity-canvas");
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(260, Math.floor(rect.width));
    const h = Math.max(180, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    $("eq-points-count").textContent = `${points.length} snapshot${points.length === 1 ? "" : "s"}`;
    if (!points.length) {
      ctx.fillStyle = "#b89aa0";
      ctx.font = "12px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Menunggu snapshot ekuitas pertama…", w / 2, h / 2);
      return;
    }

    const pad = { l: 64, r: 16, t: 18, b: 28 };
    const cw = w - pad.l - pad.r;
    const ch = h - pad.t - pad.b;
    const eqs = points.map((p) => Number(p.equity));
    let minY = Math.min(...eqs);
    let maxY = Math.max(...eqs);
    if (maxY - minY < 1e-6) {
      minY -= 50;
      maxY += 50;
    } else {
      const m = (maxY - minY) * 0.12;
      minY -= m;
      maxY += m;
    }
    const xOf = (i) => (points.length === 1 ? pad.l + cw / 2 : pad.l + (i / (points.length - 1)) * cw);
    const yOf = (v) => pad.t + (1 - (v - minY) / (maxY - minY)) * ch;

    const delta = eqs[eqs.length - 1] - eqs[0];
    const lineColor = delta > 1e-6 ? "#34d399" : delta < -1e-6 ? "#fb7185" : "#f43f5e";
    const fillTop = delta > 1e-6
      ? "rgba(52, 211, 153, 0.24)"
      : delta < -1e-6
        ? "rgba(251, 113, 133, 0.24)"
        : "rgba(244, 63, 94, 0.20)";
    const fillBottom = delta > 1e-6
      ? "rgba(52, 211, 153, 0.01)"
      : "rgba(244, 63, 94, 0.01)";

    ctx.strokeStyle = "rgba(248, 200, 210, 0.08)";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#b89aa0";
    ctx.font = "10.5px ui-monospace, monospace";
    ctx.textAlign = "right";
    for (let g = 0; g <= 4; g++) {
      const val = minY + (g / 4) * (maxY - minY);
      const y = yOf(val);
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.stroke();
      ctx.fillText(fmtMoney(val), pad.l - 8, y + 3.5);
    }

    if (points.length > 1) {
      const grad = ctx.createLinearGradient(0, pad.t, 0, pad.t + ch);
      grad.addColorStop(0, fillTop);
      grad.addColorStop(1, fillBottom);
      ctx.beginPath();
      ctx.moveTo(xOf(0), pad.t + ch);
      points.forEach((p, i) => ctx.lineTo(xOf(i), yOf(Number(p.equity))));
      ctx.lineTo(xOf(points.length - 1), pad.t + ch);
      ctx.closePath();
      ctx.fillStyle = grad;
      ctx.fill();

      // Lightweight double-stroke halo (avoids costly GPU shadowBlur repaint).
      const traceLine = () => {
        ctx.beginPath();
        points.forEach((p, i) => {
          const x = xOf(i);
          const y = yOf(Number(p.equity));
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
      };
      traceLine();
      ctx.strokeStyle = fillTop;
      ctx.lineWidth = 6;
      ctx.stroke();
      traceLine();
      ctx.strokeStyle = lineColor;
      ctx.lineWidth = 2.2;
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.arc(xOf(0), yOf(eqs[0]), 6.5, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(244, 63, 94, 0.25)";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(xOf(0), yOf(eqs[0]), 3.8, 0, Math.PI * 2);
      ctx.fillStyle = lineColor;
      ctx.fill();
    }

    ctx.textAlign = "center";
    ctx.fillStyle = "#b89aa0";
    ctx.fillText(fmtTs(points[0].timestamp_utc), xOf(0), h - 8);
    if (points.length > 1) {
      ctx.fillText(fmtTs(points[points.length - 1].timestamp_utc), xOf(points.length - 1), h - 8);
    }
  }

  function bindChartHover() {
    const canvas = $("equity-canvas");
    const tip = $("chart-tooltip");
    canvas.addEventListener("mousemove", (e) => {
      if (state.hoverRaf) return;
      const clientX = e.clientX;
      const clientY = e.clientY;
      state.hoverRaf = requestAnimationFrame(() => {
        state.hoverRaf = null;
        const pts = state.equityPoints;
        if (!pts.length) {
          tip.classList.add("hidden");
          return;
        }
        const rect = canvas.getBoundingClientRect();
        const padL = 64, padR = 16;
        const relX = Math.max(0, Math.min(rect.width - padL - padR, clientX - rect.left - padL));
        const idx = pts.length === 1 ? 0 : Math.round((relX / (rect.width - padL - padR)) * (pts.length - 1));
        const p = pts[Math.max(0, Math.min(pts.length - 1, idx))];
        tip.innerHTML = `<div class="mono">${fmtTs(p.timestamp_utc)} UTC</div><div class="mono">Eq: ${fmtMoney(p.equity)} &middot; DD: ${Number(p.drawdown_pct).toFixed(2)}%</div>`;
        tip.style.left = `${Math.min(rect.width - 170, Math.max(8, clientX - rect.left + 12))}px`;
        tip.style.top = `${Math.max(8, clientY - rect.top - 42)}px`;
        tip.classList.remove("hidden");
      });
    });
    canvas.addEventListener("mouseleave", () => {
      if (state.hoverRaf) {
        cancelAnimationFrame(state.hoverRaf);
        state.hoverRaf = null;
      }
      tip.classList.add("hidden");
    });
  }

  async function refreshAll(force = false) {
    state.countdown = 10;
    $("countdown").textContent = `(${state.countdown}s)`;
    try {
      const [status, equity, trades, events] = await Promise.all([
        fetch("/api/status").then((r) => r.json()),
        fetch("/api/equity").then((r) => r.json()),
        fetch(`/api/trades?sleeve=${encodeURIComponent(state.sleeve)}&direction=${encodeURIComponent(state.direction)}`).then((r) => r.json()),
        fetch("/api/events").then((r) => r.json()),
      ]);

      const sigStatus = JSON.stringify(status);
      if (force || sigStatus !== state.signatures.status) {
        state.signatures.status = sigStatus;
        renderStatus(status);
      }

      const sigEquity = JSON.stringify(equity);
      if (force || sigEquity !== state.signatures.equity) {
        state.signatures.equity = sigEquity;
        state.equityPoints = equity.points || [];
        drawEquityChart(state.equityPoints);
      }

      const sigTrades = JSON.stringify(trades);
      if (force || sigTrades !== state.signatures.trades) {
        state.signatures.trades = sigTrades;
        renderTrades(trades);
      }

      const sigEvents = JSON.stringify(events);
      if (force || sigEvents !== state.signatures.events) {
        state.signatures.events = sigEvents;
        renderEvents(events);
      }
    } catch (err) {
      setPill($("mode-badge"), "API ERROR", "pill-danger");
      console.error(err);
    }
  }

  function bindFilters() {
    document.querySelectorAll("#filter-sleeve button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#filter-sleeve button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.sleeve = btn.dataset.val;
        refreshAll();
      });
    });
    document.querySelectorAll("#filter-dir button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#filter-dir button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.direction = btn.dataset.val;
        refreshAll();
      });
    });
    $("refresh-btn").addEventListener("click", () => refreshAll(true));
  }

  bindFilters();
  bindChartHover();
  window.addEventListener("resize", () => {
    if (state.resizeRaf) return;
    state.resizeRaf = requestAnimationFrame(() => {
      state.resizeRaf = null;
      drawEquityChart(state.equityPoints);
    });
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      refreshAll();
    }
  });
  refreshAll(true);
  state.timer = setInterval(() => {
    if (document.hidden) return;
    state.countdown -= 1;
    if (state.countdown <= 0) {
      refreshAll();
    } else {
      $("countdown").textContent = `(${state.countdown}s)`;
    }
  }, 1000);
})();
