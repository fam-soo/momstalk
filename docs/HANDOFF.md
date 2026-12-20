# HANDOFF — 사주 성향 노트 기능

최종 갱신: 2026-12-20 · 브랜치 `feature/saju-manseryeok` (push 안 함)

새 세션은 이 문서 → [SAJU_DESIGN_v0.2.md](SAJU_DESIGN_v0.2.md) → [SAJU_RULESET_v1.md](SAJU_RULESET_v1.md) 순서로 읽고 시작한다.

## 1. 목적

맘스토크 자녀 프로필에 사주 기반 '성향 노트'를 붙이고, 학원 추천 설문에 '사주 참고' 힌트 칩을 보여주는 기능. 원래 설계서 v0.1(독립 사주 앱 성격)을 검토해 v0.2로 범위를 줄였다.

## 2. 현재 상태

| 단계 (설계서 12장) | 상태 | 산출물 |
| --- | --- | --- |
| 설계서 v0.2 | 완료, 커밋 | `docs/SAJU_DESIGN_v0.2.md` |
| 1. 동의 문구·처리방침 추가 조항 | 초안 완료, 커밋, **법률 자문 대기** | `docs/SAJU_CONSENT_DRAFT.md` |
| 2. 만세력 엔진 | 완료, 커밋 | `backend/app/services/saju/manseryeok.py`, `backend/tests/test_saju_manseryeok.py` (41개 통과) |
| 2-1. 검증 자료 | 완료, 커밋 | `docs/saju-verification/` (sajupy 불합격 근거, 1962~2050 전수 대조 불일치 0건) |
| 3. 규칙표 v1 | 초안 완료, 커밋, **명리 검수 대기** | `docs/SAJU_RULESET_v1.md`, 시뮬레이션 `docs/saju-verification/simulate_ruleset_v1.py` |
| 4. 예시 화면 | **초안 완료, 승인 대기** | 디자인 캔버스(아래 링크): 소개 → 입력·동의 → 성향 노트 결과 → 설문 3단계 힌트 |
| 5. 백엔드(모델·Alembic 0045·API) | 미착수 | 규칙표 검수·화면 승인 후 |
| 6~8. Flutter, AI 해설·후기 해금, 지표 | 미착수 | |

커밋: `d4c026a` 모듈 → `3ce158e` 검증 자료 → `24082a2` 설계서 → `fcb6b62` 규칙표 → 동의 초안 → 핸드오프(이 문서). 사주 관련 미커밋 파일 없음.

## 3. 확정된 결정

| 항목 | 결정 |
| --- | --- |
| 1차 범위 | 자녀 기능 4개(사주 등록, 명식 카드 간소, 성향 노트, 설문 힌트) |
| 설문 연결 | 미리 선택하지 않고 힌트 칩. 보호자가 눌러야 반영 (미리 선택하면 성향 항목 25%가 점수에 들어가 순위·제외 학원이 바뀜) |
| 만세력 엔진 | sajupy 불합격 → 자체 구현 + `lunar_python`(절기) + `korean-lunar-calendar`(KASI 음력). 둘 다 MIT |
| 절기·보정 | 연·월주는 실제 KST 절기 시각, 일·시주는 지방시(시·도 경도, 모르면 서울 -32분). 절기 시각은 분 단위 내림 |
| 자시 | 야자시 구분(23시대 당일 일주, 다음 날 일간 기준 시주) |
| 출생시각 모름 | 절기가 든 날만 오전/오후를 묻고, 그래도 모르면 연·월주 후보 2개 |
| 지원 범위 | 1962~2050년, 서머타임(1987·88) 거부 |
| 개인정보 | 원본 생년월일시는 계산 후 폐기. 네 기둥은 역산 가능하므로 개인정보로 취급 |
| AI | Gemini 유료 요금제(학습 미사용). 성향 라벨·규칙 ID·오행 요약·학교급만 전송 |

## 4. 다음 할 일 (우선순위)

1. **외부 대기 해소**: 규칙표 검수(Q1~Q8), 법률 자문(동의 초안 6장 Q1~Q8), 예시 화면 승인
2. **기존 개인정보처리방침 수정 검토**: 사주와 별개로 실제 구현과 다름(SMS·이중 DB 서술, 자녀 정보·국외 이전·14세 미만 조항 없음). 근거는 `SAJU_CONSENT_DRAFT.md` 4장
3. 검수 결과 반영 → 규칙표 `v1` 확정 → `backend/app/services/saju/rules/rule_set_v1.yaml` + 규칙 엔진(시뮬레이션 스크립트 로직 재사용)
4. 백엔드: `child_saju_profile` 모델 + Alembic 0045(같은 커밋, 로컬 `alembic upgrade head` 확인) + `/api/v1/saju` 라우터 + `RecommendationRequest.saju_hint_fields`(선택 필드, 하위 호환)
5. Flutter 화면(승인된 디자인 기준)

## 5. 주의사항

- 로컬 `.venv`에 백엔드 의존성 일부(`apscheduler` 등)가 없어 공통 conftest가 안 뜬다. 사주 테스트는 `cd backend && python -m pytest tests/test_saju_manseryeok.py --noconftest`
- Docker(Python 3.12)에서는 아직 실행 확인 안 함. Docker가 꺼져 있었음
- `backend/scripts/`는 .gitignore 대상이라 검증 스크립트는 `docs/saju-verification/`에 둠
- 작업 트리의 `PRODUCT_SPEC.md` 수정, `ACADEMY_RECOMMEND_PROGRESS.md`는 사주 작업 이전부터 있던 변경. 사주 커밋에 섞지 않음
- 법령 해석은 모두 개발자 검토 수준(확실하지 않음). 처리방침·동의 문구는 자문 전 배포 금지
- 서브에이전트 독립 리뷰를 3회 진행했고 지적 사항은 반영함(모듈 F1~F10, 규칙표 정합성)

## 6. 링크 (claude.ai, 비공개 — 공유하려면 각 페이지 Share 메뉴)

| 이름 | 용도 | 링크 |
| --- | --- | --- |
| 설계 공유 페이지 | v0.2 요약, 엔진 검증, 결정 상태 | https://claude.ai/artifact/Sf2j7Di1NX2Jx7AzDsAcEW |
| 예시 화면 캔버스 | 승인용 화면 4개(눌러 볼 수 있는 프로토타입) | https://claude.ai/artifact/XssYFFf8gkJdsLd1aKtVLk |
