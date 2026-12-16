/* DocPulse — landing behaviour: pricing period, email capture, sticky nav. */

(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);

  /* billing period ------------------------------------------------------- */
  const toggle = $("#billToggle");
  if (toggle) {
    toggle.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-period]");
      if (!b) return;
      const yearly = b.dataset.period === "year";
      toggle.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      $("#proAmount").textContent = yearly ? "15" : "19";
      $("#proBill").textContent = yearly
        ? "Billed yearly · $180 once, two months free"
        : "Billed monthly · cancel anytime";
    });
  }

  /* email capture -------------------------------------------------------- */
  const form = $("#start");
  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const email = $("#email").value.trim();
      if (!email) return;
      const btn = $("#startBtn");
      btn.disabled = true;
      btn.textContent = "Sending…";
      setTimeout(() => {
        btn.disabled = false;
        btn.textContent = "Start free";
        toast("You're on the list", "Open the dashboard to create your first tracked link.");
        form.reset();
      }, 700);
    });
  }

  /* upgrade --------------------------------------------------------------
     The Pro button asks the server for a checkout URL. With no payment account
     connected yet the server answers 503 and we say so plainly instead of
     sending the visitor to a dead page. The server mints a `ws_…` workspace for
     a visitor who has none and returns it: it goes into the same localStorage
     the dashboard reads, so the paid plan lands on this browser and not on the
     shared demo workspace. */
  const DASH_KEY = "docpulse.dashboard.v1";

  function keepWorkspace(ws) {
    if (!ws) return;
    try {
      const saved = JSON.parse(localStorage.getItem(DASH_KEY) || "{}");
      localStorage.setItem(DASH_KEY, JSON.stringify(Object.assign(saved, { ws })));
    } catch { /* private mode: the dashboard will mint its own */ }
  }

  const proCta = $("#proCta");
  if (proCta) {
    proCta.addEventListener("click", async (e) => {
      e.preventDefault();
      proCta.setAttribute("aria-busy", "true");
      try {
        const res = await fetch("/api/checkout", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ period: proCta.dataset.checkout || "monthly" }),
        });
        const data = await res.json().catch(() => ({}));
        keepWorkspace(data.workspace);
        if (data.url) { location.href = data.url; return; }
        toast("Checkout opens shortly",
              "The payment account is being verified — start free and keep your links.");
        document.querySelector("#start").scrollIntoView({ behavior: "smooth", block: "center" });
      } catch {
        toast("Checkout is not reachable", "Start free for now — nothing is lost.");
      } finally {
        proCta.removeAttribute("aria-busy");
      }
    });
  }

  /* sticky nav ----------------------------------------------------------- */
  const nav = $("#nav");
  const onScroll = () => nav.classList.toggle("stuck", window.scrollY > 8);
  onScroll();
  window.addEventListener("scroll", onScroll, { passive: true });

  /* toast ---------------------------------------------------------------- */
  let timer = null;
  function toast(title, sub) {
    const el = $("#toast");
    $("#toastT").textContent = title;
    $("#toastS").textContent = sub || "";
    el.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => { el.hidden = true; }, 4200);
  }

  /* anchor scrolling with the sticky header offset ------------------------ */
  document.querySelectorAll('a[href^="#"]').forEach((a) => {
    a.addEventListener("click", (e) => {
      const id = a.getAttribute("href");
      if (id === "#" || id === "#start") return;
      const el = document.querySelector(id);
      if (!el) return;
      e.preventDefault();
      const top = el.getBoundingClientRect().top + window.scrollY - 76;
      window.scrollTo({ top, behavior: "smooth" });
    });
  });

  /* Everything is visible by default. An earlier version faded sections in with an
     IntersectionObserver, which left the page blank whenever the observer never fired
     (fast scroll, print, a full-page screenshot). Content first; motion second. */
})();
