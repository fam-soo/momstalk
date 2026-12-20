# HANDOFF — 사주 성향 노트 기능 (+ 보안·개인정보 정비)

최종 갱신: 2026-12-21 · **방향 전환: 사주 기반 학원 추천 앱으로 홍보, 사주 전체 공개**(현재 가입자는 지인뿐 → 홍보 전까지 운영에서 테스트). 7장 ①~⑦ + 9장 추가 범위 구현, 브랜치 `feature/saju-beta-gate` PR. **다음: PR 머지 → Render `SAJU_ENABLED=true` → 운영 직접 테스트**

새 세션은 이 문서 → 7장 계획 → [SAJU_LEGAL_REVIEW_v1.md](SAJU_LEGAL_REVIEW_v1.md) → [SAJU_RULESET_REVIEW_v1.md](SAJU_RULESET_REVIEW_v1.md) → 필요 시 [SAJU_DESIGN_v0.2.md](SAJU_DESIGN_v0.2.md) 순서로 읽고 시작한다.

## 0. 별도 작업 현황

| 항목 | 상태 | 다음 |
| --- | --- | --- |
| 레거시 SMS 가입·개발용 캡처 API 차단 | PR #2 머지·배포 | — |
| 회원 탈퇴 = 개인정보 즉시 삭제 | PR #3 머지·배포(웹 포함) | 기존 탈퇴자 정리 SQL **PR #6 열림** — 사용자가 Supabase에서 미리보기→ROLLBACK→COMMIT 실행 후 머지. `/auth/refresh` 정지 계정 검사 검토 |
| Vercel 웹 배포 | 해결(새 토큰 1년, 2027-12 만료 전 갱신) | 기존 무기한 Access token 3개 삭제(사용자) |
| 요청 제한 Redis | **해결**: Render `REDIS_URL`이 `localhost`였음 → Upstash(싱가포르, TCP `rediss://`)로 교체. 1분 30회 제한에서 429 확인 | — |
| 요청 제한 X-Forwarded-For 위조 우회 | **확인됨**(위조 헤더 40건 모두 통과). 사용자와 검토 후 **보류**(카카오 계정 제한이 별도로 있어 위험 중간 이하) | 나중에: 로그인 필요 API는 사용자 ID 기준 제한으로 전환(헤더 구조 몰라도 됨). Redis 연결 실패 시 경고 로그 추가 |
| 테스트·로컬 Docker | PR #5 머지: conftest 복구, `.dockerignore`, compose backend 로컬 DB 고정 | `admin` compose 서비스 로컬 DB 고정 여부(사용자 결정) |
| 학교 검색 `q=` 500 | '동'으로 끝나는 검색어가 DB에 없을 때 NEIS 폴백에 `q`만 넘기면 500. 관리자 화면만 사용 | 별도 수정 |
| 개인정보처리방침 전면 수정 | 실제와 다름. 사주 베타의 선행 조건(법률 검토 A2). **Render 리전 = 싱가포르 확인(2026-12-21)**. 국외 이전 조항 초안에 Render·Upstash(둘 다 싱가포르) 반영 — `SAJU_CONSENT_DRAFT.md` 3장 | Supabase·Vercel·Firebase 리전 확인(사용자) → 처리방침 전체 초안 → `privacy_screen.dart` 반영 |

검증 환경: `momstalk-py312-test` Docker 이미지(Python 3.12 + requirements, 코드·.env 미포함)에 `backend/`를 마운트해 `python -m pytest -q`. 2026-12-21 기준 main 전체 **103 passed**.

## 0-1. 2026-12-21 추가 결정(사용자)

| 항목 | 결정 |
| --- | --- |
| 공개 범위 | 사주 기능 **모든 사용자 공개**. 홍보 시점까지 테스트 용도. 공개는 Render `SAJU_ENABLED=true`(사용자) |
| 하단 탭 | 3번 '인기' → '사주'(saju_enabled일 때). 인기글은 지역 탭 '인기순'(=/posts/hot 기준) |
| 첫 접속 | 로그인 전 메인(지역 탭 미리보기)에 '사주로 보는 우리 아이 학원 추천' 히어로 + '사주 조회하기' → 비로그인이면 로그인 안내. 로그인 후 사주 탭으로 이동 |
| 자녀 등록 | 사주 탭에서 **별칭 + 생년월일시만** 입력 → '미인증 자녀'(0046 `is_verified=false`, `nickname`). 학교급·학년은 앱이 생년월일로 추정. 알림장 인증 승인 시 미인증 자녀를 인증 자녀로 승격(사주 노트 유지). 게시판 권한은 기존대로 알림장 인증 후 |
| 법정대리인 | 체크박스 자기 확인만, 별도 확인 절차 없음(사용자 위험 감수 결정). 실명·주민번호·전화번호 받지 않음 |
| 진로 참고 | 성향별 직업군(전통 해석)·과목·학습 방식(진도형/심화형/다지기형, 자체 설계). 선행은 단정 없이 학습 방식으로만. 출처(source_ref) 전부 null → 명리 상담가 검수 1순위 |
| 고지(P-5) | "간단한 규칙으로 계산한 사주 기반 참고용 해설이며 과학적으로 검증되지 않았어요. 학습·진로 결정은 아이와 충분히 이야기해 정해 주세요." |
| 처리방침 | 앱 화면(`privacy_screen.dart`) 실제 처리대로 재작성. 위탁사 리전: Render·Upstash·Supabase·Vercel·Firebase·Gemini 모두 싱가포르(사용자 확인 2026-12-21). Gemini는 "싱가포르 등"으로 표기 |
| 자료 조사 | `SAJU_RESEARCH_LITERATURE_v1.md`: 고전 조문 ID 연결은 가능, 사주–성격·진로 실증 근거 없음 |

**남은 일(이 PR 이후)**
- Render `SAJU_ENABLED=true` 설정 후 운영 테스트(사용자). 화면은 `flutter build web`·analyze만 통과, 브라우저 실사용 확인 안 함
- 미인증 자녀 승격은 학교급·학년이 정확히 같을 때만(형제 오인 방지). 안 맞으면 새 자녀가 생기고 미인증 자녀는 남음 → 사용자가 직접 합치는 UI는 없음
- ~~5명 한도 경합~~·~~지역 미선택 추천~~·~~요청 제한 사용자 기준~~·~~학교 검색 500~~ → `fix/saju-backlog` PR에서 처리(학원 추천 지역 1개 이상 필수, 서울 밖은 직접 입력)
- 알림장 승인·초대 경로는 5명 한도 검사 없음(기존 문제, 낮음). NEIS 장애 시 학교 검색이 '결과 없음'으로 보임(서버 경고 로그만). '동' 검색어는 NEIS 전체 조회 후 주소 필터라 느릴 수 있음
- 진로 참고 직업군 출처(source_ref) 비어 있음 → 명리 상담가 검수
- `consent_version` `-draft` 제거(문구 확정 시)
- 전체 마이그레이션을 빈 DB에 처음부터 적용하면 초기 마이그레이션(posts 테이블 없음)에서 실패 — 기존 문제, 0046 자체는 Postgres에서 up/down 확인

## 1. 목적

맘스토크 자녀 프로필에 사주 기반 '성향 노트'를 붙이고, 학원 추천 설문에 '사주 참고' 힌트 칩을 보여준다. 정식 출시 때 메인 배너로 유입 경로를 만든다.

## 2. 현재 상태

| 단계 | 상태 | 산출물 |
| --- | --- | --- |
| 설계서 v0.2 | 완료 | `docs/SAJU_DESIGN_v0.2.md` |
| 동의 문구·처리방침 추가 조항 | 초안 + **1차 법률 검토 완료(자문 아님)** | `SAJU_CONSENT_DRAFT.md`, `SAJU_LEGAL_REVIEW_v1.md` |
| 만세력 엔진 | 완료 | `backend/app/services/saju/manseryeok.py` |
| 규칙표 v1 | 초안 + **1차 명리 검수 완료(전문가 검수 아님)** — 필수 수정 반영 시 확정 가능 | `SAJU_RULESET_v1.md`, `SAJU_RULESET_REVIEW_v1.md` |
| 명리 공개 자료 조사 | 완료 — 아동용 성향 라벨로 바로 쓸 공개 데이터 없음(대부분 성인 운세·라이선스 없음). 교차 검증용만 있음(openfate-ai/bazi-engine: 코드 MIT·데이터 CC BY 4.0). 권고: 규칙마다 근거 유형·고전 조문 ID 표기 + 명리 상담가 1명 유료 서면 검수, 피드백은 불쾌·거부 신호 수집용. 새 의존성 추가 시 사전 공지 | `SAJU_RULESET_SOURCES_REVIEW.md` |
| 예시 화면 | **사용자 승인(2026-12-21)** | 캔버스 링크(8장) |
| 백엔드(모델·0045·API) | **main 머지·배포**(PR #1·#4). 운영에서 `/api/v1/saju` 404·문서 비노출 확인. 0045 적용은 Render 배포 로그로 확인 필요 | `/api/v1/saju`, `child_saju_profile` |
| Flutter | 미착수 — 7장 계획 승인됨 | |

## 3. 확정된 결정

| 항목 | 결정 |
| --- | --- |
| 1차 범위 | 사주 등록, 명식 카드 간소, 성향 노트, 설문 힌트. AI 상세 해설·후기 해금은 2차 |
| 설문 연결 | 미리 선택하지 않고 힌트 칩. 보호자가 눌러야 반영 |
| 홍보 | 사전 예고 배너 없이 **정식 출시 때** 메인 진입 배너. 효능·정확성 표현 금지(법률 검토 A4) |
| 공개 전 테스트 | 기능 플래그는 끈 채 **베타 허용 계정 목록**에만 노출 |
| 만세력·절기·자시·지원 범위 | 이전 결정 유지(설계서 참조) |
| 개인정보 | 원본 생년월일시는 계산 후 폐기, 네 기둥은 개인정보로 취급 |
| AI | Gemini 유료(학습 미사용). 2차에서 국외 이전 **별도 동의** 받기(법률 검토 Q3) |

## 4. 1차 검토에서 나온 필수 조치

**법률(베타 공개 조건, AI 해설 제외 시)**
1. 처리방침을 실제와 맞게 수정(Render·Supabase·Vercel·Firebase 위탁, 국외 이전, 14세 미만 조항)
2. 법정대리인 확인 방법 추가(문자·이메일 통지) 또는 118 상담에서 현 방식 충분 확인 — 사용자
3. 사주 등록 대상 **14세 미만**으로 제한 — **구현(2026-12-21)**: 양력 환산 생일 기준 만 14세 이상이면 422, 저장 안 함
4. 동의 철회 시 동의 기록도 함께 삭제(구현·처리방침 일치), `consent_version` 확정 — 구현은 원래 함께 삭제(같은 행). 처리방침 초안 문구를 "철회 시 즉시 삭제"로 고침. **`consent_version`은 화면 문구 확정 후 `-draft` 제거**(남음)
5. ~~Render 리전 확인 — 한국 외면 동의 문구의 "외부 전송 안 함"을 고침(A1)~~ **완료(2026-12-21)**: 싱가포르 확인. 동의 초안 1장 표를 "처리 위치(국외 포함)"로 고치고, 화면 문구에 '처리 장소' 행 추가, 처리방침 국외 이전 조항에 Render·Upstash(싱가포르) 포함. Supabase·Vercel·Firebase 리전은 "확인 필요"로 남김

**명리(규칙표 v1 확정 조건)** — 상세는 `SAJU_RULESET_REVIEW_v1.md`
- GK-1: 격 판정 시 子·卯·酉 여기 제외 → 엔진과 `docs/saju-verification/simulate_ruleset_v1.py` **두 곳** 수정 후 시뮬레이션·테스트 재실행
- S-1 근거 템플릿, 근거 문구는 십성명 대신 쉬운 말 우선
- T-겁재·T-편인 문구 순화, H-1 표시 문구, E-3 안내 구간(23:30~00:32) 확대
- 금지어 보강(P-1~3·5), P-7(성별·배우자 해석 금지) 신설
- 문서·구현 불일치 7건(금지어 목록, yaml→json 표기, E-2 근거 ID, H-6 선택 순서)

## 5. 다음 할 일 (우선순위)

1. **백엔드 선행**(7장 ①~③)
2. **Flutter**(7장 ④~⑦)
3. 베타 계정으로 운영에서 직접 테스트
4. 법률 조건 충족 → 플래그 켜고 메인 배너 공개
5. 2차: AI 해설·후기 해금(Q3·Q6·Q7 반영)

## 6. 주의사항

- 운영 DB에는 직접 접속하지 않는다(조직 규칙). 운영 데이터 작업은 SQL을 만들어 사용자가 Supabase에서 실행
- 법률·명리 검토는 1차(비전문가) 수준. 전문가 확인 필요 항목은 각 검토 문서에 따로 있음
- 작업 트리의 `PRODUCT_SPEC.md` 수정, `ACADEMY_RECOMMEND_PROGRESS.md`는 사주 이전부터 있던 변경. 섞지 않음
- `backend/scripts/`는 .gitignore 대상 → 검증 스크립트는 `docs/saju-verification/`, 운영 SQL은 `docs/ops/`

## 7. Flutter 개발 계획 (2026-12-21 승인)

```
[백엔드 선행]                                [Flutter]
① /auth/me 에 saju_enabled 추가              ④ features/saju/ 화면 3개(소개·입력+동의·성향 노트)
   + SAJU_BETA_USER_IDS(베타 허용 계정)       ⑤ 진입점: 내 정보 > 자녀 카드 '성향 노트' 버튼
② 14세 미만 제한, 철회 시 동의 기록 삭제      ⑥ 학원 추천 설문 3단계 힌트 칩
③ 명리 필수 수정(4장)                         ⑦ 메인 배너(만들어 두고 정식 출시 때 켬)
```

**① 기능 노출 판단**: 지금 클라이언트는 켜짐 여부를 알 방법이 없다. `SAJU_ENABLED or user.id in SAJU_BETA_USER_IDS`를 `/auth/me`의 `saju_enabled`(추가 필드, 하위 호환)로 내려주고, `/api/v1/saju` 라우터의 404 판단도 같은 기준으로 바꾼다. 비노출 상태의 OpenAPI 문서 처리 유지.

**앱 구조(조사 결과)**
- Riverpod 2.x + go_router. 라우트는 `mobile/lib/core/router.dart` 한 곳(탭 밖 화면은 `parentNavigatorKey: rootNavKey`, 예: 121행 `/academy/recommend`). 정적 경로를 파라미터 경로보다 앞에
- feature 계층 없음: 화면 State에서 `dioProvider`(`core/api_client.dart` 56행, Bearer·401 refresh)로 직접 호출, 응답은 `Map<String,dynamic>`. provider 예시 `core/user_profile_provider.dart`
- 자녀: `GET /auth/me`의 `children`·`active_child_id`. 목록 UI `features/profile/screens/profile_screen.dart` 574행 `_ChildrenSection`
- 추천 설문: `features/academy/screens/academy_recommend_screen.dart` — `_step` 0~5, step 3은 407행 `_stepTraits()`(`management_need`, `desired_style`), 요청 본문 148~166행에 `saju_hint_fields` 추가. 허용 값 검사는 `backend/app/schemas/academy.py` 162~170행
- 메인: 홈 화면 없음, 시작 경로 `/region`. 앱 공통 배너 자리 `router.dart` 415~424행 `_MainShell`, 학원 탭 배너 `academy_screen.dart` 616~625행
- 테마 `core/theme.dart`(seed `#4A90D9`, Noto Sans KR), 공용 위젯 `core/info_banner.dart`
- 테스트: `mobile/test`는 빈 테스트뿐, CI는 `flutter build web`만 실행(analyze·test 없음)
- 목업 모드 `core/mock_interceptor.dart`에 사주 응답 없음 — 필요 시 추가

**사주 API**(로그인 필요, 다른 사람 자녀는 404, 스키마 `backend/app/schemas/saju.py`)

| 메서드·경로 | 요청 | 응답 |
| --- | --- | --- |
| POST `/saju/children/{id}/profile` | year·month·day, is_lunar, is_leap_month, hour?(없으면 시각 모름), minute, time_period?(am/pm/unknown), province?, agree_collection·is_legal_guardian(둘 다 true) | `needs_time_period`가 true면 저장 안 함 → 오전·오후 물어 재요청. 아니면 `profile` |
| GET 같은 경로 | — | pillars, month_undetermined, year_month_candidates, five_elements, traits[], survey_hints[{field,value}], message, has_detail, disclaimer, engine_version, rule_set_version (없으면 404) |
| DELETE 같은 경로 | — | 204(동의 철회) |

## 8. 링크 (claude.ai, 비공개)

| 이름 | 용도 | 링크 |
| --- | --- | --- |
| 설계 공유 페이지 | v0.2 요약, 엔진 검증, 결정 상태 | https://claude.ai/artifact/Sf2j7Di1NX2Jx7AzDsAcEW |
| 예시 화면 캔버스(**승인됨**) | 화면 4개 프로토타입 — Flutter 구현 기준 | https://claude.ai/artifact/XssYFFf8gkJdsLd1aKtVLk |
