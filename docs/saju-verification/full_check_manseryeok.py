"""manseryeok 모듈 전수 대조 (설계서 9장).

1962-01-01 ~ 2050-11-18 매일 12:00·23:30(KST)과 전 기간 절(節) 시각 -1분·+2분을
lunar_python 八字(별도 구현)와 비교한다. 서머타임 기간(1987·88년)은 모듈이 거부하므로 제외.

- 연·월주 기준값: 같은 순간의 베이징 시각(KST-1h)으로 계산 → 절기 비교가 실제 시각 기준이 됨
- 일·시주 기준값: 서울 지방시(KST-32분)로 계산, 야자시 구분(setSect(2))
  (시·도 미입력 시 모듈 기본값이 서울 보정이므로)

실행(프로젝트 venv, 몇 분 소요):
    python -I docs/saju-verification/full_check_manseryeok.py docs/saju-verification/results/full_check_manseryeok.json
"""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from lunar_python import Solar  # noqa: E402

from app.services.saju.manseryeok import (  # noqa: E402
    DEFAULT_PROVINCE,
    MAX_DATE,
    MIN_DATE,
    PROVINCE_LONGITUDE,
    BirthInput,
    _jie_around,
    calculate_pillars,
)

DST = ((date(1987, 5, 10), date(1987, 10, 11)), (date(1988, 5, 8), date(1988, 10, 9)))
OFFSET = timedelta(minutes=round((PROVINCE_LONGITUDE[DEFAULT_PROVINCE] - 135) * 4))


def in_dst(d: date) -> bool:
    return any(s <= d <= e for s, e in DST)


def reference(t: datetime) -> tuple:
    bj = t - timedelta(hours=1)
    lt = t + OFFSET
    ym = Solar.fromYmdHms(bj.year, bj.month, bj.day, bj.hour, bj.minute, 0).getLunar().getEightChar()
    dh = Solar.fromYmdHms(lt.year, lt.month, lt.day, lt.hour, lt.minute, 0).getLunar().getEightChar()
    dh.setSect(2)
    return ym.getYear(), ym.getMonth(), dh.getDay(), dh.getTime()


def module(t: datetime) -> tuple:
    p = calculate_pillars(BirthInput(t.year, t.month, t.day, hour=t.hour, minute=t.minute))
    return p.year, p.month, p.day, p.hour


def main(out_path: Path) -> None:
    daily, boundary, bad = 0, 0, []
    d = MIN_DATE
    while d <= MAX_DATE:
        if not in_dst(d):
            for hh, mm in ((12, 0), (23, 30)):
                t = datetime(d.year, d.month, d.day, hh, mm)
                daily += 1
                if module(t) != reference(t):
                    bad.append((t.isoformat(), module(t), reference(t)))
        d += timedelta(days=1)
    for y in range(MIN_DATE.year, MAX_DATE.year + 1):
        for at, _ in _jie_around(y):
            if at.year != y or not (MIN_DATE <= at.date() <= MAX_DATE) or in_dst(at.date()):
                continue
            for t in (at - timedelta(minutes=1), at + timedelta(minutes=2)):
                boundary += 1
                if module(t) != reference(t):
                    bad.append((t.isoformat(), module(t), reference(t)))
    result = {"daily_checks": daily, "boundary_checks": boundary, "mismatch": len(bad), "examples": bad[:10]}
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
