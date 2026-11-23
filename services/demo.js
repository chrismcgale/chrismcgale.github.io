// Monitoring demo: simulated sensor nodes, on-device buffering and alert rules.
// Everything runs client-side; there is no device or server behind this page.
(function () {
  "use strict";

  const SAMPLE_S = 10;        // node sample period
  const WINDOW_S = 30 * 60;   // chart window
  const HOLD_S = 120;         // outside band this long -> alert
  const CLEAR_S = 120;        // back inside this long -> resolved
  const STALE_S = 180;        // no samples this long -> no-data alert
  const BUF_CAP = 720;        // 2 h of samples held on the node while offline
  const OUTAGE_S = 6 * 60;    // WiFi outage length

  // ---- node definitions ---------------------------------------------------

  // Thermostat plant: dT/dt = (ambient - T)/tau + heat - cooling(on)
  function thermo(p) {
    return {
      T: p.sp, on: false,
      step(dt, f) {
        const tau = f.door ? p.tau / 12 : p.tau;
        const cool = f.nocool ? 0 : p.cool;
        if (this.T > p.sp + p.hyst) this.on = true;
        if (this.T < p.sp - p.hyst) this.on = false;
        this.T += dt * ((p.ambient - this.T) / tau + (p.heat || 0) - (this.on ? cool : 0));
        const noisy = this.T + gauss() * 0.03;
        return Math.round(noisy / 0.0625) * 0.0625;   // DS18B20 12-bit
      },
    };
  }

  // Single-zone CO2 balance: dC/dt = occ*G - (C - 420) * ach / 3600
  function co2() {
    return {
      C: 760, occ: 4, drift: 0,
      step(dt, f) {
        this.drift += dt;
        if (this.drift > 300) {               // occupancy wanders every 5 min
          this.drift = 0;
          this.occ = Math.max(2, Math.min(5, this.occ + Math.round(gauss() * 1.2)));
        }
        const occ = f.meeting ? 12 : this.occ;
        const ach = f.novent ? 0.3 : 2.0;
        this.C += dt * (occ * 0.0528 - (this.C - 420) * ach / 3600);
        return Math.round(this.C + gauss() * 8);   // SCD41 reports integer ppm
      },
    };
  }

  const DEFS = [
    {
      id: "node-01", name: "Walk-in cooler", unit: "°C", dec: 1, lo: 1, hi: 5,
      plant: () => thermo({ sp: 3, hyst: 0.6, ambient: 20, tau: 3000, cool: 0.02 }),
      faults: [
        { key: "door", label: "door left open", dur: 5 * 60 },
        { key: "nocool", label: "compressor failure", dur: 15 * 60 },
      ],
    },
    {
      id: "node-02", name: "Fermenter FV-2", unit: "°C", dec: 2, lo: 17.5, hi: 20.5,
      plant: () => thermo({ sp: 19, hyst: 0.3, ambient: 22, tau: 20000, heat: 0.0015, cool: 0.004 }),
      faults: [
        { key: "nocool", label: "glycol pump stops", dur: 25 * 60 },
      ],
    },
    {
      id: "node-03", name: "Freezer", unit: "°C", dec: 1, lo: null, hi: -15,
      plant: () => thermo({ sp: -19, hyst: 1, ambient: 20, tau: 8000, cool: 0.015 }),
      faults: [
        { key: "nocool", label: "power cut", dur: 20 * 60 },
        { key: "door", label: "door ajar", dur: 6 * 60 },
      ],
    },
    {
      id: "node-04", name: "Office CO₂", unit: "ppm", dec: 0, lo: null, hi: 1000,
      plant: () => co2(),
      faults: [
        { key: "meeting", label: "12-person meeting", dur: 30 * 60 },
        { key: "novent", label: "ventilation off", dur: 30 * 60 },
      ],
    },
  ];

  // ---- state --------------------------------------------------------------

  let simT, nextSample, speed = 10, paused = false, nodes, events;
  const grid = document.getElementById("nodes");
  const logEl = document.getElementById("log");

  function gauss() {
    let u = 0, v = 0;
    while (u === 0) u = Math.random();
    while (v === 0) v = Math.random();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  function hms(t) {
    const d = new Date(t * 1000);
    return d.toTimeString().slice(0, 8);
  }
  function hm(t) { return hms(t).slice(0, 5); }

  function fmt(n, v) {
    return v.toFixed(n.def.dec);
  }

  function makeNode(def) {
    return {
      def, plant: def.plant(),
      lo: def.lo, hi: def.hi,
      series: [],                 // what the server has received {t, v}
      buffer: [],                 // queued on the node while offline
      online: true, offlineUntil: 0,
      gaps: [],                   // {t0, t1, filled}
      faults: {},                 // key -> sim time when it ends
      alert: "ok", pendingSince: 0, lastOutside: 0, startedAt: 0,
      lastRx: 0, nodata: false, dropped: 0,
      el: null,
    };
  }

  function reset() {
    simT = Math.floor(Date.now() / 1000) - WINDOW_S;
    simT -= simT % SAMPLE_S;
    nextSample = simT;
    nodes = DEFS.map(makeNode);
    events = [];
    // pre-fill one window of history so the charts start populated
    const end = simT + WINDOW_S;
    while (nextSample <= end) { tick(nextSample, true); nextSample += SAMPLE_S; }
    simT = end;
    render();
    renderLog();
  }

  // ---- simulation ---------------------------------------------------------

  function tick(t, quiet) {
    for (const n of nodes) {
      const f = {};
      for (const k in n.faults) {
        if (t < n.faults[k]) f[k] = true;
        else { delete n.faults[k]; if (!quiet) log(t, n, "net", "fault cleared: " + labelFor(n, k)); }
      }
      const v = n.plant.step(SAMPLE_S, f);

      if (!n.online && t >= n.offlineUntil) reconnect(n, t);

      if (n.online) receive(n, { t, v }, false);
      else {
        n.buffer.push({ t, v });
        if (n.buffer.length > BUF_CAP) { n.buffer.shift(); n.dropped++; }
      }
    }
  }

  function labelFor(n, key) {
    const f = n.def.faults.find((x) => x.key === key);
    return f ? f.label : key;
  }

  function receive(n, s, late) {
    n.series.push(s);
    n.lastRx = Math.max(n.lastRx, s.t);
    if (n.nodata && !late) {
      n.nodata = false;
      log(s.t, n, "ok", "data resumed");
    }
    evaluate(n, s, late);
  }

  function evaluate(n, s, late) {
    const outside = (n.hi != null && s.v > n.hi) || (n.lo != null && s.v < n.lo);
    if (outside) n.lastOutside = s.t;
    if (n.alert === "ok") {
      if (outside) { n.alert = "pending"; n.pendingSince = s.t; }
    } else if (n.alert === "pending") {
      if (!outside) n.alert = "ok";
      else if (s.t - n.pendingSince >= HOLD_S) {
        n.alert = "firing";
        n.startedAt = n.pendingSince;
        const where = n.hi != null && s.v > n.hi ? "above " + fmt(n, n.hi) : "below " + fmt(n, n.lo);
        let msg = n.def.name + " " + fmt(n, s.v) + " " + n.def.unit + ", " + where + " since " + hm(n.pendingSince);
        if (late) msg += " (raised from buffered data)";
        log(late ? n.rxAt : s.t, n, "alert", msg);
      }
    } else if (n.alert === "firing") {
      if (!outside && s.t - n.lastOutside >= CLEAR_S) {
        n.alert = "ok";
        const mins = Math.round((n.lastOutside - n.startedAt) / 60);
        log(late ? n.rxAt : s.t, n, "ok", "resolved, " + fmt(n, s.v) + " " + n.def.unit + " (excursion " + mins + " min)");
      }
    }
  }

  function disconnect(n) {
    if (!n.online) return;
    n.online = false;
    n.offlineUntil = simT + OUTAGE_S;
    n.gaps.push({ t0: simT, t1: null, filled: false });
    log(simT, n, "net", "WiFi lost; node buffering locally");
  }

  function reconnect(n, t) {
    n.online = true;
    n.rxAt = t;
    const gap = n.gaps[n.gaps.length - 1];
    if (gap) { gap.t1 = t; gap.filled = n.buffer.length > 0; }
    const count = n.buffer.length;
    let msg = "reconnected; uploaded " + count + " buffered samples";
    if (n.dropped) { msg += ", " + n.dropped + " oldest dropped (buffer full)"; n.dropped = 0; }
    log(t, n, "net", msg);
    if (n.nodata) { n.nodata = false; log(t, n, "ok", "data resumed, no-data alert cleared"); }
    for (const s of n.buffer) receive(n, s, true);
    n.buffer = [];
  }

  function injectFault(n, f) {
    if (n.faults[f.key] && n.faults[f.key] > simT) return;
    n.faults[f.key] = simT + f.dur;
    log(simT, n, "net", "fault injected: " + f.label + " (" + Math.round(f.dur / 60) + " min)");
  }

  function checkStale() {
    for (const n of nodes) {
      if (!n.nodata && simT - n.lastRx > STALE_S) {
        n.nodata = true;
        log(simT, n, "alert", "no data from " + n.def.id + " for " + Math.round(STALE_S / 60) + " min");
      }
    }
  }

  function trim() {
    const cut = simT - WINDOW_S - SAMPLE_S;
    for (const n of nodes) {
      let i = 0;
      while (i < n.series.length && n.series[i].t < cut) i++;
      if (i) n.series.splice(0, i);
      n.gaps = n.gaps.filter((g) => g.t1 == null || g.t1 >= cut);
    }
  }

  // ---- event log ----------------------------------------------------------

  function log(t, n, lvl, msg) {
    events.unshift({ t, id: n.def.id, lvl, msg });
    if (events.length > 60) events.pop();
    renderLog();
  }

  function renderLog() {
    document.getElementById("log-count").textContent = events.length + (events.length === 1 ? " event" : " events");
    if (!events.length) {
      logEl.innerHTML = '<li class="empty">No events yet. Inject a fault on one of the nodes above.</li>';
      return;
    }
    const tag = { alert: "ALERT", ok: "OK", net: "INFO" };
    logEl.innerHTML = events.map((e) =>
      '<li><time>' + hms(e.t) + '</time><span class="lvl lvl--' + e.lvl + '">' + tag[e.lvl] + " · " + e.id +
      "</span><span>" + escapeHtml(e.msg) + "</span></li>"
    ).join("");
  }

  function escapeHtml(s) {
    return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  // ---- DOM ----------------------------------------------------------------

  function render() {
    grid.innerHTML = "";
    for (const n of nodes) {
      const el = document.createElement("div");
      el.className = "node";
      const step = n.def.dec === 0 ? 50 : 0.5;
      el.innerHTML =
        '<div class="node-top"><h3>' + n.def.name + '</h3><span class="node-id">' + n.def.id + "</span></div>" +
        '<div class="node-read"><span class="node-val"><span data-v>--</span><small>' + n.def.unit + "</small></span>" +
        '<span class="chip" data-chip>OK</span></div>' +
        '<canvas aria-label="' + n.def.name + ' chart, last 30 minutes" role="img"></canvas>' +
        '<div class="node-meta"><span>link <b data-link>online</b></span><span>on-device buffer <b data-buf>0</b></span>' +
        "<span>last sample <b data-last>--</b></span></div>" +
        '<div class="node-band">alert band' +
        (n.lo != null ? ' <label>low <input type="number" step="' + step + '" data-lo value="' + n.lo + '"></label>' : "") +
        ' <label>high <input type="number" step="' + step + '" data-hi value="' + n.hi + '"></label> ' + n.def.unit + "</div>" +
        '<div class="node-actions"></div>';

      const actions = el.querySelector(".node-actions");
      for (const f of n.def.faults) {
        const b = document.createElement("button");
        b.className = "btn"; b.type = "button"; b.textContent = f.label;
        b.dataset.fault = f.key;
        b.addEventListener("click", () => injectFault(n, f));
        actions.appendChild(b);
      }
      const w = document.createElement("button");
      w.className = "btn"; w.type = "button"; w.textContent = "drop WiFi, " + OUTAGE_S / 60 + " min";
      w.dataset.wifi = "1";
      w.addEventListener("click", () => disconnect(n));
      actions.appendChild(w);

      const lo = el.querySelector("[data-lo]");
      const hi = el.querySelector("[data-hi]");
      if (lo) lo.addEventListener("change", () => { const x = parseFloat(lo.value); if (!isNaN(x)) n.lo = x; });
      hi.addEventListener("change", () => { const x = parseFloat(hi.value); if (!isNaN(x)) n.hi = x; });

      n.el = el;
      n.canvas = el.querySelector("canvas");
      grid.appendChild(el);
    }
  }

  function update() {
    document.getElementById("clock").textContent = hms(simT);
    for (const n of nodes) {
      const el = n.el;
      const last = n.series[n.series.length - 1];
      el.querySelector("[data-v]").textContent = last ? fmt(n, last.v) : "--";
      el.querySelector("[data-last]").textContent = last ? hms(last.t) : "--";
      const link = el.querySelector("[data-link]");
      link.textContent = n.online ? "online" : "offline, " + Math.max(0, Math.ceil((n.offlineUntil - simT) / 60)) + " min left";
      el.querySelector("[data-buf]").textContent = n.buffer.length + " samples";

      const chip = el.querySelector("[data-chip]");
      let state = n.alert;
      if (n.nodata) state = "nodata";
      chip.className = "chip chip--" + state;
      chip.textContent = { ok: "OK", pending: "OUTSIDE BAND", firing: "ALERT", nodata: "NO DATA" }[state];
      el.classList.toggle("is-firing", n.alert === "firing" || n.nodata);

      for (const b of el.querySelectorAll("[data-fault]")) {
        const end = n.faults[b.dataset.fault];
        b.disabled = !!(end && end > simT);
      }
      el.querySelector("[data-wifi]").disabled = !n.online;
      draw(n);
    }
  }

  // ---- chart --------------------------------------------------------------

  function draw(n) {
    const cv = n.canvas;
    const dpr = window.devicePixelRatio || 1;
    const W = cv.clientWidth, H = cv.clientHeight;
    if (!W) return;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    }
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const css = getComputedStyle(document.documentElement);
    const C = (name) => css.getPropertyValue(name).trim();
    const ink = C("--ink"), soft = C("--ink-soft"), faint = C("--ink-faint");
    const line = C("--line"), amber = C("--amber"), sunken = C("--paper-sunken");
    const mono = "10px " + C("--mono");

    const padL = 40, padR = 6, padT = 8, padB = 18;
    const pw = W - padL - padR, ph = H - padT - padB;
    const t1 = simT, t0 = simT - WINDOW_S;
    const X = (t) => padL + ((t - t0) / WINDOW_S) * pw;

    // y range: data plus thresholds
    let ymin = Infinity, ymax = -Infinity;
    for (const s of n.series) if (s.t >= t0) { ymin = Math.min(ymin, s.v); ymax = Math.max(ymax, s.v); }
    if (n.hi != null) { ymin = Math.min(ymin, n.hi); ymax = Math.max(ymax, n.hi); }
    if (n.lo != null) { ymin = Math.min(ymin, n.lo); ymax = Math.max(ymax, n.lo); }
    if (!isFinite(ymin)) { ymin = 0; ymax = 1; }
    const span = Math.max(ymax - ymin, n.def.dec === 0 ? 100 : 1);
    ymin -= span * 0.12; ymax += span * 0.12;
    const Y = (v) => padT + (1 - (v - ymin) / (ymax - ymin)) * ph;

    // allowed band
    const bandTop = Y(n.hi != null ? n.hi : ymax), bandBot = Y(n.lo != null ? n.lo : ymin);
    ctx.fillStyle = sunken;
    ctx.fillRect(padL, bandTop, pw, bandBot - bandTop);

    // gaps
    for (const g of n.gaps) {
      const a = Math.max(X(g.t0), padL), b = X(g.t1 == null ? t1 : g.t1);
      if (b <= padL) continue;
      ctx.save();
      ctx.beginPath(); ctx.rect(a, padT, b - a, ph); ctx.clip();
      ctx.strokeStyle = g.t1 == null ? soft : line;
      ctx.lineWidth = 1;
      for (let x = a - ph; x < b; x += 7) { ctx.beginPath(); ctx.moveTo(x, padT + ph); ctx.lineTo(x + ph, padT); ctx.stroke(); }
      ctx.restore();
      ctx.fillStyle = g.t1 == null ? ink : faint;
      ctx.font = mono;
      const label = g.t1 == null ? "offline" : g.filled ? "backfilled" : "no data";
      if (b - a > 44) ctx.fillText(label, a + 4, padT + 11);
    }

    // thresholds
    ctx.setLineDash([4, 3]);
    ctx.strokeStyle = amber; ctx.lineWidth = 1;
    for (const th of [n.hi, n.lo]) {
      if (th == null) continue;
      ctx.beginPath(); ctx.moveTo(padL, Y(th)); ctx.lineTo(padL + pw, Y(th)); ctx.stroke();
    }
    ctx.setLineDash([]);

    // y labels
    ctx.fillStyle = faint; ctx.font = mono; ctx.textAlign = "right";
    // thresholds first so they win any overlap with the generic ticks
    const ticks = [n.hi, n.lo].filter((th) => th != null);
    ticks.push(ymin + (ymax - ymin) * 0.12, ymax - (ymax - ymin) * 0.12);
    const used = [];
    for (const v of ticks) {
      const y = Y(v);
      if (used.some((u) => Math.abs(u - y) < 11)) continue;
      used.push(y);
      ctx.fillText(v.toFixed(n.def.dec === 0 ? 0 : 1), padL - 5, y + 3);
    }

    // x labels every 10 min
    ctx.textAlign = "center";
    ctx.strokeStyle = line;
    const step = 600;
    for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) {
      const x = X(t);
      ctx.beginPath(); ctx.moveTo(x, padT + ph); ctx.lineTo(x, padT + ph + 3); ctx.stroke();
      ctx.fillText(hm(t), x, H - 4);
    }
    ctx.textAlign = "left";

    // trace: break where samples are missing, amber where outside band
    const out = (v) => (n.hi != null && v > n.hi) || (n.lo != null && v < n.lo);
    ctx.lineWidth = 1.4;
    ctx.lineJoin = "round";
    let prev = null;
    for (const s of n.series) {
      if (s.t < t0) { prev = s; continue; }
      if (prev && s.t - prev.t <= SAMPLE_S * 1.5) {
        ctx.strokeStyle = out(s.v) || out(prev.v) ? amber : ink;
        ctx.lineWidth = out(s.v) || out(prev.v) ? 2 : 1.4;
        ctx.beginPath(); ctx.moveTo(X(prev.t), Y(prev.v)); ctx.lineTo(X(s.t), Y(s.v)); ctx.stroke();
      }
      prev = s;
    }

    // axis
    ctx.strokeStyle = soft; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(padL, padT); ctx.lineTo(padL, padT + ph); ctx.lineTo(padL + pw, padT + ph); ctx.stroke();
  }

  // ---- loop + controls ----------------------------------------------------

  let lastFrame = performance.now();
  function frame(now) {
    const dt = Math.min((now - lastFrame) / 1000, 1);   // cap after a hidden tab
    lastFrame = now;
    if (!paused) {
      simT += dt * speed;
      while (nextSample <= simT) { tick(nextSample, false); nextSample += SAMPLE_S; }
      checkStale();
      trim();
    }
    update();
    requestAnimationFrame(frame);
  }

  document.getElementById("speed").addEventListener("click", (e) => {
    const b = e.target.closest("[data-speed]");
    if (!b) return;
    speed = +b.dataset.speed;
    for (const x of document.querySelectorAll("[data-speed]")) x.setAttribute("aria-pressed", x === b ? "true" : "false");
  });
  const pauseBtn = document.getElementById("pause");
  pauseBtn.addEventListener("click", () => {
    paused = !paused;
    pauseBtn.setAttribute("aria-pressed", paused ? "true" : "false");
    pauseBtn.textContent = paused ? "resume" : "pause";
  });
  document.getElementById("reset").addEventListener("click", reset);

  reset();
  requestAnimationFrame(frame);
})();
