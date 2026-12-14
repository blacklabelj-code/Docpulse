/* DocPulse — bench behaviour: size the popup to its content, toggle it from the
   toolbar icon, and keep the doc frame from scrolling independently of the window. */

(() => {
  "use strict";
  const host = document.getElementById("popupHost");
  const frame = document.getElementById("popupFrame");
  const extBtn = document.querySelector(".ext-btn");

  function fit() {
    try {
      const doc = frame.contentDocument;
      if (!doc || !doc.body) return;
      const h = Math.min(600, Math.max(300, doc.body.scrollHeight + 2));
      frame.style.height = h + "px";
      host.style.height = h + "px";
    } catch {
      /* not same-origin yet */
    }
  }

  frame.addEventListener("load", () => {
    fit();
    const doc = frame.contentDocument;
    if (doc) {
      new MutationObserver(fit).observe(doc.body, {
        childList: true, subtree: true, attributes: true, characterData: true,
      });
    }
    setTimeout(fit, 400);
    setTimeout(fit, 1200);
  });

  extBtn.addEventListener("click", () => {
    host.classList.toggle("hidden");
    extBtn.classList.toggle("active", !host.classList.contains("hidden"));
  });

  // keep the stage comfortable on shorter windows
  const vh = Math.max(520, window.innerHeight - 300);
  document.querySelector(".viewport").style.height = vh + "px";
})();
