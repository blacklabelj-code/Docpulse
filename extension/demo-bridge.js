/* demo bench only — this file is inert inside the extension.
   It gives the real popup a tab to look at and a storage stub, so the shipping UI
   can be demoed and screenshotted outside Chrome's toolbar. */

(() => {
  "use strict";
  const demo = new URLSearchParams(location.search).has("demo");
  if (!demo) return;

  const tab = {
    url: "https://docs.google.com/document/d/1AcmeQ1BrandRefresh2027/edit",
    title: "Acme Corp — Q1 Proposal - Google Docs",
  };

  const READY = (() => {
    // Pick one proposal that already has opens so the bench shows a lived-in account,
    // and leave `lastLink` empty: the popup should start on "create", not on a link.
    const key = "docpulse.popup";
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(key) || "{}"); } catch { saved = {}; }
    if (Array.isArray(saved.mine) && saved.mine.length) return Promise.resolve();
    return fetch("/api/links")
      .then((r) => r.json())
      .then((data) => {
        const mine = data.links
          .filter((l) => l.opens > 0 && l.client !== "Acme Corp")
          .sort((a, b) => new Date(b.lastOpen) - new Date(a.lastOpen))
          .slice(0, 1)
          .map((l) => l.token);
        localStorage.setItem(key, JSON.stringify({
          plan: saved.plan || "free", mine, lastLink: null,
        }));
      })
      .catch(() => { /* server down: the offline state is worth seeing too */ });
  })();

  globalThis.PulseBridge = { tab, apiBase: "", ready: READY };
})();
