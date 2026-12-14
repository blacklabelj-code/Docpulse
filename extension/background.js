/* DocPulse — service worker
 *
 * The popup is where the work happens; the worker keeps the toolbar badge honest:
 * a count of opens the user hasn't looked at yet. Manifest V3 workers are shut down
 * when idle, so this is best-effort by design — a production build would move the
 * watch into `chrome.alarms` (a permission this primer deliberately doesn't ask for)
 * and fire `chrome.notifications` from there.
 */

const API = "https://docpulse-usom.onrender.com";
const BRAND = "#4B4BF7";

async function unread() {
  const { unread } = await chrome.storage.local.get({ unread: 0 });
  return unread;
}

async function paint(n) {
  await chrome.action.setBadgeBackgroundColor({ color: BRAND });
  if (chrome.action.setBadgeTextColor) {
    await chrome.action.setBadgeTextColor({ color: "#FFFFFF" });
  }
  await chrome.action.setBadgeText({ text: n > 0 ? (n > 9 ? "9+" : String(n)) : "" });
}

async function bump() {
  const n = (await unread()) + 1;
  await chrome.storage.local.set({ unread: n });
  await paint(n);
}

chrome.runtime.onInstalled.addListener(async () => {
  const { plan } = await chrome.storage.local.get({ plan: "free" });
  if (!plan) await chrome.storage.local.set({ plan: "free" });
  await paint(await unread());
});

chrome.runtime.onStartup.addListener(async () => paint(await unread()));

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.type === "docpulse:open") {
    bump().then(() => sendResponse({ ok: true }));
    return true; // async response
  }
  if (msg && msg.type === "docpulse:seen") {
    chrome.storage.local.set({ unread: 0 }).then(() => paint(0));
    sendResponse({ ok: true });
    return false;
  }
  return false;
});

/* While this worker happens to be alive, watch the feed so the badge ticks up even
   with the popup closed. Dies with the worker; the popup's own stream takes over. */
let watching = false;
async function watch(ticks = 90) {
  if (watching) return;
  watching = true;
  let since = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
  for (let i = 0; i < ticks; i++) {
    try {
      const { mine = [] } = await chrome.storage.local.get({ mine: [] });
      const res = await fetch(`${API}/api/events?since=${encodeURIComponent(since)}`);
      if (res.ok && mine.length) {
        const data = await res.json();
        const fresh = (data.events || []).filter(
          (e) => mine.includes(e.token) && (e.type === "first_open" || e.type === "open")
        );
        since = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
        if (fresh.length) {
          const n = (await unread()) + fresh.length;
          await chrome.storage.local.set({ unread: n });
          await paint(n);
        }
      }
    } catch {
      /* server not running — try again next tick */
    }
    await new Promise((r) => setTimeout(r, 20000));
  }
  watching = false;
}

chrome.runtime.onInstalled.addListener(() => { watch(); });
chrome.runtime.onStartup.addListener(() => { watch(); });
