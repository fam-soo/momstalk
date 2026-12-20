# 사주 만세력 검증 자료

설계서 [SAJU_DESIGN_v0.2.md](../SAJU_DESIGN_v0.2.md) 9장의 근거 자료다. 외부 패키지 sajupy의 불합격 판정과, 이를 대체한 자체 모듈(`backend/app/services/saju/manseryeok.py`)의 전수 대조 결과를 재현할 수 있다.

## 파일

| 파일 | 내용 | 필요한 환경 |
| --- | --- | --- |
| `verify_sajupy.py` | sajupy 0.2.0 검증. 전수 검사 A~D(일주·절기 시각·월주·음력) + 대조 사례 52건 | 별도 venv: `sajupy==0.2.0 lunar_python==1.5.0 korean-lunar-calendar==0.4.0` |
| `drilldown.py` | 위 결과의 연대별 분포, KASI 입춘 시각 대조, 중복 행 | 위와 같음 |
| `lunar_check.py` | sajupy 음력 불일치 구간이 중국력 때문인지 데이터 오류인지 확인 | 위와 같음 |
| `full_check_manseryeok.py` | 자체 모듈 전수 대조(1962~2050 매일 2회 + 모든 절 경계) | 프로젝트 venv |
| `simulate_ruleset_v1.py` | 규칙표 v1 초안의 기준값 보정 시뮬레이션(가상 생년월일 2006~2025) | 프로젝트 venv |
| `results/` | 위 스크립트 실행 결과(JSON·CSV) | - |

sajupy는 프로젝트 의존성이 아니므로 sajupy 관련 스크립트는 프로젝트와 분리된 venv에서 실행한다.

```bash
# sajupy 검증 (별도 venv)
python -m venv /tmp/sajuvenv
/tmp/sajuvenv/bin/pip install sajupy==0.2.0 lunar_python==1.5.0 korean-lunar-calendar==0.4.0
/tmp/sajuvenv/bin/python -I docs/saju-verification/verify_sajupy.py docs/saju-verification/results
/tmp/sajuvenv/bin/python -I docs/saju-verification/drilldown.py

# 자체 모듈 전수 대조 (프로젝트 venv, 몇 분 소요)
python -I docs/saju-verification/full_check_manseryeok.py docs/saju-verification/results/full_check_manseryeok.json
```

빠른 회귀 검사는 pytest로 한다: `cd backend && python -m pytest tests/test_saju_manseryeok.py --noconftest`

## 기준값과 한계

| 항목 | 기준 | 비고 |
| --- | --- | --- |
| 절기 시각 | lunar_python 천문 계산(베이징 시각) + 1시간 = KST | KASI 공표 입춘 4건(2020·2023·2024·2025)과 분 단위 일치 |
| 음력·윤달 | korean_lunar_calendar (KASI 기준) | 2050-11-18까지만 지원 |
| 일진 | 율리우스일 산술 | lunar_python 일진과 교차 확인 |
| 연·월·시 간지 | 입춘·12절, 오호둔, 오자둔, 야자시 구분 | lunar_python 八字(별도 구현)와 대조 |

- 자체 모듈의 전수 대조에서 절기 시각은 모듈과 기준값이 같은 lunar_python 값을 쓴다. 그래서 절기 시각 자체의 정확도는 KASI 입춘 4건으로만 확인했다. KASI 공공데이터 API와의 대조는 아직 하지 않았다.
- 무작위 표본은 고정 시드(20261220)를 쓴다.

## 결과 요약 (2026-12-20)

| 대상 | 결과 |
| --- | --- |
| sajupy 0.2.0 | 불합격. 일주는 73,442일 오류 0건이지만 절기 시각(2000~2030 중앙값 11.7분 오차), 절기 없는 날 월주(2005~2025 15일), 음력 변환(598일), 입춘 당일·23시·진태양시 처리에서 오류 |
| 자체 모듈 | `results/full_check_manseryeok.json` — 매일 2회 64,308건 + 절 경계 2,114건 불일치 0건 |
