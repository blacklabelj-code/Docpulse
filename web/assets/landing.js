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
        toast("Prototype build", "No account was created — open the dashboard to try it.");
        form.reset();
      }, 700);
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
