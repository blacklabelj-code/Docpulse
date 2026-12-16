# DocPulse

**Know the moment your proposal gets opened.** A Chrome extension plus a lightweight
backend that turns a Google Doc, Notion page or PDF into a *tracked* link — so a freelancer
or a small studio sees who opened the proposal, when, from where, for how long, and gets an
instant alert. A $19/mo B2B micro-SaaS with no Google OAuth review, no client login, and no
new document editor.

> **한국어 요약** — 구글 문서·노션·PDF 링크를 **추적 링크**로 감싸서, 고객이 언제·몇 번·
> 어디서·얼마나 오래 열어봤는지 알려주는 B2B 마이크로 SaaS 프로토타입입니다.
> 크롬 확장(Manifest V3, `activeTab`+`storage`만 요청)에서 문서 탭을 인식해 고객 라벨을 붙이고
> 한 번의 클릭으로 링크를 만들어 복사합니다. 열람은 **실시간(SSE)** 으로 팝업과 대시보드에
> 도착하고, 무료는 링크 3개까지·Pro($19/월)는 무제한 + 읽은 시간 + Slack/메일 알림입니다.
> 백엔드는 외부 패키지 없는 파이썬 데모 서버라 `python3 web/server.py` 한 줄로 랜딩·대시보드·
> 추적 링크·API가 모두 뜨습니다. **결제·구독·알림은 실제로 동작합니다** — Creem(한국 정산 가능한 MoR) 웹훅으로
> Pro가 켜지고, 링크가 열리면 Slack/Discord/메일이 즉시 발송됩니다(발송 로그 포함). 결제 계정만 아직 없어서
> `CHECKOUT_URL_PRO`가 비어 있으면 "곧 열립니다"로 안전하게 안내합니다. 연결 절차·수수료·심사 요건은
> [`PAYMENTS.md`](PAYMENTS.md)에 정리했고, `tools/test_billing.py` 69개 + `tools/verify.py` 82개 항목을
> 실제로 통과했습니다.

---

## What's in the box

```
projects/track2-docpulse/
├── extension/                  ← load this folder in Chrome
│   ├── manifest.json           MV3 · permissions: activeTab + storage
│   ├── popup.html/.css/.js     the 400px popup: detect → label → link → live opens
│   ├── background.js           service worker: toolbar badge for unread opens
│   ├── demo-bridge.js          inert inside Chrome; supplies tab+storage in the demo bench
│   └── icons/                  icon.svg + 16/32/48/128/512 png
├── web/
│   ├── server.py               backend + static server (stdlib only, no pip install)
│   ├── billing.py              subscriptions, license keys, Creem / Paddle / Lemon Squeezy webhooks
│   ├── notify.py               Slack / Discord / email delivery, delivery log, SSRF guard
│   ├── index.html              landing page (hero, how it works, features, pricing, FAQ)
│   ├── app.html                Proposal Analytics dashboard
│   ├── doc.html                the proposal document a client lands on (tracks its own reading)
│   ├── assets/                 base.css · landing.css · app.css · app.js · landing.js · icons
│   └── demo/
│       ├── bench.html          browser window + Google Docs view + the real popup on top
│       ├── docs-view.html      the fake Google Docs editor the bench runs against
│       └── bench.css/.js       chrome, stage, popup sizing
├── previews/                   screenshots 01–08
├── dist/docpulse-store.zip     Chrome Web Store upload (extension/ only)
├── store/                      cws-submission.md · privacy-policy.en.md/.html
│                               terms.html · refund-policy.html (served at /terms, /refunds — the account review needs both)
│   └── assets/                 screenshot-1..3-1280x800.png · promo-small-440x280.png
└── tools/                      verify.py · test_billing.py · preview.py · make_icons.py
                                fonts.conf · build_dist.py · store_check.py · store_assets.py
                                point_at_api.py · safety_scan.py · PAYMENTS.md → ../PAYMENTS.md
```

## Try it

**1 — the server (dashboard, landing, tracked links)**

```bash
cd projects/track2-docpulse
python3 web/server.py            # http://127.0.0.1:8787
```

| URL | What it is |
|---|---|
| `/` | the landing page · $19/mo pricing · “See the live dashboard” |
| `/app` | the Proposal Analytics dashboard (seeded with a studio's 24 proposals, 81 opens) |
| `/demo/` | browser window + Google Doc + the real extension popup, running on the live API |
| `/r/<token>` | a tracked link — what you send to a client |
| `/doc` | the proposal document (the client-side stand-in, reports its own reading time) |

**2 — the extension**

1. Open `chrome://extensions`, turn on **Developer mode**.
2. **Load unpacked** → pick `projects/track2-docpulse/extension`.
3. Open a Google Doc / Notion page / PDF, click the DocPulse icon.
4. The popup names the document, prefills a client label, and creates a link in one click.
5. Open the link in an incognito window (`/r/<token>?local=1` for the local demo document) and
   watch the popup alert arrive while it is open.

The extension talks to the deployed API (`https://getdocpulse.com`) — that host is
the single `host_permissions` entry. `python3 tools/point_at_api.py --reset` puts it back on
the local demo server at `127.0.0.1:8787` for offline work.

## Store package

```bash
python3 tools/build_dist.py                     # dist/docpulse-store.zip (extension/ only)
python3 tools/store_check.py                    # unzip → load in Chromium → popup + service worker
python3 tools/store_assets.py                   # 1280×800 screenshots + 440×280 promo tile
python3 tools/point_at_api.py https://api.example.com --rebuild   # repoint + rebuild
python3 tools/point_at_api.py --show            # what the package currently points at
```

The zip is built from the source tree, so it carries whatever host the source points at —
right now the live Render service. It was repointed with
`point_at_api.py https://getdocpulse.com --rebuild`, which rewrote `const API` in
`popup.js` and `background.js` and replaced the local `host_permissions` entries with that
origin. `--reset` puts the local demo API back for offline testing.

Store copy, permission justifications and the data-disclosure table are in
`store/cws-submission.md`; the policy is `store/privacy-policy.html` (hosted at
`https://blacklabelj-code.github.io/Moatools-pages/docpulse/privacy.html`; paste that URL
into the dashboard).

## Deploy (domain + hosting)

The domain shortlist, live Porkbun prices, payment/refund terms and the full
deploy checklist are in [`DOMAIN-OPTIONS.md`](DOMAIN-OPTIONS.md).

**Live demo (Render, free plan, custom domain `getdocpulse.com`):** https://getdocpulse.com — landing `/`,
dashboard `/app`, API `/api/stats`. Service `docpulse` (`srv-dcg6q16tlv9c73d21tag`),
runtime Python, build `pip install -r requirements.txt`, start `python3 web/server.py`,
health check `/api/stats`, region Oregon, `DOCPULSE_HOST=0.0.0.0`. Free instances sleep
after 15 minutes without traffic, so the first request can take ~50 s.

**Auto-deploy is OFF on this service — a `git push` does not update the site.** Render's
Deploys list shows every deploy up to now as `Trigger: Manual` (the `autoDeployTrigger: commit`
line in `render.yaml` only applies to services created from the Blueprint; the existing service
was created before it). After a push, open the service → **Manual Deploy → Deploy latest commit**,
then confirm the new build is live: `GET /api/health` gains `workspaces`, `subscriptions` and
`checkoutReady`, and `uptimeSec` drops to a few seconds.

Deploy record: `73619e1` (Creem billing + `/terms`·`/privacy`·`/refunds` on the product domain)
went live 2026-12-15 15:02 KST, deploy `dep-dcgdfj3l550s73eoaadg`, build 33.8 s. Confirmed
`200` on `/`, `/app`, `/api/health`, `/api/config`, `/terms`, `/privacy`, `/refunds`,
`/r/acme-corp-7396`, `/api/stats`, `/api/stream`.

Deploy record: `b5ce90f` (a visitor with no workspace gets its own `ws_` at Upgrade) went
live 2026-12-16 11:56 KST, deploy `dep-dcgvrjnlot8c739ekmb0`, triggered through the Render
API. The same deploy switched the service from the Creem **test** key to **live**:
`CREEM_API_KEY` and `CREEM_WEBHOOK_SECRET` are the live ones, `CREEM_API_BASE` is
`https://api.creem.io`, `CREEM_PRODUCT_ID_PRO`/`_PRO_YEARLY` are the live products. Verified
`200` on `/` and `/api/health` (`checkoutReady: true`, providers `["creem"]`), a live checkout
URL from `POST /api/checkout` (`https://www.creem.io/checkout/prod_…`, no `test-`),
and a Creem test event delivered to `/api/webhooks/creem` as `200 {"ok": true}` (signature
matched). No real card payment was made.

**Auto-deploy note:** the live env vars were written with `PUT /v1/services/{id}/env-vars/{key}`
through a temporary Render API key, which was revoked right after (a call with it now answers
`401`). Writing env vars does not start a deploy by itself; the deploy above was started with
`POST /v1/services/{id}/deploys`.

Hosted deploy is prepared: `web/server.py` reads `$PORT` and `DOCPULSE_HOST`
(default `127.0.0.1`, so local runs are unchanged), and `render.yaml` deploys the
whole thing as one free Render web service (`python3 web/server.py`).

```bash
PORT=9123 DOCPULSE_HOST=0.0.0.0 python3 web/server.py   # same server, hosted-style binding
```

The extension is already pointed at the live host shown above; when a custom domain
is live, re-point it with
`python3 tools/point_at_api.py https://<host> --rebuild` (it rewrites `extension/popup.js`,
`extension/background.js` and `host_permissions` in `extension/manifest.json`, then
rebuilds `dist/docpulse-store.zip`).

## How the tracking actually works

1. **Detect** — `chrome.tabs.query({active:true,currentWindow:true})` under `activeTab` gives the
   popup the URL and title of the tab you're on. `popup.js` maps it to Google Docs / Slides /
   Sheets / Notion / Drive / PDF; anything else falls back to “paste a link”.
2. **Create** — `POST /api/links` stores `{token, docUrl, docTitle, client, docKind, createdAt}` and
   returns `shortUrl` = `<public base>/r/<client-slug>-<4 hex>` (the link the popup copies) and
   the same `/r/<token>` path the server serves.
3. **Open** — `GET /r/<token>` writes a view: timestamp, device/OS/browser parsed from the User-Agent,
   referrer, and a view id. It then hands the browser to the document with a 900 ms “Opening…”
   interstitial. Revoked or unknown tokens get a plain “this link is no longer active” page.
4. **Report** — the document the client lands on posts its IANA timezone (`Asia/Tokyo` →
   *Tokyo, JP*) and its visible reading time every few seconds. A single view is capped at 20
   minutes, so a tab left open overnight isn't counted as reading.
5. **Deliver** — every open is pushed over `GET /api/stream` (server-sent events) to the dashboard
   and to any open popup, then re-read from `/api/stats` so counts, rate and the table stay exact.
   In parallel, `web/notify.py` sends the workspace's Slack / Discord / email alert; a 30-second
   read fires the same pipeline with the `reading` kind when that event is switched on.

## What the client sees

`previews/07-client-view.png` — a clean, read-only proposal with the studio's name at the top and
a small **“Sent with DocPulse”** badge (Free plan; Pro removes it). No login, no “request access”,
no interstitial branding beyond a fraction of a second. Google's own sharing rules still apply to
the underlying document, which is the honest behaviour: DocPulse wraps a link, it doesn't
re-host a document it can't read.

## Free vs Pro

| | Free | Pro — $19/mo |
|---|---|---|
| Tracked links | 3 | unlimited |
| Opens, timestamps, device, region | ✓ | ✓ |
| In-app alerts + dashboard | ✓ | ✓ |
| Read time per open | – | ✓ |
| Slack + email alerts | – | ✓ |
| Client-facing badge | DocPulse | your branding |
| Per-view history & CSV | – | ✓ |

The popup shows a live meter (“2 of 3 free links used”), turns the create button into an
“Upgrade — $19/mo” gate at the cap, and locks Slack with a `PRO` tag. `DocPulseUI.setPlan('pro')`
in the console flips the same UI for review.

## Permissions and privacy

| Asked for | Why |
|---|---|
| `activeTab` | read the URL and title of the tab you clicked on — nothing else, no install-time warning beyond the toolbar click |
| `storage` | your plan, the tokens you created, unread badge count |
| `host_permissions: 127.0.0.1 / localhost / api.docpulse.io` | talk to the tracking API |

No content scripts, no `scripting`, no `tabs` permission, no Drive scope, no OAuth app
verification. The extension never reads document *content* — only the URL and title — and the
server never receives the document itself.

## Billing, plans and alerts

The paid path is real code, not a placeholder: `web/billing.py` owns subscriptions and license
keys, `web/notify.py` owns delivery, and `web/server.py` enforces the plans.

| Endpoint | What it does |
|---|---|
| `GET /api/config` | price, Free limits, whether checkout is live yet |
| `POST /api/checkout` | returns a provider checkout URL (server-created transaction when an API key is set), or `503` with a human message |
| `GET /api/license` | plan, seats used, subscription status, renewal date |
| `POST /api/license/activate` | redeem `DP-XXXXX-XXXXX-XXXXX` (2 seats per license) |
| `POST /api/license/deactivate` | release a seat |
| `POST /api/webhooks/creem` | `creem-signature` verified (HMAC-SHA256 of the raw body), idempotent by event id |
| `POST /api/webhooks/paddle` | `Paddle-Signature` verified (`ts` + HMAC-SHA256, 5-minute window), idempotent by `event_id` |
| `POST /api/webhooks/lemonsqueezy` | legacy stores, `X-Signature` verified |
| `GET/POST /api/alerts`, `POST /api/alerts/test`, `GET /api/alerts/log` | Slack / Discord / email targets, a test send, and what was actually delivered |
| `GET /api/export.csv` | every view as CSV (Pro) |
| `GET /api/admin/subscriptions`, `POST /api/admin/grant` | operator view and manual comps (needs `DOCPULSE_ADMIN_TOKEN`) |

* **Workspaces.** A request is `X-DocPulse-Workspace: ws_…` (the extension and the dashboard each
  mint one) and Pro via `X-DocPulse-License: DP-…`. No header means the public `demo` workspace —
  the seeded showcase, unlimited and never billed.
* **Free** = 3 live tracked links (server-side: a 4th is `402 free_limit_reached`), open count,
  timestamps, device, region, in-app alerts, email alerts.
* **Pro** = unlimited links, read time per open, the per-view timeline, CSV, Slack + Discord alerts,
  and the client-facing page drops the DocPulse badge for the workspace's own name.
* **Alerts.** On an open, `web/notify.py` posts a Block Kit message to Slack, an embed to Discord and
  a subject+HTML email via Resend or SMTP. Delivery runs on worker threads so the tracked link
  redirect is never slowed. Outbound webhook URLs are validated first (https only, no credentials,
  public IP only unless `DOCPULSE_ALLOW_PRIVATE_WEBHOOKS=1`), redirects are refused, and URLs are
  returned masked to the UI.
* **Persistence.** Links and opens of real workspaces are written to
  `$DOCPULSE_DATA_DIR/state.json` (atomic, debounced) and subscriptions to `billing.json`, so a
  restart does not break a link already sent to a client. The demo workspace is reseeded on boot
  instead. Full connection steps, fees and the Render pricing caveat are in
  [`PAYMENTS.md`](PAYMENTS.md).

## Not built yet (deliberately)

* **A payment account.** The code is wired; the seller account is not. `PAYMENTS.md` lists exactly
  what to create (Creem store, product + prices, webhook, API key, KYC) and why Lemon Squeezy can no longer
  be used (new sign-ups closed 2026-11-16, payments stop 2027-03-31).
* **Accounts and sign-in.** Workspaces are per-browser (minted locally); there is no login yet. That
  is what the 2-seat license is for: move to another browser by activating the key there.
* **Google Docs read time.** Duration is measured on documents DocPulse serves itself. For a Google
  Doc the open is timestamped, but the reading session happens inside Google's page where an
  extension can't measure it (and shouldn't). Measuring it in production means serving a
  wrapper/preview page — the next build step, and the reason the demo ships a document it can serve.
* **Tracked-link address.** Every link is printed as `<public base>/r/<token>`. `DOCPULSE_PUBLIC_BASE`
  (set in `render.yaml`) pins the base; without it the Host the request arrived on is used, so the
  local demo prints `127.0.0.1:8787` links. No separate short-link domain is needed.
* **Durable storage on the free host.** Render's free instance sleeps after 15 minutes and its disk is
  ephemeral; the JSON files vanish with it. A paid instance with a mounted disk (~$7.25/mo) or a free
  Postgres/Neon backend is the next step before the first paying customer.

## Verification (what was actually run)

`tools/verify.py` starts the real server, drives the real UI in Chromium and prints
**82/82 checks passed** (exit 0). `tools/test_billing.py` adds 69 checks of its own (Free limits, Creem + Paddle webhook signatures,
license seats, real Slack/Discord/email payloads,
cancellation grace, restart persistence, SSRF guard). Highlights of `verify.py`:

| Area | Check | Result |
|---|---|---|
| Manifest | MV3, permissions exactly `activeTab` + `storage`, no content scripts, icons at 16/32/48/128 px | pass |
| Syntax | `popup.js`, `background.js`, `demo-bridge.js`, `app.js`, `landing.js` parsed by V8 | 5/5 |
| API | create link → `<origin>/r/<slug>`; open with an iPhone UA → 1 view, `Mobile` | pass |
| API | view reports `Asia/Tokyo` + 184 000 ms → link shows `Tokyo, JP`, avg read 184 000 ms | pass |
| API | SSE: an open arrives on `/api/stream` while subscribed | pass |
| API | revoked token → 404; unknown token → 404 | pass |
| Popup | detects the Google Doc, prefills “Acme Corp”, meter “1 of 3 free links used” | pass |
| Popup | create → `getdocpulse.com/r/acme-corp-…`, document flips to **Tracked**, button becomes Copy | pass |
| Popup | live alert “Acme Corp opened your proposal” + the new row appears | pass |
| Popup | 4th link is gated, create button hidden, upgrade sheet shows $19, sheet dismisses | pass |
| Popup | `setPlan('pro')` → unlimited meter, Slack unlocked, read-time chips | pass |
| Dashboard | KPIs match `/api/stats`; 28 rows for 28 links; 14 chart points; 6 feed items; 5 regions | pass |
| Dashboard | 30-day switch, search filter, row → drawer with the view history, simulated open in the feed | pass |
| Landing | headline, $19 → $15 yearly toggle, email capture, FAQ | pass |
| Extension | **loads unpacked in Chromium** (channel=chromium, new headless), service worker registers, 0 console/page errors | pass |
| Extension | `chrome.tabs.query` returns the live document tab; detector maps Docs/Notion/PDF/Sheets and rejects mail; plan persists to `chrome.storage`; an open bumps the toolbar badge to “1” | pass |
| Billing UI | plan card lists what the plan includes; alert channels render with live state and can be configured | pass |
| Upgrade | popup and landing “Go Pro” report “checkout opens shortly” instead of a dead link, and offer the license-key path | pass |

Not verifiable headlessly: the real toolbar click that anchors the popup window (Chrome exposes no
API to simulate it), so the popup is exercised as a page fed by the same `chrome.tabs` call, and the
demo bench feeds it through `demo-bridge.js`.

## Screenshots

Store artwork (1280×800, plus a 440×280 tile) is generated by `tools/store_assets.py` into
`store/assets/`: one click → tracked link, the dashboard, and what the client sees.

| File | What it shows |
|---|---|
| `previews/01-popup.png` | the popup after one click: tracked link, live “Acme Corp opened your proposal” alert |
| `previews/02-in-context.png` | the popup over a Google Doc, inside a browser window |
| `previews/03-dashboard.png` | Proposal Analytics: 81 opens, 75% open rate, 14-day curve, live feed |
| `previews/04-proposal-detail.png` | one proposal's drawer: 7 opens, 2m 28s average, every view with device and region |
| `previews/05-landing.png` | landing hero |
| `previews/06-pricing.png` | Free vs Pro, $19/mo (and $15/mo yearly) |
| `previews/07-client-view.png` | what the client sees when the tracked link opens |
| `previews/08-popup-pro.png` | the same popup on Pro: unlimited links, Slack unlocked, read time per link |

## Known limits

* **Desktop Chromium only.** The popup is 400 px, the dashboard is designed for ≥ 1180 px.
* **Heuristics on the tab URL.** A document opened in a preview pane, an unpublished Notion URL, or
  a PDF rendered inside another app falls back to “paste a link”.
* **No dedupe across devices.** Two opens from the same person on laptop and phone are two views
  (which is usually what you want to see).
* **Region is a timezone.** It is exact at the city level of the browser's timezone, not a VPN-proof
  geolocation.
* **Screenshots need a font.** The build container has no fontconfig default, so `sans-serif`
  resolves to a serif face and every UI shot comes out wrong. `tools/fonts.conf` maps the UI stack to
  Liberation Sans for the tooling only; `verify.py` / `preview.py` install it at
  `~/.config/fontconfig/fonts.conf` if it is missing. The product itself uses the platform UI font.

## Regenerate

```bash
python3 tools/verify.py          # 82 checks, exit 0
python3 tools/test_billing.py    # 69 checks, exit 0
python3 tools/preview.py         # previews/01..08.png at 2x
python3 tools/make_icons.py      # extension icons + favicon from scratch
```

Playwright is required for the last two (`pip install playwright && playwright install chromium`);
in this workspace run them with `PLAYWRIGHT_BROWSERS_PATH=/workspace/.pw-browsers` and
`LD_LIBRARY_PATH=/workspace/.pw-libs/usr/lib/x86_64-linux-gnu`.
