# DocPulse 도메인 후보 · 가격 · 배포 준비 (2026-12-15 확인)

> **갱신(2026-12-15)**: 실제 구매는 **`getdocpulse.com` 1개만**(US$10.81) 했고, 추적 링크는
> `https://getdocpulse.com/r/<token>` 형식으로 출력됩니다. 아래 `dpulse.link` 관련 가격은
> 그때의 비교 기록이며 사지 않았습니다.

> 확인 방법: Porkbun(porkbun.com) 실제 검색·장바구니 화면에서 후보별 등록 가능 여부와 가격을 직접 확인했고,
> 금액은 Porkbun 공개 가격 API(`/api/json/v3/pricing/get`)와 장바구니 총액 화면으로 교차 확인했습니다.
> **결제·회원가입은 하지 않았습니다.** (승인 전 단계)

## 1. 결론 — 1순위 추천

| 항목 | 내용 |
|---|---|
| 도메인 | **getdocpulse.com** |
| 1년차 결제 총액 | **$10.81** (기본 $11.81 − 쿠폰 `AWESOMENESS` $1, 장바구니 실측) |
| 쿠폰 없이 | $11.81 (ICANN 수수료 포함, "Hidden Fees: none") |
| 2년차 갱신 | **$11.81 / 년** (장바구니 "est. renewal $11.81") |
| 등록 기관 | Porkbun (At Cost 요금제) |
| 포함 | WHOIS 개인정보 보호, SSL 인증서, DNS 관리, URL/메일 포워딩, API, Link-in-Bio (추가 비용 없음) |
| 함께 사면 좋은 것 | **dpulse.link** $7.72/년 (제품 코드가 이미 `dpulse.link/<token>`을 추적 링크로 출력 → 두 개 합계 **$18.53** 실측) |

**추천 이유** — `.com`은 B2B 제안서를 받는 고객이 가장 신뢰하는 TLD이고, `get+제품명.com`은 SaaS에서 가장 흔한 정상 패턴입니다. 첫해 $10.81, 갱신도 $11.81로 고정이라 `.io`(첫해 $28.12 → 갱신 $51.80)나 `.app`(첫해 $8.75 → 갱신 $14.93)보다 3년 총액이 훨씬 쌉니다. WHOIS 프라이버시·SSL이 무료 포함이라 숨은 추가 결제가 없습니다.

## 2. 후보 비교 (모두 2026-12-15 Porkbun 실측, USD)

| # | 도메인 | 등록 가능 | 1년차 | 갱신(2년차) | 비고 |
|---|---|---|---|---|---|
| 1 | **getdocpulse.com** | ✅ | $11.81 (쿠폰 시 **$10.81**) | $11.81 | 1순위 추천 |
| 2 | usedocpulse.com | ✅ | $11.81 | $11.81 | "Use DocPulse" — 동작 중심 |
| 3 | trydocpulse.com | ✅ | $11.81 | $11.81 | 체험 유도형, 살짝 가벼운 인상 |
| 4 | docpulsehq.com | ✅ | $11.81 | $11.81 | 이름 유지 + hq. 이메일 주소용으론 무난 |
| 5 | docpulseai.com | ✅ | $11.81 | $11.81 | AI 강조. 단, 제품은 AI 추적이 아니라 열람 추적 |
| 6 | docpulses.com | ✅ | $11.81 | $11.81 | 복수형 |
| 7 | getdocpulse.app | ✅ | $8.75 | $14.93 | 첫해만 쌈, 갱신 비쌈 |
| 8 | getdocpulse.dev | ✅ | $8.75 | $12.87 | 개발자향 인상 |
| 9 | **dpulse.link** | ✅ | $7.72 | $7.72 | 제품 코드가 출력하는 바로 그 짧은 주소 |
| 10 | docpulse.link | ✅ | $7.72 | $7.72 | 짧은 링크 대안 |
| 11 | getdocpulse.net | ✅ | $12.52 | $12.52 | .com 대체로는 약함 |

### 등록 불가(이미 사용 중)

| 도메인 | 상태 |
|---|---|
| docpulse.com | 사용 중 — 인도 병원·클리닉 관리 SaaS "Docpulse" (docpulse.com) |
| docpulse.io | 소유자 있음 (인수 시 $51.80 이전 비용) |
| docpulse.app / .dev / .co / .net | 이미 등록됨 |
| dpulse.com / dpulse.io | 이미 등록됨 |
| pulsedoc.com | 마켓플레이스 매물 $3,995+ |

> ⚠️ 이름 자체(`DocPulse`)는 인도 의료 SaaS가 이미 쓰고 있습니다. 업종(의료 vs 제안서 추적 SaaS)이 달라 일반적으로 문제되진 않지만, 미국에서 상표 출원·유료 광고를 본격적으로 할 계획이면 상표 검색(USPTO TESS)을 한 번 해보시는 게 안전합니다. 이름을 바꿀 생각이 있으면 지금이 도메인 사기 가장 좋은 시점입니다.

## 3. 결제 조건 (Porkbun)

| 항목 | 확인 결과 |
|---|---|
| 회원가입 | **필요** — 장바구니의 "Continue"가 `Create Account / Login`으로 연결됨 (이메일+비밀번호, 이메일 인증) |
| 결제 수단 | Visa / Mastercard / Amex / Discover / Diners Club / **JCB**, Alipay, Google Pay, Amazon Pay, PayPal(자동결제 불가), USDC, 미국 ACH |
| 세금·수수료 | 장바구니에 `Hidden Fees: none`, 표시 총액 = 결제 총액(ICANN 수수료 포함). 별도 세금 줄은 결제 단계 전까지 보이지 않음 |
| 환불 | 장바구니 경고문은 **"NO REFUNDS / NO EXCEPTIONS"**. 다만 고객센터 문서상 대부분 TLD는 등록 후 **96시간(4일) 유예** 안에 계정에서 삭제하면 환불되며 **환불 수수료 5%** 가 붙습니다(.com 해당, TLD별 예외 있음) |
| 자동 갱신 | 기본 꺼짐/켜짐 선택 가능. 갱신가는 "추정치(est. renewal)"로 표시되며 시장가에 따라 변동될 수 있음 |
| 개인정보 | WHOIS 프라이버시 무료 기본 적용 → 등록자 주소·전화는 공개되지 않음 |

> 한국 발급 카드로 결제하면 카드사 해외이용 수수료(보통 1~2%)와 환율이 별도로 붙습니다. $10.81 기준 대략 1,500~1,600원대 + 수수료 수준입니다.

**결제 직전에 필요한 것 (사장님 승인 사항)**
1. Porkbun 계정 생성에 쓸 이메일 — `jeongnampapa@gmail.com` / `blacklabel.j@gmail.com` 중 어느 것?
2. 등록자 정보(이름·주소·전화) — WHOIS 비공개라 실제로는 결제·세금 확인용으로만 쓰입니다. 사업자 정보로 넣을지, 개인 정보로 넣을지.
3. **결제 카드** — 현재 vault에 저장된 카드가 0건입니다. 카드 등록 카드(input)로 한 장 받아 두면 승인 후 바로 결제할 수 있습니다.
4. 최종 금액: **getdocpulse.com 단독 $10.81** 또는 **+ dpulse.link 포함 $18.53** (2026-12-15 기준).

## 4. 호스팅 — Render 무료 플랜 (1안)

| 항목 | 내용 |
|---|---|
| 서비스 | Render Web Service, **Free** 인스턴스 (0.1 CPU / 512 MB) |
| 비용 | **$0** — 워크스페이스 750 인스턴스시간/월, 커스텀 도메인 + 무료 TLS 포함 |
| 제약 | 15분 무트래픽 시 슬립(첫 접속 30~60초), 디스크 영구 저장 없음, 인스턴스 1개 |
| 궁합 | 이 데모는 상태가 메모리에만 있고 표준 라이브러리만 쓰므로 무료 플랜에 그대로 맞습니다. 슬립 후 재시작하면 시드 데이터로 리셋되는데, 이는 로컬 `python3 web/server.py` 재시작과 같은 동작입니다. |
| 대안 | Railway(약 $5/월, 항상 켜짐) · Fly.io · Cloudflare Pages는 정적 페이지만 가능해 이 API(SSE·POST)에는 부족 |

### 이미 반영해 둔 코드 변경 (검증 완료)
- `web/server.py`: `PORT` 환경변수와 `DOCPULSE_HOST`(기본 `127.0.0.1`)를 읽도록 수정 — Render가 주는 포트에 0.0.0.0으로 바인딩. 로컬 기본값은 그대로라 기존 동작 불변.
- `render.yaml`, `requirements.txt` 추가 (Blueprint 한 번으로 배포).
- 검증: `PORT=9123 DOCPULSE_HOST=0.0.0.0 python3 web/server.py` 로 띄워 `/`, `/app`, `/r/<token>`, `/api/stream`, `/api/stats` 모두 200 확인. 기존 테스트 `python3 tools/verify.py` → **76/76 checks passed** 유지.

### 배포까지 남은 단계
1. **GitHub 저장소 만들기 + 이 폴더 푸시** — 사장님 GitHub 연결은 이미 되어 있어 바로 가능하지만, 코드를 외부에 올리는 일이라 확인 후 진행하겠습니다. (공개/비공개 선택 필요)
2. Render → New → Blueprint → 저장소 선택 → `render.yaml` 자동 인식 → Deploy. `*.onrender.com` 주소가 즉시 생김.
3. 구매한 도메인 연결: Render 서비스 → Settings → Custom Domain에 `getdocpulse.com`(과 `www`) 추가 → Porkbun DNS에 Render가 알려주는 A/CNAME 레코드 입력 → TLS 자동 발급(수 분).
4. 확장 프로그램 API 주소 변경 (`127.0.0.1:8787` → 새 도메인) 3곳:
   - `extension/popup.js` 의 `const API`
   - `extension/background.js` 의 `const API`
   - `extension/manifest.json` 의 `host_permissions`
5. (선택) 결제를 실제로 받으려면 Stripe Payment Link 연결 — README의 "Not built yet" 항목.

## 5. 한 줄 요약

> **getdocpulse.com을 $10.81(쿠폰 적용, 갱신 $11.81/년)에 등록하는 것이 가장 가성비 좋은 선택입니다.** 결제만 사장님 승인으로 남아 있고, 호스팅은 Render 무료 플랜으로 $0에 올릴 수 있게 코드와 설정을 미리 준비해 두었습니다.
