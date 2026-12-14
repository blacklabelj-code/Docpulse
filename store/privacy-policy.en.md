# Privacy Policy — DocPulse

**Effective date: 15 December 2026 · Last updated: 15 December 2026**
**Provider: MoaTools (Chrome Web Store publisher) · Contact: blacklabel.j@gmail.com**

DocPulse is a Chrome extension plus a small API. The extension turns a document link into a tracked link; the API records when that link is opened and reports it back to the sender. This policy covers both.

> **Note on the API host.** This build talks to `https://docpulse-usom.onrender.com` (declared in the extension's manifest), and this policy applies to that host as the operator's own server. The host may change if the service moves; the manifest of the published build always names the host in use.

## 1. What is collected

| Data | Purpose | Where it goes |
|---|---|---|
| URL and title of the document the user chooses to track | Create the tracked link and label it in the dashboard | Sent to the DocPulse API |
| Client/project label (free text the user types, e.g. "Acme Corp") | Let the sender recognise the proposal later | Sent to the DocPulse API |
| Open events: link token, timestamp, count, IP-derived region is **not** stored — instead the browser timezone reported by the page, device/OS/browser parsed from the User-Agent, referrer, and a per-view id | Show the sender who opened the proposal, when, from where, on what device | Sent to the DocPulse API by the page the recipient opens |
| Read time (visible reading seconds, capped at 20 minutes per view) | Show how long the proposal was actually read | Sent to the DocPulse API by pages DocPulse serves |
| Plan (Free/Pro), created links, unread badge count | Keep the popup and toolbar badge consistent on the device | Kept locally in `chrome.storage`; plan and unread count are not sent anywhere |

**Not collected by the extension:** document contents, Google or Notion account access (no OAuth, no Drive scope), passwords, contacts, GPS location, keystrokes, browsing history outside the tab you click on, and payment card data.

## 2. Data about the recipient of a link

A tracked link is opened by the sender's client — a third party who has not installed DocPulse. When they open the link, the server records the event described above. That record is personal data about them under Korean PIPA and the GDPR. The sender is the party who decides to track a document, and by using DocPulse the sender confirms that:

- they are entitled to share the document and to measure its opening, and
- they will not use the tracking to harass, profile or make automated decisions about the recipient.

Recipients who want an open event removed can contact blacklabel.j@gmail.com; records are deleted on request at the sender's or recipient's instruction.

## 3. Purposes and legal basis

Data is used only to provide the tracking feature the sender asked for: creating links, showing statistics, and alerting the sender. It is not used for profiling, advertising, resale or automated decision-making.

## 4. Storage and retention

- Link records and open events live in the DocPulse API's storage. The demo deployment keeps them in memory and reseeds on restart; a production deployment keeps them until the sender deletes the link or 24 months after the last open, whichever comes first.
- Plan, link list and badge count remain in the browser's extension storage until the user uninstalls the extension or clears its data.
- Nothing is retained once the sender deletes a tracked link.

## 5. Sharing

No sale, no advertising networks, no data brokers. The only recipients are: the DocPulse API (operated by the provider), and the hosting provider that runs it (currently Render.com as a processor). No Google, Notion or Slack data is shared because none is accessed.

## 6. International transfer

The API may be hosted outside Korea (Render's regions include the EU and the US). Data listed in section 1 is transferred to that region for the purpose of running the service.

## 7. Security

Transport is HTTPS. The extension asks only for the minimum permissions (`activeTab`, `storage`, and the API host). Link tokens are random; the dashboard is not publicly addressable in the demo build. A production build must add authentication before multi-user data is stored.

## 8. Children

DocPulse is a business tool, not directed to children, and does not knowingly collect data from children.

## 9. Rights

Senders and recipients can request access, correction or deletion of their tracking data at blacklabel.j@gmail.com. Because the demo build has no accounts, deletion requests are handled by the operator.

## 10. Changes

Material changes are published here with a new effective date and, where the extension is already installed, noted in the extension's update notes.

---

### 한국어 요약

DocPulse는 문서 링크를 추적 링크로 바꾸고, 그 링크가 열린 시각·횟수·기기·지역·읽은 시간을 발신자에게 알려주는 크롬 확장과 API입니다. 확장은 **문서 내용이 아니라 탭의 주소와 제목**만 읽고, 사용자가 고른 문서의 주소·제목·클라이언트 라벨과 열람 기록을 자체 API로 보냅니다. 구글·노션 계정 접근(OAuth)이나 드라이브 권한은 요청하지 않습니다. 추적 링크를 여는 사람은 발신자의 고객, 즉 제3자이므로 그 열람 기록도 개인정보에 해당하며, 발신자는 공유 권한이 있는 문서만 추적해야 합니다. 열람 기록 삭제 요청은 blacklabel.j@gmail.com 으로 받습니다.
