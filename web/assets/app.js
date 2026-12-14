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

  const state = { stats: null, links: [], events: [], days: 14, query: "", filter: null };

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
        <td class="num">${open ? `<span class="read pro">${dur(l.avgDurationMs)}</span>` : '<span class="faint">—</span>'}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="6" style="padding:22px;text-align:center;color:#9AA1B2;font-size:12px">No proposals match that.</td></tr>`;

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
      const data = await (await fetch("/api/links?deep=1")).json();
      const deep = (data.links || []).find((l) => l.token === token);
      if (deep) link = deep;
    } catch { /* keep the shallow record */ }
    if (!link) return;
    state.filter = null;

    $("#drawerIco").textContent = KIND_GLYPH[link.docKind] || "D";
    $("#drawerIco").style.background = { notion: "#14161C", pdf: "#D93A32", drive: "#1E9E64" }[link.docKind] || "#2B6CE0";
    $("#drawerTitle").textContent = link.client;
    $("#drawerDoc").textContent = link.docTitle;
    $("#drawerUrl").textContent = link.shortUrl.replace(/^https?:\/\//, "");
    $("#drawerUrl").title = link.shortUrl;

    $("#drawerStats").innerHTML = `
      <div class="ds"><b>${link.opens}</b><span>opens</span></div>
      <div class="ds"><b>${link.opens ? dur(link.avgDurationMs) : "—"}</b><span>avg read</span></div>
      <div class="ds"><b>${link.firstOpen ? ago(link.firstOpen) : "—"}</b><span>first open</span></div>`;

    const views = (link.views || []).slice();
    $("#timeline").innerHTML = views.length ? views.map((v, i) => `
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
    try { es = new EventSource("/api/stream"); } catch { return; }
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

  /* ----------------------------------------------------------------- boot */

  async function load() {
    const [stats, events] = await Promise.all([
      fetch("/api/stats").then((r) => r.json()),
      fetch("/api/events").then((r) => r.json()),
    ]);
    state.stats = stats;
    state.links = stats.links;
    state.events = events.events || [];
    renderKpis(stats);
    renderChart();
    renderTable();
    renderFeed();
    renderPlaces(stats.regions);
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
    toast("Nudge draft saved", "Prototype build — nothing was sent.");
  });

  $("#simulate").addEventListener("click", async () => {
    $("#simulate").disabled = true;
    try {
      await fetch("/api/simulate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    } catch { toast("Demo server not reachable", "Start it with python3 web/server.py"); }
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
      const res = await fetch("/api/links", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ docUrl: url, client: client || url.replace(/^https?:\/\//, "").slice(0, 40),
                               docTitle: client || "Untitled document",
                               notify: { email: $("#mAlert").checked, slack: true } }),
      });
      const data = await res.json();
      $("#mLink").textContent = data.link.shortUrl.replace(/^https?:\/\//, "");
      $("#mOut").hidden = false;
      await load();
      toast("Tracked link created", "Paste it instead of the raw document.");
    } catch {
      toast("Couldn't create the link", "Is the demo server running?");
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

  window.DocPulseDash = { state, load, openDrawer, closeDrawer, render: () => { renderKpis(state.stats); renderTable(); } };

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
