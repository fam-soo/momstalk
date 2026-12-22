# HANDOFF — 사주 성향 노트 기능 (+ 보안·개인정보 정비)

최종 갱신: 2026-12-21 (세션 종료) · **사주 기능 운영 공개 완료** — PR #8·#9 머지, Render `SAJU_ENABLED=true` 설정, 운영에서 사주 API·문서 노출과 웹 배포 성공 확인. 현재 가입자는 지인뿐이라 홍보 전까지 운영에서 테스트. **다음: 운영 직접 테스트(5장) → 사용자 확인 대기 항목 처리**

새 세션은 이 문서(0-1·5장 우선) → [SAJU_LEGAL_REVIEW_v1.md](SAJU_LEGAL_REVIEW_v1.md) → [SAJU_RULESET_REVIEW_v1.md](SAJU_RULESET_REVIEW_v1.md) → 필요 시 [SAJU_DESIGN_v0.2.md](SAJU_DESIGN_v0.2.md) 순서로 읽고 시작한다.

## 0-0. '두 겹' 설계로 사주 노출 순화 (2026-12-22 사용자 결정 → **구현 완료, PR 열림·운영 확인 전**)

배경(사용자·보호자 피드백): 사주를 앞세우면 중립·회의적 부모가 처음부터 이탈하고, 너무 숨기면 흔한 성향 검사 앱처럼 보이거나 나중에 드러날 때 기만으로 보인다. → 기본은 '기질/성향', 명리는 선택해서 보는 안쪽 겹.

```
[바깥 겹: 모든 부모]                               [안쪽 겹: 원하는 부모만]
첫 화면 "우리 아이 기질에 맞는 학원 찾기"
  └ 입력: 생년월일시 + 동의 (한 줄: "태어난 날·시간을 동양 명리 방식으로 풀어 본 참고용 기질이에요")
  └ 결과 "우리 아이 기질"(가능성 표현, 같은 한 줄 고지) ──▶ [사주 명리 관점으로 자세히 보기]
  └ 학원 비교 순서: ①기질 적합 ②거리 ③수업 방식 ④강사 스타일 ⑤후기 … ⑥가격     명식·오행·십성·근거(현 노트 내용)
```

| 영역 | 할 일 |
| --- | --- |
| 문구 | 하단 탭 '사주' → **'성향'**(사용자 결정). 비로그인 히어로 "사주로 보는…" → "우리 아이 기질에 맞는 학원 찾기". 결과 제목 "우리 아이 기질", 단정 배제·가능성 중심("~일 수 있어요") |
| 명리 고지 | **입력 화면과 결과 화면에 한 줄씩** "태어난 날·시간을 동양 명리 방식으로 풀어 본 참고용 기질" 표시(사용자 결정). 동의 화면 문구는 유지(숨기지 않음 → 기만 논란 방지, 법률 검토 원칙) |
| 안쪽 겹 | 명식 4기둥·오행·십성·근거·'사주' 용어는 '사주 명리 관점으로 자세히 보기'를 눌렀을 때만. 선택은 기기에 기억(다음부터 펼침) |
| 학원 비교 | 추천 결과 카드 맨 위 '기질과 맞는 점', 그다음 거리·수업 방식·강사 스타일·후기, 가격은 맨 아래. 추천 근거를 사주만으로 두지 않음. `academy_ai_service` 비교 설명 프롬프트에 기질 라벨(라벨만, 생년월일·명식·별칭 제외)을 넣고 위 순서로 쓰게 함. 생성문 금지어 검사, 실패 시 규칙 문장 |
| 채널별 문구 | 링크 `?v=myeongri`면 히어로를 "사주 명리로 보는 우리 아이 기질"로(명리 친화 채널용), 기본은 기질 문구 |
| 서버 문구 | `rule_set_v1.json`의 disclaimer·career notice·근거 템플릿에서 '사주' 단어 노출 위치 점검(바깥 겹엔 '기질', 안쪽 겹·동의엔 명리 명시). 금지어·P-1~7 유지 |

| **14세 이상 허용**(사용자 결정 2026-12-22) | 만 14세 미만 제한(`profile_service.is_under_age_limit`, 앱 `_validateBirth`) 제거. 지원 범위는 만세력 범위(1962~2050) 그대로. **동의 분기**: 만 14세 미만은 기존 '법정대리인 동의' 체크, 만 14세 이상은 "정보 주체(자녀 본인)의 동의를 받았어요" 체크로 바꿈(법률 검토 A3: 14세 이상은 법정대리인 동의 특례 대상 아님 → 본인 동의 원칙). 서버 스키마에 동의 유형 필드 추가 검토, `consent_version` 갱신, 처리방침 6장·동의 초안 문구 수정. 학년 추정은 고3 초과면 학교급 없이 등록(기존 동작). 진로 참고·설문 힌트는 나이와 무관하게 동일 |

작업 브랜치: `feature/temperament-two-layer` → PR 1개(사용자 결정).

**구현 결과(2026-12-22)**
- 동의 유형은 `consent_version`에 접미사로 저장(사용자 결정, DB 마이그레이션 없음): `saju-consent-v2-draft-guardian` / `-subject`. 서버가 생년월일로 필요한 유형을 정하고, 앱이 보낸 `consent_basis`가 다르면 422. 구버전 앱(`is_legal_guardian: true`만 전송)은 guardian으로 처리 → 만 14세 미만은 그대로 동작
- AI 비교 설명에는 기질 라벨(학습 방식 이름)만 보냄. **v2 동의 노트만**(v1 동의엔 이 목적이 없음). 생성문 검사는 학원용 금지어(명리 용어·단정·낙인·성별 고정관념)만 씀. 성향 노트 금지어 전체를 쓰면 '영재·의대·명문'에 걸려 거의 매번 버려짐(리뷰 지적)
- 결과 카드 `temperament_reasons`(신규, 선택 필드): 기질 힌트로 채운 칸에서 맞은 근거만. 가격은 카드 맨 아래
- `?v=myeongri`는 앱 시작 때만 읽음(저장 안 함). 새로고침·로그인 후에는 기본 문구
- 검증: 백엔드 사주·학원 기질 테스트 91 passed(로컬 Python 3.13, `--noconftest`), `flutter analyze` 새 오류 0, `flutter build web` 성공. 전체 pytest(Docker)와 브라우저 실사용은 **확인 못 함**
- 사용자 확인 필요: 동의 초안 v2(14세 이상 본인 동의를 보호자 체크로만 받는 방식, Gemini에 기질 라벨 전송)는 법률 자문 대상

## 0-000. 사주 엔진 고도화 3·4·5 (2026-12-22, 브랜치 `feature/saju-enhance`, 커밋 전)

고도화 6개 안 중 사용자가 3·4·5 선택. 1(근거 메타데이터)·2(해석 깊이: 신강약·조후·합충)·6(RAG)은 명리 상담가 검수와 함께 나중에.

| 항목 | 구현 |
| --- | --- |
| 3. 엔진 커버리지 | 지원 범위 1962→**1950**~2050. 입력은 출생 당시 시계 시각으로 보고 IANA tzdata(Asia/Seoul) 전환표(서머타임 1950·51·55~60·87·88, UTC+8:30 1954-03-21~1961-08-09)로 KST 순간으로 바꿔 계산. 건너뛴 시각은 오류, 두 번 지난 시각은 서머타임 쪽. 야자시 고정(사용자 결정). `ENGINE_VERSION` manseryeok-1.1(기존 범위 결과 동일). 시각 모름이면 일주는 시계 날짜 기준(자정 직후 출생은 하루 다를 수 있음, 감수) |
| 4. 학교급별 문구 | `rule_set_v1.json` `method_by_school`(10기질 × 미취학·중·고 초안, 초등은 기존 문구). 노트 화면·AI 해설 프롬프트에 반영. **명리 검수 전 초안** |
| 5. 피드백 | `POST /saju/children/{id}/feedback`(도움됐어요/불편해요 + 고정 사유 3개, 자유 입력 없음). `saju_feedback`(마이그레이션 **0048**)은 계정·자녀와 연결하지 않음(user_id 없음, 규칙표 버전·기질 키만). 하루 20회(Redis). 집계 화면 없음 → Supabase SQL로 조회 |
| 검증 | 백엔드 113 passed(전환표·역변환을 tzdata와 분 단위 대조, 1950~61·87·88 절기 경계 교차 검증 포함), analyze 새 오류 0, build web 성공, 독립 리뷰 반영(피드백 user_id 제거 등). **확인 못 함**: 마이그레이션 0048 실제 적용, 브라우저 실사용 |

## 0-00. 기질 노트 AI 해설 (2026-12-22, PR #12 머지·배포)

사용자 결정: 해금 = 학원 후기 1건당 자녀 1명(설계 원안) · 국외 이전 **별도 동의+기록** · **바로 공개**(법률 검토는 Google 보관 기간 확인 전 공개 보류를 권고 → 사용자 위험 감수).

| 항목 | 구현 |
| --- | --- |
| API | `POST /saju/children/{id}/note/detail` (`agree_overseas_transfer: true` 필수). 조회 응답에 `detail_text`, `can_unlock_detail`(선택 필드) |
| 해금 | 숨김·시드 아닌 내 후기 중 앞뒤 공백 뺀 본문 50자 이상 수 > `users.saju_detail_unlocks`. 횟수는 노트 밖에 기록 → 노트 삭제·재등록으로 초기화 안 됨 |
| 동시성·비용 | 조건부 UPDATE로 노트(동의 시각)·해금 횟수를 먼저 예약·커밋 후 Gemini 호출(10초). 실패·검사 탈락이면 되돌림(해금 유지). 2분 넘은 예약은 다시 잡을 수 있음. 생성 시도 사용자당 하루 5회(Redis, 장애 시 통과) |
| AI 전송 | 기질 문장·추천 학습 방법·학습 방식 이름·학교급만. 금지어 전체를 프롬프트에 명시, 생성문은 금지어+명리 용어 검사 |
| DB | 마이그레이션 **0047**: `child_saju_profile.detail_consent_version·detail_consent_at`, `users.saju_detail_unlocks`(기본 0). 이미 있으면 건너뜀 |
| 화면 | 노트 바깥 겹에 'AI 해설' 카드(상단 "AI가 작성한 참고용 해설이에요"), 국외 이전 동의 대화상자(제28조의8 ② 항목). 후기 작성 화면 해금 고지(saju_enabled 계정만) |
| 검증 | 백엔드 98 passed(`--noconftest`), analyze 새 오류 0, build web 성공, 독립 리뷰 지적(재등록 무한 해금·동시 요청·탈락 재시도·트랜잭션 점유 등) 반영. **확인 못 함**: alembic 실제 적용(로컬 미설치·Docker 꺼짐), 실제 Gemini 응답의 검사 탈락률, 브라우저 실사용 |
| 남은 일 | Google 보관 기간·연락처를 약관에서 확인해 동의 문구에 기재. 규칙표 버전이 바뀔 때 재생성은 미구현(설계 6장). 생성 중 노트가 재등록되면 해금은 쓴 것으로 처리(이미 과금) |

## 0. 별도 작업 현황

| 항목 | 상태 | 다음 |
| --- | --- | --- |
| 레거시 SMS 가입·개발용 캡처 API 차단 | PR #2 머지·배포 | — |
| 회원 탈퇴 = 개인정보 즉시 삭제 | PR #3 머지·배포(웹 포함) | 기존 탈퇴자 정리 SQL **PR #6 열림** — 사용자가 Supabase에서 1단계 미리보기 → 2단계(ROLLBACK) → COMMIT 실행 후 머지(방법 안내함). `/auth/refresh` 정지 계정 검사 검토 |
| Vercel 웹 배포 | 해결(새 토큰 1년, 2027-12 만료 전 갱신) | 기존 무기한 Access token 3개 삭제(사용자) |
| 요청 제한 Redis | **해결**: Render `REDIS_URL`이 `localhost`였음 → Upstash(싱가포르, TCP `rediss://`)로 교체. 1분 30회 제한에서 429 확인 | — |
| 요청 제한 X-Forwarded-For 위조 우회 | **PR #9 해결**: 유효한 액세스 토큰이면 사용자 ID 기준, 아니면 IP. Redis 장애 시 fail-open + 60초 1회 경고 | 비로그인 요청은 여전히 IP 기준(위조 우회 가능, 위험 낮음) |
| 테스트·로컬 Docker | PR #5 머지: conftest 복구, `.dockerignore`, compose backend 로컬 DB 고정 | `admin` compose 서비스 로컬 DB 고정 여부(사용자 결정) |
| 학교 검색 `q=` 500 | **PR #9 해결**: NEIS null 필드·알 수 없는 학교급·실패 시 가짜 학교 노출 수정. 실패 시 빈 결과 + 경고 로그 | '동' 검색어는 NEIS 전체 조회 후 주소 필터라 느릴 수 있음 |
| 개인정보처리방침 전면 수정 | **PR #8 반영·배포**: `privacy_screen.dart`를 실제 처리대로 재작성(카카오 로그인, 단일 DB, 위탁·국외 이전 싱가포르, 14세 미만, 사주) | 법률 자문 시 함께 확인 |

검증 환경: `momstalk-py312-test` Docker 이미지(Python 3.12 + requirements, 코드·.env 미포함)에 `backend/`를 마운트해 `python -m pytest -q`. 2026-12-21 기준 main 전체 **139 passed**.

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

**배포·검증 상태(2026-12-21)**
- PR #8(사주 공개 준비)·PR #9(백로그) 머지, 웹(Vercel) 배포 워크플로 성공(`fbadd5d`)
- 운영 확인: `/health` 정상, 사주 API 토큰 없이 403(켜짐, 꺼져 있으면 404), OpenAPI에 사주·미인증 자녀 API와 `saju_enabled`·`is_verified`·`career` 필드 노출
- **확인 못 함**: 마이그레이션 0045·0046 실제 적용(Render 로그 `Running upgrade 0045 -> 0046` 또는 로그인 후 오류 없음으로 확인), 브라우저 실사용(화면은 `flutter build web`·analyze만 통과)

**알려진 제한(미수정, 낮음)**
- 미인증 자녀 승격은 학교급·학년이 정확히 같을 때만(형제 오인 방지). 안 맞으면 새 자녀가 생기고 미인증 자녀는 남음 → 합치는 UI 없음(추천안 없어 보류)
- 알림장 승인·초대 경로는 자녀 5명 한도 검사 없음(기존 문제)
- NEIS 장애 시 학교 검색이 '결과 없음'으로 보임(서버 경고 로그만)
- 빈 DB에 마이그레이션을 처음부터 적용하면 초기 마이그레이션(posts 테이블 없음)에서 실패(기존 문제, 추천안 없어 보류)
- 로그인 전에는 하단 3번 탭이 항상 '사주'(서버 설정을 알 수 없음)

## 1. 목적

맘스토크 자녀 프로필에 사주 기반 '성향 노트'를 붙이고, 학원 추천 설문에 '사주 참고' 힌트 칩을 보여준다. 정식 출시 때 메인 배너로 유입 경로를 만든다.

## 2. 현재 상태

| 단계 | 상태 | 산출물 |
| --- | --- | --- |
| 설계서 v0.2 | 완료 | `docs/SAJU_DESIGN_v0.2.md` |
| 동의 문구·처리방침 추가 조항 | 초안 + **1차 법률 검토 완료(자문 아님)** | `SAJU_CONSENT_DRAFT.md`, `SAJU_LEGAL_REVIEW_v1.md` |
| 만세력 엔진 | 완료 | `backend/app/services/saju/manseryeok.py` |
| 규칙표 v1 | **1차 명리 검수 필수 수정 반영 완료**(PR #8, 전문가 검수 아님). `rule_set_version`은 `v1-draft` 유지 | `SAJU_RULESET_v1.md`, `SAJU_RULESET_REVIEW_v1.md` |
| 명리 공개 자료 조사 | 완료 — 아동용 성향 라벨로 바로 쓸 공개 데이터 없음(대부분 성인 운세·라이선스 없음). 교차 검증용만 있음(openfate-ai/bazi-engine: 코드 MIT·데이터 CC BY 4.0). 권고: 규칙마다 근거 유형·고전 조문 ID 표기 + 명리 상담가 1명 유료 서면 검수, 피드백은 불쾌·거부 신호 수집용. 새 의존성 추가 시 사전 공지 | `SAJU_RULESET_SOURCES_REVIEW.md` |
| 예시 화면 | **사용자 승인(2026-12-21)** | 캔버스 링크(8장) |
| 백엔드(모델·0045·API) | **운영 공개**(PR #1·#4·#8, `SAJU_ENABLED=true`). 0045·0046 적용은 Render 로그로 확인 필요 | `/api/v1/saju`, `child_saju_profile` |
| Flutter | **완료·배포**(PR #8·#9): 사주 탭·홈·소개·입력+동의·노트(진로 참고), 별칭 자녀 등록, 로그인 전 히어로, 설문 힌트 칩 | `mobile/lib/features/saju/` |
| 미인증 자녀·0046 | **완료·배포**(PR #8) | `POST /auth/me/children/unverified` |

## 3. 확정된 결정

| 항목 | 결정 |
| --- | --- |
| 1차 범위 | 사주 등록, 명식 카드 간소, 성향 노트, 설문 힌트. AI 상세 해설·후기 해금은 2차 |
| 설문 연결 | 미리 선택하지 않고 힌트 칩. 보호자가 눌러야 반영 |
| 홍보 | ~~정식 출시 때 메인 배너~~ → **0-1장으로 변경**: 사주 기반 학원 추천 앱으로 홍보, 전체 공개. 메인 배너 위젯은 `AppConstants.sajuBannerEnabled=false`로 꺼 둠. 효능·정확성 표현 금지(법률 검토 A4) |
| 공개 전 테스트 | ~~베타 허용 계정만~~ → 전체 공개 상태에서 홍보 전까지 테스트. 베타 목록(`SAJU_BETA_USER_IDS`)은 코드에 남아 있음(플래그 끌 때 사용) |
| 만세력·절기·자시·지원 범위 | 이전 결정 유지(설계서 참조) |
| 개인정보 | 원본 생년월일시는 계산 후 폐기, 네 기둥은 개인정보로 취급 |
| AI | Gemini 유료(학습 미사용). 2차에서 국외 이전 **별도 동의** 받기(법률 검토 Q3) |

## 4. 1차 검토에서 나온 필수 조치

**법률(베타 공개 조건, AI 해설 제외 시)**
1. ~~처리방침을 실제와 맞게 수정~~ **완료(PR #8)**
2. ~~법정대리인 확인 방법 추가~~ → **사용자 결정: 체크박스 자기 확인만**(위험 감수). 118 상담은 선택
3. 사주 등록 대상 **14세 미만**으로 제한 — **구현(2026-12-21)**: 양력 환산 생일 기준 만 14세 이상이면 422, 저장 안 함
4. 동의 철회 시 동의 기록도 함께 삭제(구현·처리방침 일치), `consent_version` 확정 — 구현은 원래 함께 삭제(같은 행). 처리방침 초안 문구를 "철회 시 즉시 삭제"로 고침. **`consent_version`은 화면 문구 확정 후 `-draft` 제거**(남음)
5. ~~Render 리전 확인 — 한국 외면 동의 문구의 "외부 전송 안 함"을 고침(A1)~~ **완료(2026-12-21)**: 싱가포르 확인. 동의 초안 1장 표를 "처리 위치(국외 포함)"로 고치고, 화면 문구에 '처리 장소' 행 추가, 처리방침 국외 이전 조항에 Render·Upstash(싱가포르) 포함. 이후 Supabase·Vercel·Firebase·Gemini도 싱가포르로 반영

**명리(규칙표 v1 확정 조건)** — 아래 전부 **PR #8 반영 완료**. 상세는 `SAJU_RULESET_REVIEW_v1.md`
- GK-1: 격 판정 시 子·卯·酉 여기 제외 → 엔진과 `docs/saju-verification/simulate_ruleset_v1.py` **두 곳** 수정 후 시뮬레이션·테스트 재실행
- S-1 근거 템플릿, 근거 문구는 십성명 대신 쉬운 말 우선
- T-겁재·T-편인 문구 순화, H-1 표시 문구, E-3 안내 구간(23:30~00:32) 확대
- 금지어 보강(P-1~3·5), P-7(성별·배우자 해석 금지) 신설
- 문서·구현 불일치 7건(금지어 목록, yaml→json 표기, E-2 근거 ID, H-6 선택 순서)

## 5. 다음 할 일 (우선순위)

**사용자**
1. 운영 직접 테스트: 로그인 → 사주 탭 → 자녀 추가(별칭 → 생년월일시 → 동의) → 성향 노트·진로 참고 → 학원 추천 설문(사주 참고 칩, 지역 1개 이상). PWA 캐시면 새로고침
2. Render 로그에서 0045·0046 적용 확인
3. PR #6 탈퇴자 정리 SQL을 Supabase에서 실행 후 머지
4. Vercel 기존 무기한 Access token 3개 삭제(1년 토큰은 유지, 2027-12 만료 전 갱신)
5. 홍보 전: 명리 상담가 검수(진로 직업군 출처 비어 있음이 1순위), 동의 문구 확정 후 `consent_version` `-draft` 제거

**개발(제안만, 미착수)**
- 사주 AI 해설: 엔진 결과(성향·진로 라벨, 학교급, 설문 답변)만 Gemini로 보내 쉬운 문장화. 1단계는 기존 학원 추천 AI 비교 설명(`academy_ai_service`)에 성향 라벨 추가, 2단계는 성향 노트 AI 해설(자녀당 1회 생성·저장, 금지어 검사·실패 시 규칙 문장). 모델은 현행 Gemini 유지 권장(처리방침에 이미 포함). 사용자가 진행 여부 미결정
- 위 '알려진 제한' 항목

## 6. 주의사항

- 운영 DB에는 직접 접속하지 않는다(조직 규칙). 운영 데이터 작업은 SQL을 만들어 사용자가 Supabase에서 실행
- 법률·명리 검토는 1차(비전문가) 수준. 전문가 확인 필요 항목은 각 검토 문서에 따로 있음
- 작업 트리의 `PRODUCT_SPEC.md` 수정, `ACADEMY_RECOMMEND_PROGRESS.md`는 사주 이전부터 있던 변경. 섞지 않음
- `backend/scripts/`는 .gitignore 대상 → 검증 스크립트는 `docs/saju-verification/`, 운영 SQL은 `docs/ops/`

## 7. Flutter 개발 계획 (2026-12-21 승인 → **완료**, 기록용)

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
