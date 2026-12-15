# DocPulse — 결제 연결 가이드 (운영자용)

DocPulse를 유료로 팔기 위해 **어떤 결제 계정을 어떻게 열고, 코드에 무엇을 넣으면 되는지** 정리한 문서입니다.
코드는 이미 붙어 있고, 계정을 열어 환경변수 몇 개를 넣으면 바로 과금이 시작됩니다.

- 제품: DocPulse (Chrome 확장 + 추적 링크 API) · `https://getdocpulse.com`
- 가격: **$19/월** · **$180/년** · Free 링크 3개
- 코드: `web/billing.py`(구독·라이선스·웹훅), `web/notify.py`(알림), `web/server.py`(API)
- 테스트: `python3 tools/test_billing.py` (69개), `python3 tools/verify.py` (82개)

---

## 1. 결론 — Creem으로 간다

| 항목 | Creem | Dodo Payments | 판정 |
|---|---|---|---|
| 개인(사업자 없이) 가입 | 가능 (KYC = 정부 발급 신분증, KYB 없음) | 가능 (Individual 계정 유형) | 둘 다 가능 |
| 한국 판매자 | 지원 국가 143곳에 South Korea 포함 | 수용 국가 176곳에 Republic of Korea 포함 | 둘 다 가능 |
| 거래 수수료 | **3.9% + $0.40** (국제 카드 추가료 없음) | 4% + $0.40, 구독 +0.5%, **비US 카드 +1.5%**(한국 판매자의 미국 고객 결제가 어느 쪽으로 분류되는지는 계정 개설 후 대시보드·지원팀으로 확인 필요) | **Creem** |
| $19 1건 실수령 | **$17.86** (6.0%) — 테스트 결제 실측은 **$17.78** (6.4%, 2026-12-15) | $17.75(6.6%) ~ $17.46(8.1%) — 위 분류에 따라 | **Creem** |
| 정산 주기 | 매월 1일·15일 | 기본 격월(18일·다음달 4일), 주간은 요청 시 | Creem이 잦음 |
| 최소 정산액 | **$50** | $100 (설정으로 $50까지) | **Creem** |
| 정산 수수료 | $7 또는 1% 중 큰 금액 (은행 송금) / USDC 2% | 무료, 단 $1,000 미만이면 $5 / 현지 통화 로컬 이체가 안 열리면 USD SWIFT $25 | Dodo가 소액에 유리 |
| 정산 계좌 명의 | KYC 이름과 일치해야 함(개인이면 개인 계좌) | 동일 규칙(신분증 국가가 자격 결정, 계좌 국가는 달라도 됨) | 동일 |
| 웹훅 서명 | `creem-signature` = 본문 전체 HMAC-SHA256(hex) | Standard Webhooks(`webhook-id`/`-timestamp`/`-signature`, base64) | Creem이 단순 |
| 자체 도메인 요구 | **필수** (github.io·vercel.app 등 불가) | 라이브 사이트 필수(도메인 규정은 명시 없음) | 둘 다 사이트 필요 |
| 심사 기간 | 1~2영업일(최대 3) | 24~72영업시간 + 정산용 Monitoring Review 별도 | Creem이 짧음 |
| 공개 약관에 실명 요구 | 없음 (MoR이 판매자) | 없음 (MoR이 판매자) | 공개물 개인정보 0 |

**왜 Creem인가** — ①수수료가 실제로 제일 싸고(6.0%), 국제 카드 할증 항목 자체가 없습니다(미국 고객 상대라 할증이 붙기 쉬운 구조).
②정산이 월 2회·최소 $50이라 첫 매출이 빨리 들어옵니다. ③서명 검증이 단순해 stdlib 코드로 끝납니다.
④MoR이 판매자라 약관·영수증에 실명을 공개하지 않아도 됩니다(공개물에 개인정보를 올리지 않는다는 원칙과 일치).

**Dodo를 쓰지 않은 이유** — 같은 $19를 팔면 Creem보다 0.6~2.1%p 더 떼고, 정산이 기본 격월이며, 정산 개시 전에
Monitoring Review가 한 단계 더 있습니다. 다만 월 $100 수준에서는 정산 수수료($5 vs $7)가 그 차이를 거의 상쇄하므로,
Creem 심사가 막히면 **2순위 후보로 그대로 쓸 수 있습니다**(코드는 Paddle 경로를 두 번째로 두었으니, Dodo로 갈 경우
`billing.py`에 provider 하나를 더 붙이면 됩니다).

**왜 Paddle·Lemon Squeezy가 아닌가**

| 후보 | 사실 (확인 시점 2026-12-15) |
|---|---|
| Lemon Squeezy | 2026-11-16 신규 가입·스토어 개설 중단, 2027-03-31 결제 처리 종료. 기존 스토어만 만료일까지 사용 |
| Stripe 직접 | 한국 소재 사업자는 계정 개설 불가(지원국 목록에 없음). Stripe Managed Payments도 KR 미포함 |
| Paddle | 조건은 좋지만(5% + $0.50) 이용약관에 **판매자 법적 명칭** 표기를 요구해 공개물에 실명이 드러남 |

> 수수료·정산 조건은 바뀝니다. 판매 개시 직전에 각사 가격 페이지에서 한 번 더 확인하세요.
> 위 숫자는 2026-12-15 확인값입니다.

---

## 2. 코드에 이미 붙어 있는 것

| 엔드포인트 | 하는 일 |
|---|---|
| `POST /api/checkout` | Creem `POST /v1/checkouts`로 **워크스페이스가 담긴 결제 세션**을 만들고 `checkout_url`을 돌려줍니다. Creem 키가 없으면 Paddle → 정적 링크 → "곧 열립니다" 순으로 내려갑니다 |
| `POST /api/webhooks/creem` | `creem-signature`(본문 HMAC-SHA256 hex) 검증 → `checkout.completed`·`subscription.*` 처리, 이벤트 id로 멱등 |
| `POST /api/webhooks/paddle` | 2순위 경로. `Paddle-Signature`(ts + HMAC, 5분 창) 검증 |
| `POST /api/webhooks/lemonsqueezy` | 기존 스토어 유지용(신규 불가) |
| `GET /api/license` | 이 워크스페이스의 플랜·좌석·구독 상태·갱신일 |
| `POST /api/license/activate` / `deactivate` | `DP-XXXXX-XXXXX-XXXXX` 라이선스 키 등록/해제(좌석 2개) |
| `POST /api/admin/grant` | 수동 부여(환불 보상·체험 연장) — `DOCPULSE_ADMIN_TOKEN` 필요 |
| `/terms` · `/privacy` · `/refunds` | `store/`의 약관·개인정보·환불 문서를 **getdocpulse.com 자체 도메인**에서 서빙 |

**Pro가 켜지는 경로**

1. 사용자가 Upgrade 클릭 → 서버가 Creem에 결제 세션을 만들면서 `metadata.workspace = ws_…`를 넣습니다.
2. 결제 완료 → Creem이 `checkout.completed`를 보냅니다. 그 안의 `subscription.metadata.workspace`로 **그 브라우저가 자동으로 Pro**가 됩니다(키 입력 없음).
3. 갱신은 `subscription.paid`, 해지는 `subscription.canceled`(결제한 기간 끝까지 Pro 유지), 만료는 `subscription.expired`(Free로 복귀).
4. 브라우저를 바꾸면 영수증의 라이선스 키 `DP-…`를 팝업/대시보드에 입력해 좌석 1개를 씁니다(사람당 2좌석).

### 환경변수 (Render → Environment)

| 변수 | 값 | 없을 때 |
|---|---|---|
| `CREEM_WEBHOOK_SECRET` | Creem 웹훅 서명 시크릿 | 웹훅이 `no_webhook_secret`으로 거부 → Pro가 켜지지 않음 |
| `CREEM_API_KEY` | `creem_…` (테스트 키는 `creem_test_…`) | 정적 링크/안내로 폴백 |
| `CREEM_PRODUCT_ID_PRO` | 월간 상품 id `prod_…` | 위와 같음 |
| `CREEM_PRODUCT_ID_PRO_YEARLY` | 연간 상품 id | 월간만 동작 |
| `CREEM_API_BASE` | 기본 `https://api.creem.io`, 테스트는 `https://test-api.creem.io` | 기본값 |
| `CREEM_SUCCESS_URL` | 결제 후 이동지(기본 `https://getdocpulse.com/app?upgraded=1`) | 기본값 |
| `CHECKOUT_URL_PRO` / `_YEARLY` | 정적 결제 링크(키 없이 쓸 때) | 안내 문구 |
| `DOCPULSE_LICENSE_SECRET` | 임의의 긴 문자열(고정하면 발급 키가 계속 유효) | 서버가 생성해 `billing.json`에 보관 |
| `DOCPULSE_ADMIN_TOKEN` | 임의의 긴 문자열 | 운영자 API가 404 |
| `DOCPULSE_DATA_DIR` | 유료 고객이 생기면 `/var/data` | 재시작 시 휘발 가능 |

---

## 3. 계정 개설 순서 (사람이 직접 하는 부분)

> 계정 생성·본인인증·계좌 입력은 본인만 할 수 있습니다. 아래는 그때 무엇이 필요한지입니다.

| 단계 | 할 일 | 준비물 |
|---|---|---|
| 1 | `creem.io` 가입(신용카드 불필요, 초대·대기 없음) | 이메일 하나 |
| 2 | 대시보드에서 **Test Mode**로 상품 2개 생성: `DocPulse Pro` (recurring, $19/month), `DocPulse Pro Yearly` (recurring, $180/year) — 상품 id `prod_…` 복사 | 상품 설명(영문 한 줄) |
| 3 | Settings → Business Details: 상호/이름, **세금 거주지 South Korea**, 지원 이메일을 **사이트에 보이는 주소와 동일하게**(`blacklabel.j@gmail.com`) | — |
| 4 | Balance → Payout Account → **KYC**: 정부 발급 신분증(여권 또는 주민등록증) 촬영 + 본인 얼굴 확인 | 신분증 원본, 조명 좋은 곳 |
| 5 | 정산 계좌 등록: **KYC 이름과 동일한 개인 명의 계좌**, 해외 송금 수취 가능해야 함(불가하거나 번거로우면 USDC 지갑 선택). 한국은 이체 제한 목록에 없어 일반 은행 송금(USD)으로 받고, 입금 시 은행 환전 수수료는 별도 | 은행 계좌·SWIFT 코드 |
| 6 | 심사 제출(계정 심사 1~2영업일). 사이트에 가격·약관·개인정보·환불·지원 이메일이 보여야 통과 | 아래 체크리스트 |
| 7 | 승인 후 Live Mode에서 같은 상품 2개를 다시 만들고, Live `prod_…` + Live API 키 + 웹훅 시크릿을 Render에 입력 | — |
| 8 | 웹훅 등록: URL `https://getdocpulse.com/api/webhooks/creem`, 이벤트 `checkout.completed`, `subscription.paid`, `subscription.active`, `subscription.canceled`, `subscription.expired`, `subscription.paused` | — |
| 9 | 테스트 카드로 한 번 결제 → `/app` 플랜 카드가 Pro로 바뀌고 링크 4개째가 열리는지 확인 → 해지 → 기간 끝까지 Pro 유지되는지 확인 | Creem 테스트 카드 |

### 심사 통과 체크리스트 (사이트 쪽은 이미 맞춰 둠)

- [x] **자체 도메인** — `https://getdocpulse.com` (github.io 불가; 기존 github.io 약관 링크는 도메인 내 `/terms`·`/privacy`·`/refunds`로 교체)
- [x] 가격이 사이트에 보임 ($19/월, $180/년)
- [x] 약관·개인정보·환불 문서가 같은 도메인에서 열림
- [x] 지원 이메일이 사이트와 약관에 동일하게 표기됨
- [x] 어떤 제품인지 한눈에 보임(랜딩 히어로·기능·FAQ)
- [ ] **라이브 배포** — 지금 `https://getdocpulse.com`은 결제 코드 이전 빌드입니다(`/api/config`가 404). 승인 전에 최신 코드로 재배포해야 결제 세션이 만들어집니다
- [ ] Business Details의 지원 이메일 = `blacklabel.j@gmail.com` (사이트 표기와 일치)

---

### 서버에서 Creem을 호출할 때 지켜야 할 것 (2026-12-15 실측)

- `test-api.creem.io` / `api.creem.io`는 Cloudflare 뒤에 있어서 **User-Agent가 `Python-urllib/3.x`면 403 error: 1010**으로 차단된다. `billing.py`는 `HTTP_UA = "DocPulse/1.0 (+https://getdocpulse.com)"`를 붙여 보낸다(커밋 2115ddd). 이 헤더를 빼면 키·상품ID가 맞아도 체크아웃 생성이 실패하고 `/api/checkout`이 `checkout_not_configured`로 떨어진다.
- 결제 금액은 한국 구매자 기준 상품가 + VAT 10%다($19 → $20.90). Creem 수수료는 상품가 기준 $1.22.

## 4. 운영 전에 알아 둘 것

| 항목 | 내용 |
|---|---|
| 정산 입금 시점 | 결제 후 7~12일이 지나야 정산 가능 잔액이 되고, 8일 이전 결제는 15일, 23일 이전 결제는 다음달 1일 정산 창에 들어갑니다 |
| 소액 정산 수수료 | $7 또는 1% 중 큰 금액. 첫 매출이 $50~$100이면 수수료 비중이 7~14%라, 가능하면 $200 이상 모아서 정산하는 편이 낫습니다 |
| 명의 불일치 | KYC 이름과 정산 계좌 명의가 다르면 지급이 거부됩니다(개인으로 등록했으면 개인 계좌만) |
| 한국 세무 | MoR이 판매자·과세 주체라 해외 부가세는 Creem이 처리하지만, 정산받은 수익의 국내 신고 의무는 남습니다 — 신고 방식은 세무 상담으로 확정하세요 |
| 무료 호스팅 | Render 무료 플랜은 15분 무활동 후 슬립하고 디스크가 휘발성입니다. 유료 고객이 생기면 Starter + 디스크(약 $7.25/월)로 올리거나 DB로 옮겨야 이미 보낸 추적 링크가 살아남습니다 |
| 환불 | 14일 전액 환불 정책(`/refunds`). 환불은 Creem이 원결제 수단으로 처리 |
| 계정 중복 | Creem은 1인 1계정만 허용합니다(중복 계정 금지) |

## 5. 샌드박스에서 먼저 해 보기

1. `CREEM_API_BASE=https://test-api.creem.io`, `CREEM_API_KEY=creem_test_…`, 테스트 상품 id, 테스트 웹훅 시크릿으로 위 과정을 반복합니다.
2. 로컬은 `python3 tools/test_billing.py`가 이미 같은 흐름(세션 생성 → 서명 검증 → 자동 Pro → 갱신 → 해지 → 만료)을 가짜 Creem 서버로 검증합니다(69/69).
3. 실제 테스트 결제는 Test Mode 체크아웃에서 카드 `4242 4242 4242 4242`(미래 만료일·아무 CVC)로 합니다.
