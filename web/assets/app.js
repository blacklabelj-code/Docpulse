/* DocPulse — dashboard
 *
 * Everything on this page comes from the demo server: /api/stats for the numbers,
 * /api/events for the feed, and /api/stream (server-sent events) for opens that
 * happen while you watch. The "Simulate a client open" button hits /api/simulate,
 * so the live path is the same one a real client's click would take.
 */

(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  const state = { stats: null, links: [], events: [], days: 14, query: "", filter: null,
                  cfg: null, alerts: null, plan: "pro" };

  /* ------------------------------------------------------------- identity */
  // A workspace id is only created when a license is activated here, so the public
  // dashboard keeps showing the demo workspace until this browser owns a plan.
  const STORE_KEY = "docpulse.dashboard.v1";
  const identity = { ws: null, key: null };

  function loadIdentity() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "{}");
      identity.ws = saved.ws || null;
      identity.key = saved.key || null;
    } catch { identity.ws = null; identity.key = null; }
  }

  function saveIdentity() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(identity)); } catch { /* private mode */ }
  }

  function newWorkspace() {
    const rnd = () => Math.random().toString(16).slice(2, 8);
    return "ws_" + rnd() + rnd();
  }

  function withHeaders(extra) {
    const h = Object.assign({}, extra || {});
    if (identity.ws) h["X-DocPulse-Workspace"] = identity.ws;
    if (identity.key) h["X-DocPulse-License"] = identity.key;
    return h;
  }

  async function api(path, opts) {
    const options = Object.assign({}, opts || {});
    if (options.json !== undefined) {
      options.method = options.method || "POST";
      options.body = JSON.stringify(options.json);
      delete options.json;
    }
    options.headers = withHeaders(Object.assign({ "Content-Type": "application/json" }, options.headers));
    const res = await fetch(path, options);
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || "HTTP " + res.status);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  const FLAG = {
    US: "🇺🇸", CA: "🇨🇦", MX: "🇲🇽", BR: "🇧🇷", CO: "🇨🇴", UK: "🇬🇧", IE: "🇮🇪", PT: "🇵🇹",
    ES: "🇪🇸", FR: "🇫🇷", DE: "🇩🇪", NL: "🇳🇱", BE: "🇧🇪", CH: "🇨🇭", SE: "🇸🇪", NO: "🇳🇴",
    DK: "🇩🇰", FI: "🇫🇮", PL: "🇵🇱", CZ: "🇨🇿", TR: "🇹🇷", NG: "🇳🇬", ZA: "🇿🇦", KE: "🇰🇪",
    AE: "🇦🇪", PK: "🇵🇰", IN: "🇮🇳", SG: "🇸🇬", HK: "🇭🇰", CN: "🇨🇳", JP: "🇯🇵", KR: "🇰🇷",
    ID: "🇮🇩", PH: "🇵🇭", AU: "🇦🇺", NZ: "🇳🇿",
  };

  const KIND_GLYPH = { gdoc: "G", gslide: "S", gsheet: "X", notion: "N", pdf: "PDF",
                       drive: "D", dropbox: "P", link: "L" };

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  /* --------------------------------------------------------------- format */

  function ago(isoStr) {
    if (!isoStr) return "—";
    const s = Math.max(0, (Date.now() - new Date(isoStr)) / 1000);
    if (s < 45) return "now";
    if (s < 3600) return Math.round(s / 60) + "m";
    if (s < 86400) {
      const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
      return m && h < 5 ? `${h}h ${m}m` : `${h}h`;
    }
    if (s < 604800) return Math.floor(s / 86400) + "d";
    return new Date(isoStr).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  function clockTime(isoStr) {
    return new Date(isoStr).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  }

  function dur(ms, long) {
    if (!ms) return "—";
    const s = Math.round(ms / 1000);
    if (s < 60) return s + "s";
    const m = Math.floor(s / 60), r = s % 60;
    if (long) return r >= 5 ? `${m}m ${r}s` : `${m}m`;
    return r >= 5 ? `${m}m ${r}s` : `${m}m`;
  }

  function span(sec) {
    if (!sec) return "—";
    if (sec < 3600) return Math.round(sec / 60) + "m";
    const h = Math.floor(sec / 3600), d = Math.floor(h / 24);
    if (d >= 1) return `${d}d ${h % 24}h`;
    const m = Math.round((sec % 3600) / 60);
    return m && h < 6 ? `${h}h ${m}m` : `${h}h`;
  }

  const nf = (n) => new Intl.NumberFormat("en-US").format(n);

  /* --------------------------------------------------------------- render */

  function renderKpis(d) {
    const k = d.kpis;
    $("#kpiOpens").textContent = nf(k.opens);
    $("#kpiOpensTrend").textContent = `+${k.opensThisWeek} this week`;
    $("#kpiOpensSub").textContent = `${k.tracked} tracked links`;
    $("#kpiOpensTrend").className = "kpi-trend " + (k.opensThisWeek ? "up" : "");

    $("#kpiRate").innerHTML = `${Math.round(k.openRate * 100)}<small>%</small>`;
    $("#kpiRateSub").textContent = `${k.openedCount} of ${k.tracked} opened`;
    $("#kpiRateBar").style.width = Math.round(k.openRate * 100) + "%";

    $("#kpiTtf").textContent = span(k.medianFirstOpenSec);
    $("#kpiTtfSub").textContent = "send → first view";

    $("#kpiRead").textContent = dur(k.avgDurationMs);
    $("#kpiReadSub").textContent = `across ${k.opens} opens`;

    $("#navProposals").textContent = k.tracked;
    $("#navClients").textContent = new Set(d.links.map((l) => l.client)).size;

    // sparkline: last 14 days of opens
    const series = d.series.slice(-14);
    const max = Math.max(...series.map((s) => s.opens), 1);
    const w = 66, h = 18;
    const pts = series.map((s, i) => {
      const x = (i / (series.length - 1)) * w;
      const y = h - (s.opens / max) * (h - 2) - 1;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    $("#kpiSpark").innerHTML =
      `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
         <polyline points="${pts.join(" ")}" fill="none" stroke="#4B4BF7" stroke-width="1.6"
                   stroke-linecap="round" stroke-linejoin="round" opacity=".85"/>
         <circle cx="${pts.at(-1).split(",")[0]}" cy="${pts.at(-1).split(",")[1]}" r="1.9" fill="#4B4BF7"/>
       </svg>`;

    const bars = series.slice(-6).map((s) => Math.round(4 + (s.opens / max) * 11));
    $("#kpiBars").innerHTML = bars.map((b) => `<i style="height:${b}px"></i>`).join("");

    const reading = d.links.filter((l) => l.status === "reading");
    $("#liveNow").textContent = String(reading.length);
    $("#liveText").textContent = reading.length
      ? `${reading[0].client} is reading ${reading[0].docTitle.replace(/ —.*/, "")}`
      : "No one reading right now";
  }

  function niceMax(v) {
    if (v <= 4) return 4;
    const step = Math.pow(10, Math.floor(Math.log10(v)));
    const mult = [1, 2, 2.5, 5, 10].find((m) => m * step >= v) || 10;
    return mult * step;
  }

  function renderChart() {
    const data = state.stats.series.slice(-state.days);
    const W = 640, H = 186, padL = 24, padR = 10, padT = 14, padB = 24;
    const max = niceMax(Math.max(...data.map((d) => d.opens), 1));
    const n = data.length;
    const x = (i) => padL + (i * (W - padL - padR)) / Math.max(1, n - 1);
    const y = (v) => padT + (H - padT - padB) * (1 - v / max);

    const pts = data.map((d, i) => [x(i), y(d.opens)]);
    // smooth path through the points (Catmull-Rom → cubic bezier)
    let line = `M ${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
      const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      line += ` C ${c1[0].toFixed(1)} ${c1[1].toFixed(1)}, ${c2[0].toFixed(1)} ${c2[1].toFixed(1)}, ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
    }
    const area = `${line} L ${pts.at(-1)[0].toFixed(1)} ${H - padB} L ${pts[0][0].toFixed(1)} ${H - padB} Z`;

    const ticks = [0, max / 2, max];
    const grid = ticks.map((t) => `
      <line class="gridline" x1="${padL}" y1="${y(t).toFixed(1)}" x2="${W - padR}" y2="${y(t).toFixed(1)}"/>
      <text class="axis" x="${padL - 7}" y="${(y(t) + 3).toFixed(1)}" text-anchor="end">${Math.round(t)}</text>`).join("");

    const every = Math.max(1, Math.round(n / 6));
    const labels = data.map((d, i) => {
      if (i % every !== 0 && i !== n - 1) return "";
      const dt = new Date(d.date + "T12:00:00Z");
      return `<text class="axis" x="${x(i).toFixed(1)}" y="${H - 7}" text-anchor="middle">${dt.toLocaleDateString("en-US", { month: "short", day: "numeric" })}</text>`;
    }).join("");

    const hits = data.map((d, i) => `
      <rect class="hit" x="${(x(i) - (W - padL - padR) / (2 * n)).toFixed(1)}" y="${padT}"
            width="${((W - padL - padR) / n).toFixed(1)}" height="${H - padT - padB}"
            data-i="${i}" data-date="${d.date}" data-n="${d.opens}"></rect>`).join("");

    const last = pts.at(-1);
    $("#chart").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Opens over the last ${n} days">
        <defs>
          <linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#4B4BF7" stop-opacity=".20"/>
            <stop offset="100%" stop-color="#4B4BF7" stop-opacity="0"/>
          </linearGradient>
        </defs>
        ${grid}
        ${labels}
        <path class="area" d="${area}"/>
        <path class="line" d="${line}"/>
        <circle class="dot today" cx="${last[0]}" cy="${last[1]}" r="3.4"/>
        <g class="hits">${hits}</g>
      </svg>
      <div class="chart-tip" id="tip"></div>`;

    const tip = $("#tip");
    $$(".chart .hit").forEach((r) => {
      r.addEventListener("mouseenter", () => {
        const dt = new Date(r.dataset.date + "T12:00:00Z");
        tip.innerHTML = `<b>${r.dataset.n}</b> opens · ${dt.toLocaleDateString("en-US", { month: "short", day: "numeric" })}`;
        tip.style.left = ((Number(r.getAttribute("x")) + Number(r.getAttribute("width")) / 2) / W * 100) + "%";
        tip.style.top = "28%";
        tip.classList.add("on");
      });
      r.addEventListener("mouseleave", () => tip.classList.remove("on"));
    });

    $("#chartSub").textContent = `Last ${state.days} days · all proposals · ${data.reduce((a, b) => a + b.opens, 0)} opens`;
  }

  const DEV_PATH = {
    Desktop: '<rect x="1.8" y="3" width="12.4" height="8" rx="1.4"/><path d="M6 13.2h4M8 11v2.2"/>',
    Mobile: '<rect x="4.8" y="1.8" width="6.4" height="12.4" rx="1.5"/><path d="M7.4 12h1.2"/>',
    Tablet: '<rect x="2.8" y="2" width="10.4" height="12" rx="1.5"/><path d="M7.4 12h1.2"/>',
  };
  const devSvg = (kind, cls = "") =>
    `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3"${cls}>${DEV_PATH[kind] || ""}</svg>`;

  function renderTable() {
    const q = state.query.trim().toLowerCase();
    let rows = state.links.slice();
    if (state.filter) rows = rows.filter((l) => l.status === state.filter);
    if (q) rows = rows.filter((l) => (l.client + " " + l.docTitle).toLowerCase().includes(q));
    rows.sort((a, b) => new Date(b.lastOpen || 0) - new Date(a.lastOpen || 0));

    $("#tableSub").textContent = q
      ? `${rows.length} match${rows.length === 1 ? "" : "es"} for “${state.query}”`
      : `${state.links.length} links · sorted by last activity`;

    $("#rows").innerHTML = rows.map((l) => {
      const open = l.opens > 0;
      const reading = l.status === "reading";
      const status = reading
        ? '<span class="pill live"><span class="dot-live"></span>Reading now</span>'
        : open ? "" : '<span class="pill none">Not opened</span>';
      const last = reading ? "now" : open ? ago(l.lastOpen) : "never";
      return `<tr data-token="${esc(l.token)}">
        <td>
          <div class="pc">
            <span class="pc-ico" data-kind="${esc(l.docKind)}">${esc(KIND_GLYPH[l.docKind] || "D")}</span>
            <span class="pc-txt"><b>${esc(l.client)}</b><span>${esc(l.docTitle)}</span></span>
          </div>
        </td>
        <td class="num">${open ? `<span class="opens-cell"><b>${l.opens}</b><span>×</span></span>` : '<span class="faint">—</span>'}</td>
        <td>${status || `<span class="read">${last}</span>`}</td>
        <td>${open ? `<span class="dev">${devSvg(l.lastDevice)}${esc(l.lastDevice || "")}</span>` : '<span class="faint">—</span>'}</td>
        <td>${open ? `<span class="region"><span class="flag">${FLAG[l.lastCountry] || "🌐"}</span>${esc((l.lastRegion || "Unknown").replace(/, .*/, ""))}</span>` : '<span class="faint">—</span>'}</td>
        <td class="num">${!open ? '<span class="faint">—</span>'
          : l.readTimeLocked ? '<span class="read-lock">PRO</span>'
          : `<span class="read pro">${dur(l.avgDurationMs)}</span>`}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="6" style="padding:22px;text-align:center;color:#9AA1B2;font-size:12px">${
      state.links.length ? "No proposals match that." : "No tracked links yet — press “New tracked link” to send your first one."}</td></tr>`;

    $$("#rows tr[data-token]").forEach((tr) =>
      tr.addEventListener("click", () => openDrawer(tr.dataset.token)));
  }

  function feedItem(e) {
    const map = {
      first_open: { cls: "first", icon: '<path d="M1.6 8s2.4-4.4 6.4-4.4S14.4 8 14.4 8s-2.4 4.4-6.4 4.4S1.6 8 1.6 8Z"/><circle cx="8" cy="8" r="1.7"/>', verb: "opened" },
      open: { cls: "", icon: '<path d="M2 8s2.3-4 6-4 6 4 6 4-2.3 4-6 4-6-4-6-4Z"/><circle cx="8" cy="8" r="1.6"/>', verb: "reopened" },
      reading: { cls: "reading", icon: '<path d="M2.6 3.4h4.2c.7 0 1.2.5 1.2 1.2v8c0-.6-.5-1-1.2-1H2.6zM13.4 3.4H9.2c-.7 0-1.2.5-1.2 1.2v8c0-.6.5-1 1.2-1h4.2z"/>', verb: "read" },
      link_created: { cls: "", icon: '<path d="M6.6 9.4 9.4 6.6M6.2 11.2l-1 1a2 2 0 0 1-2.8-2.8l2-2a2 2 0 0 1 2.8 0M9.8 4.8l1-1a2 2 0 0 1 2.8 2.8l-2 2a2 2 0 0 1-2.8 0"/>', verb: "link created for" },
    };
    const m = map[e.type] || map.open;
    const who = `<b>${esc(e.client)}</b>`;
    let title, meta;
    if (e.type === "link_created") {
      title = `New link for ${who}`;
      meta = `<span>${esc(e.docTitle)}</span>`;
    } else if (e.type === "reading") {
      title = `${who} is reading <b>${esc((e.docTitle || "").replace(/ —.*/, ""))}</b>`;
      meta = `<span>${dur(e.durationMs, true)} in</span>${e.region ? `<span class="sep">·</span><span>${esc(e.region)}</span>` : ""}`;
    } else {
      title = `${who} ${m.verb} <b>${esc((e.docTitle || "").replace(/ —.*/, ""))}</b>`;
      meta = `${e.type === "first_open" ? '<span style="color:#0E8A65;font-weight:600">first open</span><span class="sep">·</span>' : ""}
              ${e.region ? `<span>${esc(e.region)}</span>` : ""}
              ${e.device ? `<span class="sep">·</span><span>${esc(e.device)}</span>` : ""}`;
    }
    return `<li data-id="${esc(e.id)}">
      <span class="f-ico ${m.cls}"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"
        stroke-linecap="round" stroke-linejoin="round">${m.icon}</svg></span>
      <div class="f-txt"><div class="f-title">${title}</div><div class="f-meta">${meta}</div></div>
      <span class="f-time">${ago(e.ts)}</span>
    </li>`;
  }

  function renderFeed() {
    $("#feed").innerHTML = state.events.slice(0, 6).map(feedItem).join("");
  }

  function renderPlaces(regions) {
    const max = Math.max(...regions.map((r) => r.opens), 1);
    $("#places").innerHTML = regions.slice(0, 5).map((r) => {
      const city = (r.label || "Unknown").replace(/, .*/, "");
      return `<li>
        <span class="pl-name"><span class="flag">${FLAG[r.country] || "🌐"}</span>${esc(city)}</span>
        <span class="pl-n">${r.opens}</span>
        <span class="pl-bar"><i style="width:${Math.round((r.opens / max) * 100)}%"></i></span>
      </li>`;
    }).join("");
  }

  /* --------------------------------------------------------------- drawer */

  async function openDrawer(token) {
    let link = state.links.find((l) => l.token === token);
    try {
      const data = await api("/api/links?deep=1");
      const deep = (data.links || []).find((l) => l.token === token);
      if (deep) link = deep;
    } catch (err) { /* keep the shallow record */ }
    if (!link) return;
    state.filter = null;
    state.target = token;

    $("#drawerIco").textContent = KIND_GLYPH[link.docKind] || "D";
    $("#drawerIco").style.background = { notion: "#14161C", pdf: "#D93A32", drive: "#1E9E64" }[link.docKind] || "#2B6CE0";
    $("#drawerTitle").textContent = link.client;
    $("#drawerDoc").textContent = link.docTitle;
    $("#drawerUrl").textContent = link.shortUrl.replace(/^https?:\/\//, "");
    $("#drawerUrl").title = link.shortUrl;

    $("#drawerStats").innerHTML = `
      <div class="ds"><b>${link.opens}</b><span>opens</span></div>
      <div class="ds"><b>${!link.opens ? "—" : link.readTimeLocked ? "PRO"
        : dur(link.avgDurationMs)}</b><span>avg read</span></div>
      <div class="ds"><b>${link.firstOpen ? ago(link.firstOpen) : "—"}</b><span>first open</span></div>`;

    const views = (link.views || []).slice();
    $("#timeline").innerHTML = link.viewsLocked
      ? `<li><span class="tl-dot">🔒</span><div class="tl-txt"><b>Per-view history is a Pro feature</b>
           <span>Pro lists every open with device, region and reading time. Upgrade to unlock it.</span></div></li>`
      : views.length ? views.map((v, i) => `
      <li>
        <span class="tl-dot ${i === 0 && v.live ? "live" : ""}">${devSvg(v.device)}</span>
        <div class="tl-txt">
          <b>${v.device} · ${esc((v.region || "Unknown").replace(/, .*/, ""))}</b>
          <span>${esc(v.browser)} on ${esc(v.os)}${v.durationMs ? " · " + dur(v.durationMs) : ""}</span>
        </div>
        <span class="tl-when">${i === 0 && v.live ? "now" : ago(v.at)}<br>${clockTime(v.at)}</span>
      </li>`).join("")
      : `<li><span class="tl-dot">–</span><div class="tl-txt"><b>Not opened yet</b><span>The link is live and waiting.</span></div></li>`;

    $("#drawer").hidden = false;
    $("#veil").hidden = false;
  }

  function closeDrawer() {
    $("#drawer").hidden = true;
    $("#veil").hidden = true;
  }

  /* ----------------------------------------------------------- live events */

  function bumpKpisOnEvent(ev) {
    if (!state.stats) return;
    if (ev.type === "open" || ev.type === "first_open") {
      state.stats.kpis.opens += 1;
      state.stats.kpis.opensThisWeek += 1;
      const link = state.stats.links.find((l) => l.token === ev.token);
      if (link) {
        if (!link.opens) { state.stats.kpis.openedCount += 1; }
        link.opens += 1;
        link.lastOpen = ev.ts;
        link.lastDevice = ev.device;
        link.lastRegion = ev.region;
        link.lastCountry = ev.country;
        link.status = "reading";
        if (!link.firstOpen) link.firstOpen = ev.ts;
      }
      state.stats.kpis.openRate = state.stats.kpis.openedCount / Math.max(1, state.stats.kpis.tracked);
      renderKpis(state.stats);
      renderTable();
      const tr = document.querySelector(`#rows tr[data-token="${ev.token}"]`);
      if (tr) tr.classList.add("fresh");
    }
  }

  function connect() {
    let es;
    try { es = new EventSource("/api/stream" + (identity.ws ? "?ws=" + encodeURIComponent(identity.ws) : "")); } catch { return; }
    es.onmessage = (msg) => {
      let ev;
      try { ev = JSON.parse(msg.data); } catch { return; }
      if (ev.type === "link_created") return;
      state.events.unshift(ev);
      state.events = state.events.slice(0, 40);
      renderFeed();
      const li = $("#feed li");
      if (li) li.classList.add("new");
      bumpKpisOnEvent(ev);
      if (ev.type === "first_open" || ev.type === "open") {
        toast(`${ev.client} opened your proposal`,
              [ev.region, ev.device].filter(Boolean).join(" · "));
      }
    };
    es.onerror = () => { /* EventSource reconnects by itself */ };
  }

  let toastTimer = null;
  function toast(title, sub) {
    $("#toastT").textContent = title;
    $("#toastS").textContent = sub || "";
    const el = $("#toast");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 5200);
  }

  /* ------------------------------------------------------------ plan panel */

  function renderPlan(cfg) {
    const summary = (cfg && cfg.workspace) || {};
    const plan = summary.plan || (state.stats && state.stats.plan) || "pro";
    const pro = plan !== "free";
    const showcase = plan === "showcase";   // the public demo: unlocked, never billed
    state.plan = pro ? "pro" : "free";
    const price = (cfg && cfg.price) || { monthly: 19 };

    const chip = showcase ? "DEMO" : pro ? "PRO" : "FREE";
    $("#wsPlan").textContent = chip;
    $("#wsPlan").classList.toggle("free", !pro);
    $("#planChip").textContent = chip;

    const used = state.stats && state.stats.limits ? state.stats.limits.used : null;
    const limit = state.stats && state.stats.limits ? state.stats.limits.links : null;
    $("#planSub").textContent = showcase
      ? "Demo workspace · everything unlocked"
      : pro ? "Unlimited tracked links" : `${used} of ${limit} free links used`;

    const feats = [
      [pro ? "Unlimited tracked links" : `${limit} tracked links`, true],
      ["Read time on every open", pro],
      ["Slack & Discord alerts", pro],
      ["Per-view history & CSV", pro],
      ["Your brand on the client page", pro],
    ];
    $("#planFeats").innerHTML = feats.map(([label, on]) =>
      `<li class="${on ? "" : "off"}"><i>${on ? "✓" : "–"}</i><span>${esc(label)}</span></li>`).join("");

    $("#upgradeBtn").hidden = pro;
    $("#upgradeBtn").textContent = `Upgrade — $${price.monthly}/mo`;
    $("#keyBtn").textContent = pro ? "License key" : "Have a key?";

    const sub = summary.subscription;
    const lic = summary.license;
    if (pro && sub && sub.renewsAt) {
      $("#planFine").textContent = `${sub.status || "active"} · renews ` +
        new Date(sub.renewsAt).toLocaleDateString();
    } else if (pro && lic && lic.key) {
      $("#planFine").textContent = `License ${lic.key} · ${summary.seats ? summary.seats.used : 1}` +
        ` of ${summary.seats ? summary.seats.limit : 2} browsers`;
    } else if (pro) {
      $("#planFine").textContent = "Demo workspace · unlimited and never billed";
    } else {
      $("#planFine").textContent = `Pro is $${price.monthly}/mo · one license covers 2 browsers`;
    }
  }

  const CH_ICON = {
    email: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="3.6" width="14" height="10.8" rx="2"/><path d="m2.8 4.8 6.2 4.4 6.2-4.4"/></svg>',
    slack: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="2" width="6" height="6" rx="1.4"/><rect x="10" y="2" width="6" height="6" rx="1.4"/><rect x="2" y="10" width="6" height="6" rx="1.4"/><rect x="10" y="10" width="6" height="6" rx="1.4"/></svg>',
    discord: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M6.2 5.4h5.6c1.4 0 2.2 1 2.4 2.4l.5 4.2-2.4-.9-.7 1.1H6.4l-.7-1.1-2.4.9.5-4.2c.2-1.4 1-2.4 2.4-2.4Z"/><circle cx="7" cy="9" r=".8" fill="currentColor" stroke="none"/><circle cx="11" cy="9" r=".8" fill="currentColor" stroke="none"/></svg>',
    app: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M14 13.5a6.6 6.6 0 1 0-2.4 1.8L16 16l-.8-2.5Z"/></svg>',
  };

  function renderChannels(alerts) {
    state.alerts = alerts;
    const pro = state.plan !== "free";
    const rows = [];
    for (const key of ["email", "slack", "discord"]) {
      const ch = (alerts.channels || {})[key] || {};
      const locked = !!ch.locked;
      const on = ch.enabled && ch.set;
      let target = ch.target || "not set";
      if (key === "email" && !alerts.emailConfigured) target = "email delivery not set up";
      if (locked) target = "Pro feature";
      rows.push(`<li class="${on ? "" : "pending"}${locked ? " locked" : ""}">
        <span class="ch-ico ${key === "email" ? "mail" : key === "app" ? "app" : "slack"}">${CH_ICON[key]}</span>
        <div><b>${key === "email" ? "Email" : key === "slack" ? "Slack" : "Discord"}</b><span>${esc(target)}</span></div>
        ${locked ? '<span class="pro-mini">PRO</span>' : on ? '<i class="tick">✓</i>' : '<i class="tick">·</i>'}</li>`);
    }
    rows.push(`<li><span class="ch-ico app">${CH_ICON.app}</span>
      <div><b>In-app</b><span>This dashboard</span></div><i class="tick">✓</i></li>`);
    $("#chlist").innerHTML = rows.join("");

    const ch = alerts.channels || {};
    $("#slackUrl").placeholder = (ch.slack && ch.slack.target) || "https://hooks.slack.com/services/…";
    $("#discordUrl").placeholder = (ch.discord && ch.discord.target) || "https://discord.com/api/webhooks/…";
    $("#alertEmail").placeholder = (ch.email && ch.email.target) || "you@studio.com";
    const events = alerts.events || [];
    $("#evFirst").checked = events.includes("first_open");
    $("#evOpen").checked = events.includes("open");
    $("#evReading").checked = events.includes("reading");
    $("#alertForm").classList.toggle("locked", !alerts.emailConfigured && !pro && false);
    $("#alertFine").textContent = pro
      ? "Alerts fire within a second of the open."
      : "Email is included on Free; Slack and Discord are Pro.";
  }

  async function saveAlerts() {
    const patch = {
      events: [
        $("#evFirst").checked ? "first_open" : null,
        $("#evOpen").checked ? "open" : null,
        $("#evReading").checked ? "reading" : null,
      ].filter(Boolean),
    };
    const slack = $("#slackUrl").value.trim();
    const discord = $("#discordUrl").value.trim();
    const email = $("#alertEmail").value.trim();
    if (slack) patch.slack = { url: slack, enabled: true };
    if (discord) patch.discord = { url: discord, enabled: true };
    if (email) patch.email = { to: email, enabled: true };
    try {
      const data = await api("/api/alerts", { method: "POST", json: patch });
      renderChannels(data);
      $("#slackUrl").value = "";
      $("#discordUrl").value = "";
      $("#alertEmail").value = "";
      $("#alertFine").textContent = "Saved. Every open now goes where you said.";
      toast("Alert channels saved", "Send a test to be sure it lands.");
    } catch (err) {
      const msg = (err.data && err.data.error) || "Couldn't save that.";
      $("#alertFine").textContent = msg.replace(/_/g, " ");
      toast("Alert channel rejected", msg.replace(/_/g, " "));
    }
  }

  async function testAlerts() {
    try {
      const data = await api("/api/alerts/test", { method: "POST", json: {} });
      const txt = (data.results || []).map((r) =>
        `${r.channel}: ${r.status === "sent" ? "sent" : r.status + " (" + (r.detail || "") + ")"}`).join(" · ");
      $("#alertFine").textContent = txt || "No channel is enabled yet.";
      toast(data.ok ? "Test alert sent" : "Test alert failed", txt.slice(0, 90));
    } catch (err) {
      toast("Couldn't send a test", "Try again in a moment.");
    }
  }

  async function upgrade() {
    // Ask for a workspace before paying, so the subscription has somewhere to land:
    // the demo workspace is a shared showcase and is never billed.
    if (!identity.ws) { identity.ws = newWorkspace(); saveIdentity(); }
    try {
      const data = await api("/api/checkout", { method: "POST", json: { period: "monthly" } });
      if (data.workspace) { identity.ws = data.workspace; saveIdentity(); }
      if (data.url) { window.open(data.url, "_blank", "noopener"); return; }
    } catch (err) {
      const data = err.data || {};
      if (data.workspace) { identity.ws = data.workspace; saveIdentity(); }
      const msg = data.message || "Checkout is not open yet.";
      toast("Checkout isn't open yet", msg);
      $("#keyRow").hidden = false;
      $("#keyInput").focus();
    }
  }

  async function activateKey() {
    const key = $("#keyInput").value.trim().toUpperCase();
    if (!key) { $("#keyInput").focus(); return; }
    if (!identity.ws) { identity.ws = newWorkspace(); saveIdentity(); }
    $("#keyApply").disabled = true;
    try {
      await api("/api/license/activate", { method: "POST", json: { key, workspace: identity.ws } });
      identity.key = key;
      saveIdentity();
      $("#keyRow").hidden = true;
      toast("Pro activated", "This workspace is now unlimited.");
      await load();
    } catch (err) {
      const msg = (err.data && err.data.message) || "That key didn't work.";
      $("#planFine").textContent = msg;
      toast("License not activated", msg);
    } finally {
      $("#keyApply").disabled = false;
    }
  }

  async function exportCsv() {
    const token = state.target || "";
    try {
      const res = await fetch("/api/export.csv" + (token ? "?token=" + encodeURIComponent(token) : ""),
                              { headers: withHeaders() });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast("CSV export is Pro", data.error === "pro_required" ? "Upgrade to export every open." : "Try again.");
        return;
      }
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `docpulse-${token || "all"}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } catch {
      toast("Export failed", "Try again in a moment.");
    }
  }

  /* ----------------------------------------------------------------- boot */

  async function load() {
    const [cfg, stats, events, alerts] = await Promise.all([
      api("/api/config"),
      api("/api/stats"),
      api("/api/events"),
      api("/api/alerts"),
    ]);
    state.cfg = cfg;
    state.stats = stats;
    state.links = stats.links;
    state.events = events.events || [];
    renderKpis(stats);
    renderChart();
    renderTable();
    renderFeed();
    renderPlaces(stats.regions);
    renderPlan(cfg);
    renderChannels(alerts);
  }

  /* ----------------------------------------------------------------- wire */

  $("#range").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-days]");
    if (!b) return;
    state.days = Number(b.dataset.days);
    $$("#range button").forEach((x) => x.classList.toggle("on", x === b));
    renderChart();
  });

  $("#search").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderTable();
  });

  $("#veil").addEventListener("click", closeDrawer);
  $("#drawerX").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeDrawer(); $("#modal").hidden = true; }
  });

  $("#drawerCopy").addEventListener("click", async () => {
    const txt = $("#drawerUrl").textContent;
    try { await navigator.clipboard.writeText("https://" + txt); } catch {}
    $("#drawerCopy").textContent = "Copied";
    setTimeout(() => { $("#drawerCopy").textContent = "Copy"; }, 1600);
  });
  $("#drawerNudge").addEventListener("click", () => {
    toast("Nudge saved as a draft", "Nothing is sent until you copy it out.");
  });
  $("#drawerCsv").addEventListener("click", exportCsv);

  $("#simulate").addEventListener("click", async () => {
    $("#simulate").disabled = true;
    try {
      await api("/api/simulate", { method: "POST", json: {} });
    } catch { toast("DocPulse is not reachable", "Check the connection and try again."); }
    setTimeout(() => { $("#simulate").disabled = false; }, 700);
  });

  $("#newLinkBtn").addEventListener("click", () => {
    $("#modal").hidden = false;
    $("#mOut").hidden = true;
    $("#mUrl").focus();
  });
  $("#modalX").addEventListener("click", () => { $("#modal").hidden = true; });
  $("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") $("#modal").hidden = true; });

  $("#mCreate").addEventListener("click", async () => {
    const url = $("#mUrl").value.trim();
    const client = $("#mClient").value.trim();
    if (!url) { $("#mUrl").focus(); return; }
    $("#mCreate").disabled = true;
    $("#mCreate").textContent = "Creating…";
    try {
      const data = await api("/api/links", {
        method: "POST",
        json: { docUrl: url, client: client || url.replace(/^https?:\/\//, "").slice(0, 40),
                docTitle: client || "Untitled document",
                notify: { email: $("#mAlert").checked, slack: true } },
      });
      $("#mLink").textContent = data.link.shortUrl.replace(/^https?:\/\//, "");
      $("#mOut").hidden = false;
      await load();
      toast("Tracked link created", "Paste it instead of the raw document.");
    } catch (err) {
      if (err.status === 402) {
        toast("Free plan is full", "3 live links. Upgrade or delete one to send more.");
        $("#keyRow").hidden = false;
        await load();
      } else {
        toast("Couldn't create the link", "Check the connection and try again.");
      }
    } finally {
      $("#mCreate").disabled = false;
      $("#mCreate").textContent = "Create tracked link";
    }
  });

  $("#mCopy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText("https://" + $("#mLink").textContent); } catch {}
    $("#mCopy").textContent = "Copied";
    setTimeout(() => { $("#mCopy").textContent = "Copy"; }, 1500);
  });

  // plan + alert channels
  $("#upgradeBtn").addEventListener("click", upgrade);
  $("#keyBtn").addEventListener("click", () => {
    $("#keyRow").hidden = !$("#keyRow").hidden;
    if (!$("#keyRow").hidden) $("#keyInput").focus();
  });
  $("#keyApply").addEventListener("click", activateKey);
  $("#keyInput").addEventListener("keydown", (e) => { if (e.key === "Enter") activateKey(); });
  $("#alertSave").addEventListener("click", saveAlerts);
  $("#alertTest").addEventListener("click", testAlerts);

  // nav items that are anchors only in the demo
  $$('.nav-item[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
    const id = a.getAttribute("href").slice(1);
    const target = document.getElementById(id);
    if (target) {
      e.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      $$(".nav-item").forEach((n) => n.classList.toggle("on", n === a));
    }
  }));

  window.DocPulseDash = { state, load, openDrawer, closeDrawer, identity,
                          render: () => { renderKpis(state.stats); renderTable(); } };

  loadIdentity();
  load()
    .then(connect)
    .catch((err) => {
      console.error("dashboard failed to load", err);
      document.querySelector(".scroll").innerHTML =
        `<div class="card" style="padding:22px;font-size:13px;color:#5F6779">
           Can't reach the DocPulse demo server. Run <code>python3 web/server.py</code> and reload.
         </div>`;
    });
})();
