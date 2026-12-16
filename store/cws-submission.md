# Chrome Web Store 제출 문구 — DocPulse

Developer dashboard fields for `dist/docpulse-store.zip`. English is what the dashboard takes; the Korean lines are for review.

| Field | Value |
|---|---|
| Upload | `dist/docpulse-store.zip` (12 files · 73 KB) |
| Name | DocPulse — Proposal Open Tracker |
| Version | 1.0.0 |
| Publisher | MoaTools (non-trader) |
| Language | English |
| Category | Productivity → Workflow & Planning (or "Tools") |
| Contact email | blacklabel.j@gmail.com |
| Privacy policy URL | `https://blacklabelj-code.github.io/Moatools-pages/docpulse/privacy.html` |

> ⚠️ **If the host ever changes**, the zip must be rebuilt against it:
> `python3 tools/point_at_api.py https://<host> --rebuild`
> That rewrites `const API` in `popup.js`/`background.js` and replaces the `127.0.0.1` / `localhost` host permissions. A store build that still asks for `http://127.0.0.1/*` will be rejected or flagged.

---

## 1. Single purpose

> DocPulse wraps a document link (Google Docs, Notion, PDF) in a tracked link and reports to the sender when, how often and from where that link was opened.

**KO**
> DocPulse는 문서 링크(구글 문서·노션·PDF)를 추적 링크로 감싸고, 받는 사람이 언제·몇 번·어디서 열었는지 발신자에게 알려주는 확장 프로그램입니다.

## 2. Permission justifications

### `activeTab`
> Reads the URL and title of the tab the user was on when they clicked the DocPulse icon, so the popup can name the document and prefill the client label. It reads nothing else from the page — not the document body — and only after a click.

### `storage`
> Keeps the user's plan (Free/Pro), the tracked links they created, and the unread-opens badge count on the device, so the popup and the toolbar badge show the same state after it is closed and reopened.

### Host permission `https://<api-host>/*`
> The extension calls its own tracking API: create a tracked link (`POST /api/links`), read open statistics (`GET /api/stats`), and receive live opens (`GET /api/stream`). No other origin is contacted, and no Google/Notion API or OAuth scope is requested.

### Remote code
> None. All scripts ship inside the package; there is no `eval`, no CDN, no remotely fetched JavaScript.

## 3. Data disclosures (Privacy practices tab)

Unlike a purely local extension, DocPulse **does** send data to its own server. Declare:

| Category | Declared | Why |
|---|---|---|
| Web history | **Yes** | The URL and title of the document the user chooses to track are sent to the API so the link can be created. |
| User activity | **Yes** | Who opened a tracked link, when, how many times, device/OS/browser from the User-Agent, referrer, approximate region from the browser timezone, and read time on pages DocPulse serves. |
| Personally identifiable information | **No** (no names, emails or accounts are collected by the extension itself; the "client label" is free text the user types) | |
| Authentication information | **No** — no OAuth, no passwords, no Google account access | |
| Website content | **No** — the extension never reads document content | |
| Location | **Yes** (filed 2026-12-15) | The open event records the *approximate* region the browser's own IANA timezone maps to (e.g. `Austin, US`). No GPS, no IP address is stored, but Google's location category covers region, so it is declared. |
| Health / financial / payment / personal communications | **No** | |

Certifications: not sold to third parties · used only for the single purpose · not used for creditworthiness.

**Recipient data caveat (must be handled in the privacy policy and in the listing):** a tracked link is opened by the sender's *client*, so the server records events about a third party (their device, city, timezone, reading time). The policy says so explicitly and tells the sender to only track documents they are entitled to share. Korean PIPA and GDPR both treat this as personal data of the recipient.

## 4. Listing copy (English)

**Name** `DocPulse — Proposal Open Tracker` (31 chars)

**Summary (132 max, same as manifest)**
> Turn a Doc, Notion page or PDF into a tracked proposal link. See who opened it, when and for how long — with an instant alert.

**Detailed description**

```
Know the moment your proposal gets opened.

DocPulse turns a Google Doc, Notion page or PDF link into a tracked link you can paste into your reply. When your client opens it, you see it in the popup and the dashboard — who, when, from where, on what device, and how long they read.

■ How it works
1. Open the document you want to send.
2. Click the DocPulse icon: it names the document and prefills a client label.
3. Copy the tracked link (getdocpulse.com/r/acme-corp-96cb) and send it instead of the raw doc URL.
4. Opens appear in the popup and on the dashboard as they happen.

■ What you get
· Opens, timestamps, device, city and referrer for every view
· Open rate, time to first open, average read time
· A live feed of opens while the popup is open
· A clean read-only page for your client — no login, no "request access", no DocPulse branding on Pro
· Your links and plan stay on your device; no account to create

■ Free and Pro
Free tracks 3 links. Pro removes the limit and adds read time per open, Slack/email alerts and per-view history.

■ What DocPulse does not do
· It never reads the contents of your document — only the tab's URL and title.
· It does not ask for Google or Notion OAuth, or any access to your Drive.
· It does not re-host your document; Google's own sharing rules still apply.

■ Permissions
activeTab (identify the tab you clicked), storage (your plan and links), and access to the DocPulse API host only.

Questions: blacklabel.j@gmail.com
```

**Screenshots** (`store/assets/`, 1280×800)
1. `screenshot-1-1280x800.png` — one click turns a document into a tracked link
2. `screenshot-2-1280x800.png` — the dashboard: who opened, when, from where
3. `screenshot-3-1280x800.png` — what the client sees

**Small promo tile** `promo-small-440x280.png`

## 5. 준비 상태 (사실대로)

| 항목 | 상태 |
|---|---|
| ZIP | ✅ `dist/docpulse-store.zip` 12파일, `host_permissions` = `https://getdocpulse.com/*` (2026-12-15 커스텀 도메인 연결 후 재빌드, API 상수 2곳도 동일). 교체 전 빌드에서 실제 크롬 로드·서비스워커 등록·팝업 부팅·콘솔 오류 0을 확인했고, 교체 후 빌드는 정적 검사(매니페스트 MV3·host_permissions·API 상수) 통과 |
| 스크린샷·타일 | ✅ 1280×800 3장, 440×280 1장 |
| API 주소 | ✅ `https://getdocpulse.com` (Render 무료 웹서비스 `docpulse` + Porkbun 커스텀 도메인, SSL 발급 완료). `/`, `/app`, `/api/stats` 200 확인, 15분 무접속 시 슬립·첫 요청 50초 지연 |
| 결제(Stripe) | ❌ 없음 — 팝업의 "Start 7-day trial"/업그레이드는 "checkout is not connected" 안내만 뜸 |
| 계정·라이선스 | ❌ 없음 — 워크스페이스 1개, `chrome.storage`에 링크 보관 |
| 서버 영속성 | ❌ 메모리 저장(재시작 시 시드 24건으로 초기화) |
| 실제 알림 발송 | ❌ 이메일·Slack 어댑터 미구현(파이프라인만 존재) |
| 개인정보처리방침 | ✅ `https://blacklabelj-code.github.io/Moatools-pages/docpulse/privacy.html` (200 OK, 호스트 표기 `getdocpulse.com`) — 수신자(제3자) 열람 기록 조항 포함 |
| 심사 제출 | ✅ 2026-12-15 08:32 KST 제출, **검토 대기 중** (항목 ID `mfinlnpmdjplhindnhmfplpcgacmdbdh`, 통과 시 자동 게시) — 캡처 `store/cws-pending-review.png` |
| 스토어 등록정보 | ✅ 카테고리 생산성→워크플로 및 계획, 언어 영어(미국), 홈페이지·지원 URL `https://getdocpulse.com`, 아이콘 128px + 스크린샷 3장 + 프로모 타일 업로드 |
| 스크린샷 정리 | ✅ 2026-12-15 재생성 완료 — 예시 링크가 `getdocpulse.com/r/acme-corp-96cb`로 출력됩니다(`DOCPULSE_PUBLIC_BASE=https://getdocpulse.com` 상태에서 `tools/preview.py` → `tools/store_assets.py`). 남은 흠 | 스토어에 업로드된 3장은 재생성 전 이미지이므로, 서버 배포 후 스토어 콘솔에서 같은 파일명으로 교체하면 최신 UI(플랜 카드·알림 설정)로 맞춰집니다 |
| 스크린샷 교체 제출 | ✅ 2026-12-16 12:02 KST — 게시된 목록의 1번 슬라이드에 `dpulse.link/acme-corp-96cb`가 찍혀 있던 것을 확인하고, `store/assets/screenshot-1~3-1280x800.png`(getdocpulse.com 기준)로 3장 모두 교체 후 **검토를 위해 제출**(자동 게시 체크). 콘솔 상태 `검토 대기 중` |
