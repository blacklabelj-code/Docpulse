/* DocPulse — popup logic
 *
 * Runs unchanged in two places:
 *   1. the Chrome extension (chrome.tabs / chrome.storage)
 *   2. the demo bench (web/demo/bench.html), where window.PulseBridge supplies the
 *      tab and a storage stub over localStorage
 * so a screenshot or a test exercises the shipping UI and the real API, not a mock.
 */

(() => {
  "use strict";

  const IS_EXT = !!(globalThis.chrome && chrome.runtime && chrome.runtime.id &&
                    chrome.tabs && chrome.tabs.query);
  const Bridge = globalThis.PulseBridge || null;
  const API_BASE = Bridge ? (Bridge.apiBase || "") : "https://getdocpulse.com";
  const FREE_LINKS = 3;

  const $ = (sel) => document.querySelector(sel);
  const abs = (p) => (API_BASE || location.origin) + p;

  /* ------------------------------------------------------------ document kinds */

  const KINDS = [
    { id: "gdoc",   host: /^docs\.google\.com$/i, path: /\/document\//, label: "Google Docs",   letter: "G" },
    { id: "gslide", host: /^docs\.google\.com$/i, path: /\/presentation\//, label: "Google Slides", letter: "S" },
    { id: "gsheet", host: /^docs\.google\.com$/i, path: /\/spreadsheets\//, label: "Google Sheets", letter: "X" },
    { id: "notion", host: /(^|\.)notion\.(so|site)$/i, label: "Notion", letter: "N" },
    { id: "drive",  host: /^drive\.google\.com$/i, label: "Google Drive", letter: "D" },
    { id: "dropbox", host: /(^|\.)dropbox\.com$/i, label: "Dropbox Paper", letter: "P" },
    { id: "pdf",    pdf: true, label: "PDF", letter: "PDF" },
  ];

  function detect(url) {
    let u;
    try { u = new URL(url); } catch { return null; }
    if (!/^https?:$/.test(u.protocol)) return null;
    const path = u.pathname || "";
    if (/\.pdf$/i.test(path)) {
      const k = KINDS.find((x) => x.pdf);
      return { kind: k.id, label: k.label, letter: k.letter, host: u.host, url: u.href };
    }
    for (const k of KINDS) {
      if (k.pdf) continue;
      if (k.host && k.host.test(u.host) && (!k.path || k.path.test(path))) {
        return { kind: k.id, label: k.label, letter: k.letter, host: u.host, url: u.href };
      }
    }
    return null;
  }

  function cleanTitle(raw) {
    return (raw || "")
      .replace(/\s*[-–—|]\s*(Google Docs|Google Drive|Google Slides|Google Sheets|Notion)\s*$/i, "")
      .replace(/\.pdf$/i, "")
      .trim();
  }

  /* ------------------------------------------------------------------- state */

  const state = {
    plan: "free",
    mine: [],          // tokens created from this popup
    links: [],         // server payloads
    view: null,        // detected document
    link: null,        // the link just created / last one
    sse: null,
    poll: null,
    toastQueue: [],
    toastTimer: null,
    online: false,
    ws: null,          // workspace id — what a license is activated on
    key: null,         // license key, when this browser holds one
    checkout: null,    // {ready, ...} from /api/config
  };

  function newWorkspace() {
    const rnd = () => Math.random().toString(16).slice(2, 8);
    return "ws_" + rnd() + rnd();
  }

  const store = {
    async get() {
      if (IS_EXT) return await chrome.storage.local.get(null);
      try { return JSON.parse(localStorage.getItem("docpulse.popup") || "{}"); } catch { return {}; }
    },
    async set(patch) {
      if (IS_EXT) return await chrome.storage.local.set(patch);
      const all = await store.get();
      localStorage.setItem("docpulse.popup", JSON.stringify({ ...all, ...patch }));
    },
  };

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    // the workspace (and the license, if this browser holds one) go with every
    // call: that is how the server knows which plan to apply and which links
    // belong to you. Outside the extension (the demo bench) no workspace is sent,
    // so the bench keeps running against the public demo workspace.
    if (IS_EXT && state.ws) headers["X-DocPulse-Workspace"] = state.ws;
    if (state.key) headers["X-DocPulse-License"] = state.key;
    const res = await fetch(API_BASE + path, { ...opts, headers });
    let data = null;
    try { data = await res.json(); } catch { /* empty body */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || "HTTP " + res.status);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  async function activeTab() {
    if (IS_EXT) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      return tab ? { url: tab.url || "", title: tab.title || "" } : { url: "", title: "" };
    }
    return Bridge ? Bridge.tab : { url: "", title: "" };
  }

  /* ---------------------------------------------------------------- helpers */

  function timeAgo(isoStr) {
    if (!isoStr) return "—";
    const t = new Date(isoStr).getTime();
    const s = Math.max(0, Math.round((Date.now() - t) / 1000));
    if (s < 45) return "just now";
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + "m ago";
    if (s < 86400) {
      const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
      return m && h < 6 ? h + "h " + m + "m ago" : h + "h ago";
    }
    if (s < 604800) return Math.floor(s / 86400) + "d ago";
    return new Date(isoStr).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  function dur(ms) {
    if (!ms) return "—";
    const s = Math.round(ms / 1000);
    if (s < 60) return s + "s";
    const m = Math.floor(s / 60), r = s % 60;
    return r >= 5 ? m + "m " + r + "s" : m + "m";
  }

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const KIND_GLYPH = { gdoc: "G", gslide: "S", gsheet: "X", notion: "N", pdf: "PDF",
                       drive: "D", dropbox: "P", link: "L" };

  const DEVICE_ICON = {
    Desktop: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3"><rect x="1.6" y="3" width="12.8" height="8.2" rx="1.4"/><path d="M6 13.4h4M8 11.2v2.2"/></svg>',
    Mobile: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3"><rect x="4.6" y="1.6" width="6.8" height="12.8" rx="1.6"/><path d="M7.4 12.2h1.2"/></svg>',
    Tablet: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3"><rect x="2.6" y="2" width="10.8" height="12" rx="1.5"/><path d="M7.4 12.2h1.2"/></svg>',
  };

  /* ------------------------------------------------------------------ render */

  function renderPlan() {
    const pro = state.plan === "pro";
    $("#planChip").textContent = pro ? "Pro plan" : "Free plan";
    $("#planChip").classList.toggle("pro", pro);
    $("#alertProTag").hidden = pro;

    const used = state.mine.length;
    const fill = $("#quotaFill");
    const pct = pro ? 100 : Math.min(100, (used / FREE_LINKS) * 100);
    fill.style.width = pct + "%";
    $(".quota-bar").classList.toggle("full", !pro && used >= FREE_LINKS);
    $("#quotaTxt").innerHTML = pro
      ? "<b>Unlimited</b> tracked links"
      : `<b>${used}</b> of ${FREE_LINKS} free links used`;

    document.querySelectorAll(".ch").forEach((ch) => {
      ch.classList.toggle("locked", !pro && ch.dataset.ch === "slack");
      ch.title = !pro && ch.dataset.ch === "slack" ? "Slack alerts are a Pro feature" : "";
    });

    const gate = !pro && used >= FREE_LINKS;
    $("#gate").hidden = !gate || $("#secDoc").hidden;
    $("#createBtn").hidden = gate && !$("#secDoc").hidden;
    $("#secOther").querySelector(".btn.primary").hidden = gate && !$("#secOther").hidden;
  }

  function currentDocLink() {
    if (!state.view) return null;
    return state.links.find((l) => l.docUrl === state.view.url && state.mine.includes(l.token)) || null;
  }

  function renderDoc() {
    const v = state.view;
    if (!v) return;
    $("#docIcon").textContent = v.letter;
    $("#docIcon").dataset.kind = v.kind;
    $("#docTitle").textContent = v.title || "Untitled document";
    $("#docHost").textContent = v.host;
    $("#docKind").textContent = v.label;
    const tracked = currentDocLink();
    const st = $("#docState");
    st.textContent = tracked ? "Tracked" : "Not tracked";
    st.classList.toggle("on", !!tracked);
    $("#createLabel").textContent = tracked ? "Copy tracked link" : "Create tracked link";
  }

  function renderLinkout() {
    const l = state.link && state.links.find((x) => x.token === state.link) ;
    if (!l) { $("#linkout").hidden = true; return; }
    $("#linkout").hidden = false;
    const pretty = l.shortUrl.replace(/^https?:\/\//, "");
    $("#linkText").textContent = pretty;
    $("#linkText").title = l.shortUrl;
    $("#linkoutNew").hidden = Date.now() - new Date(l.createdAt).getTime() > 120000;
    $("#linkHint").textContent = state.plan === "pro"
      ? "Send it instead of the raw doc. Slack + email fire on the first open."
      : "Send it instead of the raw doc. Every open lands below.";
  }

  function renderActivity() {
    const list = $("#actList");
    const mineLinks = state.mine
      .map((t) => state.links.find((l) => l.token === t))
      .filter(Boolean);

    const reading = mineLinks.filter((l) => l.status === "reading").length;
    $("#actCount").textContent = String(mineLinks.filter((l) => l.opens > 0).length);
    $("#liveChip").classList.toggle("off", !state.online);
    $("#liveChip").querySelector("span").textContent = state.online
      ? (reading ? "Reading now" : "Live") : "Offline";

    if (!mineLinks.length) {
      list.innerHTML = "";
      $("#actEmpty").hidden = false;
      $("#actEmpty").querySelector("b").textContent = state.online ? "No opens yet" : "Can't reach DocPulse";
      $("#actEmpty").querySelector("span").textContent = state.online
        ? "Links you create show up here the second a client reads them."
        : "Start the demo server (python3 web/server.py) and reopen this popup.";
      return;
    }
    $("#actEmpty").hidden = true;

    mineLinks.sort((a, b) => {
      if (!!a.opens !== !!b.opens) return a.opens ? -1 : 1;
      return new Date(b.lastOpen || b.createdAt) - new Date(a.lastOpen || a.createdAt);
    });

    list.innerHTML = mineLinks.slice(0, 6).map((l) => {
      const isReading = l.status === "reading";
      const sub = l.opens
        ? `<span class="dev">${DEVICE_ICON[l.lastDevice] || ""}</span><span>${esc(l.lastRegion || "Unknown")}</span>`
        : `<span>${esc(l.kindLabel)}</span><span class="sep">·</span><span>not opened yet</span>`;
      const count = l.opens
        ? `<span class="act-opens${isReading ? " hot" : ""}">${isReading ? '<i class="pip"></i>' : ""}<b>${l.opens}×</b></span>`
        : "";
      const durChip = state.plan === "pro" && l.avgDurationMs > 0
        ? `<span class="act-dur">${dur(l.avgDurationMs)}</span>` : "";
      const when = l.opens
        ? `<span class="act-time">${isReading ? "reading now" : timeAgo(l.lastOpen)}</span>`
        : `<span class="act-time">${timeAgo(l.createdAt)}</span>`;
      return `<li class="act-row" data-token="${l.token}">
        <span class="act-ico" data-kind="${l.docKind}">${esc(KIND_GLYPH[l.docKind] || "D")}</span>
        <div class="act-txt">
          <div class="act-client">${esc(l.client)}</div>
          <div class="act-sub">${sub}</div>
        </div>
        <div class="act-meta">
          <span class="act-top">${count}${durChip}</span>
          ${when}
        </div>
      </li>`;
    }).join("");
  }

  function renderAll() {
    renderPlan();
    renderDoc();
    renderLinkout();
    renderActivity();
  }

  /* ----------------------------------------------------------------- actions */

  function toast(title, sub, tone) {
    state.toastQueue.push({ title, sub, tone });
    if (!state.toastTimer) nextToast();
  }

  function nextToast() {
    const t = state.toastQueue.shift();
    if (!t) { state.toastTimer = null; return; }
    const el = $("#toast");
    $("#toastTitle").textContent = t.title;
    $("#toastSub").textContent = t.sub;
    el.hidden = false;
    el.classList.remove("out");
    state.toastTimer = setTimeout(() => {
      el.classList.add("out");
      setTimeout(() => {
        el.hidden = true;
        state.toastTimer = null;
        nextToast();
      }, 240);
    }, 5200);
  }

  async function copyLink() {
    const l = state.links.find((x) => x.token === state.link);
    if (!l) return;
    // The extension copies the product link; the demo bench has no public short
    // domain, so it copies the working local /r/ URL instead.
    const value = IS_EXT ? l.shortUrl : abs(l.url);
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = value;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    const btn = $("#copyBtn");
    btn.classList.add("done");
    $("#copyLabel").textContent = "Copied";
    setTimeout(() => {
      btn.classList.remove("done");
      $("#copyLabel").textContent = "Copy";
    }, 1900);
  }

  async function createLink({ docUrl, docTitle, client, docKind } = {}) {
    if (state.plan === "free" && state.mine.length >= FREE_LINKS) {
      openSheet();
      return null;
    }
    const btn = docUrl ? $("#pasteCreateBtn") : $("#createBtn");
    const label = btn.querySelector("span") || btn;
    const old = label.textContent;
    btn.disabled = true;
    if (label !== btn) label.textContent = "Creating link…";

    try {
      const payload = {
        docUrl: docUrl || (state.view && state.view.url),
        docTitle: docTitle || (state.view && state.view.title),
        docKind: docKind || (state.view && state.view.kind),
        client: (client || "").trim() || (state.view && state.view.title) || "Untitled client",
        notify: { email: $("#alerts").checked, slack: state.plan === "pro" },
      };
      const data = await api("/api/links", { method: "POST", body: JSON.stringify(payload) });
      state.mine.unshift(data.link.token);
      state.link = data.link.token;
      await store.set({ mine: state.mine, lastLink: state.link });
      await refreshLinks();
      state.online = true;
      return data.link;
    } catch (err) {
      if (err && err.status === 402 && err.data && err.data.error === "free_limit_reached") {
        state.online = true;
        toast("Free plan is full", "3 live links. Upgrade or archive one to send more.", "error");
        openSheet();
        return null;
      }
      state.online = false;
      toast("Couldn't create the link", "Is the DocPulse demo server running on :8787?", "error");
      renderActivity();
      return null;
    } finally {
      btn.disabled = false;
      if (label !== btn) label.textContent = old;
    }
  }

  async function refreshLinks() {
    try {
      const data = await api("/api/links");
      state.links = data.links || [];
      state.online = true;
    } catch {
      state.online = false;
    }
    renderAll();
  }

  /* -------------------------------------------------------------------- live */

  function connect() {
    if (state.sse) { state.sse.close(); state.sse = null; }
    if (typeof EventSource === "undefined") return startPolling();
    const feed = abs("/api/stream") + (IS_EXT && state.ws ? "?ws=" + encodeURIComponent(state.ws) : "");
    let es;
    try { es = new EventSource(feed); } catch { return startPolling(); }
    state.sse = es;
    es.onopen = () => { state.online = true; renderActivity(); };
    es.onerror = () => {
      state.online = false;
      renderActivity();
      // EventSource retries on its own; if the server is simply gone, fall back.
      if (es.readyState === 2) startPolling();
    };
    es.onmessage = (msg) => {
      let ev;
      try { ev = JSON.parse(msg.data); } catch { return; }
      if (ev.type !== "open" && ev.type !== "first_open" && ev.type !== "reading") return;
      if (!state.mine.includes(ev.token)) return;
      state.online = true;
      const link = state.links.find((l) => l.token === ev.token);
      const who = link ? link.client : ev.client;
      if (ev.type === "reading") {
        toast(`${who} is reading now`, `${dur(ev.durationMs)} in · ${ev.region || "somewhere"}`);
      } else {
        toast(`${who} opened your proposal`,
              `just now${ev.region ? " · " + ev.region : ""}${ev.device ? " · " + ev.device : ""}`);
      }
      if (IS_EXT) chrome.runtime.sendMessage({ type: "docpulse:open", event: ev }).catch(() => {});
      refreshLinks();
      const row = document.querySelector(`.act-row[data-token="${ev.token}"]`);
      if (row) row.classList.add("fresh");
    };
  }

  function startPolling() {
    if (state.poll) return;
    state.poll = setInterval(() => refreshLinks(), 6000);
  }

  /* ------------------------------------------------------------------- sheet */

  function openSheet() { $("#sheet").hidden = false; }
  function closeSheet() { $("#sheet").hidden = true; }

  function setPlan(plan) {
    state.plan = plan === "pro" ? "pro" : "free";
    store.set({ plan: state.plan });
    renderAll();
  }

  /* --------------------------------------------------------------- billing */

  async function startCheckout(period) {
    try {
      const data = await api("/api/checkout", {
        method: "POST",
        body: JSON.stringify({ period: period || "monthly" }),
      });
      if (data && data.url) {
        if (IS_EXT && chrome.tabs && chrome.tabs.create) chrome.tabs.create({ url: data.url });
        else window.open(data.url, "_blank", "noopener");
        closeSheet();
        return;
      }
    } catch (err) {
      const why = (err && err.data && err.data.message) ||
        "Checkout is not connected yet.";
      toast("Checkout isn't open yet", why, "error");
      openKeyRow();
      return;
    }
    openKeyRow();
  }

  function openKeyRow() {
    openSheet();
    $("#keyRow").hidden = false;
    setTimeout(() => $("#keyInput").focus(), 60);
  }

  async function activateKey() {
    const key = ($("#keyInput").value || "").trim().toUpperCase();
    if (!key) { $("#keyInput").focus(); return; }
    const btn = $("#keyApply");
    btn.disabled = true;
    btn.textContent = "Checking…";
    try {
      if (!state.ws) {
        state.ws = newWorkspace();
        await store.set({ ws: state.ws });
      }
      const data = await api("/api/license/activate", {
        method: "POST",
        body: JSON.stringify({ key, workspace: state.ws }),
      });
      state.key = key;
      await store.set({ key });
      state.plan = data.plan === "free" ? "free" : "pro";
      await store.set({ plan: state.plan });
      renderAll();
      $("#sheetFine").textContent = data.subscription && data.subscription.renewsAt
        ? "Pro · renews " + new Date(data.subscription.renewsAt).toLocaleDateString()
        : "Pro · license active on this browser";
      toast("Pro activated", "Unlimited links, read time and Slack alerts are on.", "ok");
      closeSheet();
    } catch (err) {
      const msg = (err && err.data && err.data.message) || "That key didn't work.";
      toast("License not activated", msg, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Activate";
    }
  }

  /* -------------------------------------------------------------------- boot */

  async function boot() {
    if (Bridge && Bridge.ready) { try { await Bridge.ready; } catch { /* offline bench */ } }
    const saved = await store.get();
    state.plan = saved.plan === "pro" ? "pro" : "free";
    state.ws = saved.ws || null;
    state.key = saved.key || null;
    if (!state.ws && IS_EXT) {
      state.ws = newWorkspace();
      await store.set({ ws: state.ws });
    }
    state.mine = Array.isArray(saved.mine) ? saved.mine : (Bridge && Bridge.mine) || [];
    state.link = saved.lastLink || null;

    const tab = await activeTab();
    const det = detect(tab.url);
    if (det) {
      state.view = { ...det, title: cleanTitle(tab.title) || det.label };
      $("#secDoc").hidden = false;
      $("#secOther").hidden = true;
      const guess = cleanTitle(tab.title).split(/\s+[—–|]\s+|\s+-\s+/)[0];
      $("#client").value = guess && guess.length <= 46 ? guess : "";
      $("#client").placeholder = "e.g. " + (guess ? guess + " — Q1 Proposal" : "Acme Corp — Q1 Proposal");
    } else {
      state.view = null;
      $("#secDoc").hidden = true;
      $("#secOther").hidden = false;
      $("#pasteClient").value = state.mine.length ? "" : "";
      if (tab.url && /^https?:/.test(tab.url)) $("#pasteUrl").value = tab.url;
    }
    $("#secLoading").hidden = true;

    await refreshLinks();
    if (IS_EXT) {
      // the server is the authority on the plan: a license activated here (or a
      // subscription that lapsed) shows up the next time the popup opens
      try {
        const lic = await api("/api/license");
        state.plan = lic.plan === "free" ? "free" : "pro";
        await store.set({ plan: state.plan });
        if (lic.subscription && lic.subscription.renewsAt) {
          $("#sheetFine").textContent = "Pro · renews " +
            new Date(lic.subscription.renewsAt).toLocaleDateString();
        }
      } catch { /* offline: keep the cached plan */ }
      try {
        const cfg = await api("/api/config");
        state.checkout = cfg.checkout;
      } catch { /* ignore */ }
    }
    renderAll();
    connect();
    startPolling(); // keeps counts honest if SSE is blocked by a proxy
  }

  /* ------------------------------------------------------------------- wire */

  $("#createBtn").addEventListener("click", async () => {
    const existing = currentDocLink();
    if (existing) {
      state.link = existing.token;
      await store.set({ lastLink: state.link });
      renderLinkout();
      await copyLink();
      toast("Link copied", "Paste it in place of the raw doc URL.", "ok");
      return;
    }
    const link = await createLink({ client: $("#client").value });
    if (link) renderDoc();
  });

  $("#pasteCreateBtn").addEventListener("click", async () => {
    const url = $("#pasteUrl").value.trim();
    if (!url) { $("#pasteUrl").focus(); return; }
    const det = detect(url) || { kind: "link", label: "Web link", host: "" };
    const link = await createLink({
      docUrl: det.url || (url.startsWith("http") ? url : "https://" + url),
      docTitle: cleanTitle($("#pasteClient").value) || det.label,
      docKind: det.kind,
      client: $("#pasteClient").value,
    });
    if (link) toast("Tracked link ready", "Copy it and send it in place of the raw link.", "ok");
  });

  $("#copyBtn").addEventListener("click", copyLink);

  $("#previewBtn").addEventListener("click", () => {
    const l = state.links.find((x) => x.token === state.link);
    if (!l) return;
    window.open(abs(l.url + "?local=1"), "_blank");
  });

  $("#dashLink").addEventListener("click", (e) => {
    e.preventDefault();
    window.open(abs("/app"), "_blank");
  });

  $("#alerts").addEventListener("change", () => {
    if (state.plan !== "pro" && $("#alerts").checked) {
      toast("Email alerts on", "Slack delivery is part of Pro.", "ok");
    }
  });

  $("#planBtn").addEventListener("click", openSheet);
  $("#planChip").addEventListener("click", openSheet);
  $("#gateBtn").addEventListener("click", openSheet);
  $("#sheetClose").addEventListener("click", closeSheet);
  $("#stayFree").addEventListener("click", closeSheet);
  $("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });
  $("#buyBtn").addEventListener("click", () => startCheckout("monthly"));
  $("#keyBtn").addEventListener("click", openKeyRow);
  $("#keyApply").addEventListener("click", activateKey);
  $("#keyInput").addEventListener("keydown", (e) => { if (e.key === "Enter") activateKey(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

  // test / review hook
  globalThis.DocPulseUI = {
    state,
    setPlan,
    createLink,
    refresh: refreshLinks,
    render: renderAll,
    copy: copyLink,
    detect,
    openSheet,
    activateKey,
    checkout: startCheckout,
  };

  boot().catch((err) => {
    $("#secLoading").hidden = true;
    $("#secOther").hidden = false;
    console.error("DocPulse popup failed to boot", err);
  });
})();
