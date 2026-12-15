# DocPulse — 결제 연결 가이드 (운영자용)

이 문서는 DocPulse를 실제로 유료 판매하기 위해 **무엇을 어떤 순서로 연결하면 되는지**를 정리한 것입니다.
코드는 이미 준비되어 있고, 결제 계정을 열고 환경변수 몇 개를 넣으면 바로 과금이 시작됩니다.

- 제품: DocPulse (Chrome 확장 + 추적 링크 API)
- 가격: **$19/월** · **$180/년** · Free 3개 링크
- 코드: `web/billing.py`(구독·라이선스·웹훅), `web/notify.py`(알림 실발송), `web/server.py`(API)
- 테스트: `python3 tools/test_billing.py` (49개), `python3 tools/verify.py` (82개)

---

## 1. 왜 Lemon Squeezy가 아닌가

| 항목 | 사실 (확인 시점 2026-12) |
|---|---|
| Lemon Squeezy | **2026-11-16 신규 가입·스토어 개설 중단**, 2027-03-31 결제 처리 종료. 기존 스토어만 만료일까지 사용 가능 |
| Stripe 직접 | 한국 소재 사업자는 계정 개설 불가 (지원국 51곳에 없음). Stripe Managed Payments도 KR 미포함 |
| 결론 | 한국에서 정산받으려면 **MoR(Merchant of Record)** 서비스를 써야 함 |

## 2. 후보 비교 (각사 공식 가격·정산 페이지 기준, 2026-12)

| 후보 | 수수료 | $19 판매 시 실수령 | 정산 | 장점 / 유의 |
|---|---|---|---|---|
| **Paddle** (권장) | 5% + $0.50 | 약 **$17.55** (7.6%) | 월 1회, 최소 $100, 은행 송금 또는 Payoneer | 2012년부터 운영, 구독·웹훅·고객 포털·세금 대행 완비. 일부 국가는 $15 SWIFT 수수료 가능 |
| Creem | 3.9% + $0.40 | 약 $17.86 (6.0%) | KR 정산국 포함 | 가장 저렴하지만 서비스가 신생 |
| Dodo Payments | 4% + $0.40 (+구독 0.5%) | 약 $17.75 | KR 포함 | 비US 카드 결제는 +1.5% |
| Polar | 5% + $0.50 (Starter) | 약 $17.55 | KR 목록 포함 (Stripe Connect 경유) | 라이선스 키 기능 내장, KR 정산 경로는 지원팀 확인 필요 |

> 판매 개시 전에 최신 수수료를 반드시 재확인하세요. 위 숫자는 2026-12 확인값입니다.

## 3. Paddle 기준 준비물 (심사 요건)

Paddle은 "도메인 심사 → 사업자 확인 → 신원 확인" 3단계를 봅니다. **개인사업자(sole trader)는 사업자 확인 단계가 생략**됩니다.

| 단계 | 필요한 것 | 현재 상태 |
|---|---|---|
| 도메인 심사 | HTTPS 사이트, 상품 설명, 가격, 주요 기능, **이용약관·환불정책·개인정보처리방침이 내비게이션에 노출**, 약관에 판매자 명칭 표기 | 사이트 라이브(`getdocpulse.com`). 약관·환불정책 초안은 `store/terms.html`, `store/refund-policy.html`에 있음 → **GitHub Pages(`Moatools-pages`)에 함께 올려야 링크가 열립니다** |
| 신원 확인 | 정부 발급 신분증 + 주소 증빙 (Sumsub), 경우에 따라 짧은 라이브 셀피 | 계정 소유자가 직접 진행 |
| 정산 | 은행 계좌 또는 Payoneer, 최소 $100부터 매월 지급 | 계좌 정보는 계정 소유자만 입력 |

### 판매자 명칭 노출 문제 (결정 필요)
- Paddle 도메인 심사는 약관 페이지에 **판매자의 법적 명칭**을 요구합니다.
- 실명·기존 사업자 정보를 공개물에 올리지 않는다는 원칙과 충돌하므로, 다음 중 하나를 고릅니다.
  1. 상호를 `모아툴즈`로 하는 **개인사업자 신규 등록**(홈택스 온라인, 무료) → 약관에는 상호만 표기, 실명은 Paddle KYC 내부에만 남음. (권장)
  2. Creem / Dodo Payments처럼 표기 요건이 덜한 곳으로 먼저 결제를 열고, 매출이 확인되면 Paddle로 이동.
- 어느 쪽이든 세무 신고 방식(수출 용역)은 세무 상담으로 확인하는 편이 안전합니다.

## 4. 연결 순서 (계정이 생긴 뒤 15분)

1. **Paddle 카탈로그에 상품·가격 생성**
   - Product: `DocPulse Pro`, 두 개의 price: `$19 / month`, `$180 / year`.
   - 각 price의 ID(`pri_…`)를 복사.
2. **웹훅 만들기**
   - URL: `https://getdocpulse.com/api/webhooks/paddle`
   - 이벤트: `subscription.created`, `subscription.updated`, `subscription.canceled`,
     `subscription.paused`, `subscription.resumed`, `transaction.completed`,
     `transaction.payment_failed`
   - 서명 시크릿(`pdl_whsec_…`)을 복사 → `PADDLE_WEBHOOK_SECRET`
3. **API 키**
   - Paddle 대시보드 → Developer tools → Authentication → API key → `PADDLE_API_KEY`
   - 이 키가 있으면 "Upgrade" 버튼이 **워크스페이스 id를 담은 트랜잭션을 서버에서 생성**합니다.
     결제가 끝나면 웹훅의 `custom_data.workspace`로 그 워크스페이스가 자동으로 Pro가 됩니다.
     (키가 없으면 `CHECKOUT_URL_PRO` 정적 링크로 대체되고, 고객은 라이선스 키를 입력해야 합니다.)
4. **환경변수 등록** (Render → Environment)

| 변수 | 값 | 없을 때 동작 |
|---|---|---|
| `PADDLE_WEBHOOK_SECRET` | `pdl_whsec_…` | 웹훅이 503으로 거부됨(구독이 켜지지 않음) |
| `PADDLE_API_KEY` | Paddle API 키 | 정적 결제 링크로 폴백 |
| `PADDLE_PRICE_ID_PRO` | 월간 price id | `CHECKOUT_URL_PRO` 사용 |
| `PADDLE_PRICE_ID_PRO_YEARLY` | 연간 price id | 위와 동일 |
| `PADDLE_API_BASE` | 기본 `https://api.paddle.com`, 샌드박스는 `https://sandbox-api.paddle.com` | 기본값 |
| `CHECKOUT_URL_PRO` | Paddle 체크아웃 링크(정적) | "Checkout opens shortly" 안내 |
| `CHECKOUT_URL_PRO_YEARLY` | 연간 링크 | 위와 동일 |
| `DOCPULSE_LICENSE_SECRET` | 임의의 긴 문자열 | 서버가 자동 생성해 `billing.json`에 보관 (값을 고정하려면 지정) |
| `DOCPULSE_ADMIN_TOKEN` | 임의의 긴 문자열 | 운영자 API가 404 (기본 비활성) |
| `RESEND_API_KEY` | Resend API 키 | 메일 알림 채널이 "설정 안 됨"으로 표시 |
| `RESEND_API_BASE` | 기본 `https://api.resend.com` | 기본값 |
| `DOCPULSE_MAIL_FROM` | `DocPulse <alerts@getdocpulse.com>` | SMTP_FROM 사용 |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `SMTP_FROM` / `SMTP_STARTTLS` | SMTP로 보낼 때 | Resend 없으면 메일 비활성 |
| `DOCPULSE_DATA_DIR` | 예: `/var/data` | `프로젝트/data` (재시작 시 휘발 가능) |
| `PADDLE_WEBHOOK_SECRET` 없이 `LEMONSQUEEZY_WEBHOOK_SECRET` | 기존 LS 스토어 유지 시 | LS 웹훅은 사용 안 함 |

5. **샌드박스로 한 번 결제해 보기**
   - `PADDLE_API_BASE=https://sandbox-api.paddle.com`, 샌드박스 price id, 샌드박스 웹훅 시크릿으로 위 과정을 반복.
   - 결제 → `/app`의 Plan 카드가 PRO로 바뀌고, 4번째 링크가 생성되는지 확인.
   - 고객 포털 링크로 해지 → 기간 만료일까지 Pro 유지 후 Free로 떨어지는지 확인.

## 5. 운영자 API (수동 처리용)

`DOCPULSE_ADMIN_TOKEN`을 설정하면 아래가 열립니다. 모두 `Authorization: Bearer <토큰>` 필요.

| 요청 | 용도 |
|---|---|
| `GET /api/admin/subscriptions` | 구독 목록 + 발급된 라이선스 키 + 활성화된 워크스페이스 |
| `POST /api/admin/grant` `{workspace, days, email, note}` | 정적 결제 링크로 산 고객, 환불 보상, 체험 연장 등을 수동 부여 |

## 6. 고객이 Pro를 켜는 3가지 경로

1. **자동(권장)**: `PADDLE_API_KEY` 설정 → Upgrade 클릭 → 결제 → 웹훅이 `custom_data.workspace`로 자동 활성화.
2. **라이선스 키**: 결제 영수증/안내 메일의 `DP-XXXXX-XXXXX-XXXXX`를 팝업의 "I have a license key" 또는 대시보드 "Have a key?"에 입력. **좌석 2개**(예: 대시보드 1 + 다른 PC 확장 1)까지 활성화되고, 해제하면 자리가 비워집니다.
3. **수동 부여**: 정적 결제 링크로 결제한 고객은 `POST /api/admin/grant`로 기간을 부여하거나, 영수증의 구독 id를 확인해 키를 안내.

## 7. 비용과 인프라

| 항목 | 금액 | 비고 |
|---|---|---|
| Paddle 가입·월 이용료 | **$0** | 성공할 때만 5% + $0.50 |
| 정산 최소 금액 | $100 | 매월 1일 집계, 15일까지 지급 |
| Render 무료 플랜 | $0 | 15분 무활동 시 슬립, **재시작하면 디스크 데이터 소실 위험** |
| Render Starter + 디스크 | 약 $7/월 + $0.25/GB | `render.yaml`에 `disk:`를 추가하고 `DOCPULSE_DATA_DIR=/var/data` 지정 |
| 도메인 | `getdocpulse.com` 1년차 $10.81 (갱신 $11.81) | 이미 확보 |

> **유료 고객이 생기면 Render 유료 플랜 + 디스크(약 $7.25/월)로 올리는 것을 권장합니다.** 무료 플랜은 슬립 후 재시작 때
> 메모리 데이터가 사라져, 이미 보낸 추적 링크가 열리지 않을 수 있습니다. (JSON 영속화는 구현되어 있으나 디스크가 휘발성이면 함께 사라짐.
> 무료로 유지하려면 Neon/Supabase 같은 무료 DB로 옮기는 작업이 한 번 더 필요합니다.)

## 8. 알아 둘 한계 (지금 상태)

| 항목 | 내용 |
|---|---|
| 계정/로그인 없음 | 워크스페이스 id는 브라우저가 생성해 `chrome.storage`/`localStorage`에 보관. 기기를 바꾸면 라이선스 키로 다시 활성화(자리 1개 사용) |
| 좌석 = 브라우저 | 확장 1 + 대시보드 1 = 2자리. 브라우저 저장소를 지우면 자리가 남은 채로 새 자리를 쓰게 되므로, 그때는 운영자 API로 정리 |
| 서버 Free 제한 | 워크스페이스당 활성 링크 3개. 삭제(revoke)하면 자리가 다시 남 |
| 공용 데모 워크스페이스 | 헤더 없이 접근하면 항상 `demo`(쇼케이스)로 처리되어 무제한. 실제 사용자는 항상 자기 워크스페이스 헤더를 보냄 |
| 이메일 알림 | Resend 또는 SMTP 설정 시에만 동작. 미설정이면 Slack/Discord만 사용 가능 |
| 결제 화면 언어/통화 | Paddle 체크아웃이 처리(USD 표시) |
