"""만세력 계산 — 생년월일시로 사주 네 기둥(연·월·일·시주)을 구한다.

외부 패키지 sajupy는 절기 시각·음력 데이터 오류로 검증에서 불합격해
(docs/SAJU_DESIGN_v0.2.md 9장) 간지 조합을 직접 구현한다.

- 절기 시각: lunar_python 천문 계산값(베이징 시각, UTC+8)에 1시간을 더해 KST로 쓴다.
- 음력 입력·윤달: korean_lunar_calendar(KASI 기준). lunar_python은 중국 음력이라
  한국 음력과 어긋나는 날이 있어 음력 변환에는 쓰지 않는다.
- 일진: 율리우스일 산술(60일 주기).
- 연주는 입춘, 월주는 12절(節) 시각을 '실제 시각(KST)'과 비교해 정한다. 시주·일주만
  출생 시·도 경도로 보정한 지방평균시로 정한다. 절기는 절대 시각이라 보정한 출생시각과
  비교하면 기준이 섞이기 때문이다. 출생 시·도를 모르면 서울 경도로 보정한다.
- 출생시각은 분 단위로 받으므로 절기 시각도 분 단위로 내림한다(KASI 공표 표기와 맞춤).
  절기와 같은 분에 태어나면 새 달로 본다. 지방시 보정값도 정수 분으로 반올림한다(서울 -32분).
- 자시: 야자시 구분. 23시대는 당일 일주, 시주 천간은 다음 날 일간 기준(오자둔).
- 출생시각을 모르면 절(節)이 든 날만 연·월주가 확정되지 않는다. 이때 오전/오후를 받아
  다시 계산하고, 그래도 확정되지 않으면 후보만 돌려준다.

입력 시각은 한국 표준시(UTC+9)로 본다. 서머타임(1987·88년)과 UTC+8:30 시기(1954~61년)는
아직 지원하지 않는다.

개인정보: 이 모듈은 생년월일시를 저장하거나 로그로 남기지 않으며, 오류 메시지에도
입력값을 넣지 않는다. 결과(네 기둥)만으로도 생년월일을 역산할 수 있으므로 호출부도
개인정보로 다뤄야 한다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Literal

from korean_lunar_calendar import KoreanLunarCalendar
from lunar_python import Solar

__all__ = [
    "ENGINE_VERSION", "MIN_DATE", "MAX_DATE", "PROVINCE_LONGITUDE", "DEFAULT_PROVINCE",
    "BirthInput", "Pillars", "ManseryeokError", "TimePeriod", "calculate_pillars",
]

ENGINE_VERSION = "manseryeok-1.0"

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

# 12절(節) → 월지. 이름은 lunar_python 절기표 표기(간체)를 따른다.
_JIE_TO_BRANCH = {
    "立春": "寅", "惊蛰": "卯", "清明": "辰", "立夏": "巳", "芒种": "午", "小暑": "未",
    "立秋": "申", "白露": "酉", "寒露": "戌", "立冬": "亥", "大雪": "子", "小寒": "丑",
}
# lunar_python 절기표는 앞뒤 해 절기를 병음 대문자 키로 함께 준다.
_JIE_ALIAS = {"LI_CHUN": "立春", "JING_ZHE": "惊蛰", "XIAO_HAN": "小寒", "DA_XUE": "大雪"}

_BEIJING_TO_KST = timedelta(hours=1)
_STANDARD_MERIDIAN = 135.0  # KST(UTC+9) 기준 경선
_MINUTES_PER_DEGREE = 4
_DAY_CYCLE_OFFSET = 14  # (date.toordinal() + 14) % 60 == 일진 인덱스(0=甲子). 2000-01-01=戊午로 확인

MIN_DATE = date(1962, 1, 1)  # UTC+9 단일 표준시(1961-08-10~) 이후
MAX_DATE = date(2050, 11, 18)  # korean_lunar_calendar 지원 상한
_DST_PERIODS = (
    (date(1987, 5, 10), date(1987, 10, 11)),
    (date(1988, 5, 8), date(1988, 10, 9)),
)

# 출생 시·도 → 대표 경도(도청 소재지 근사값). 경도 1도가 4분이라 시·도 안의 차이는 1~2분 수준이다.
PROVINCE_LONGITUDE: dict[str, float] = {
    "서울": 126.98, "부산": 129.08, "대구": 128.60, "인천": 126.71, "광주": 126.85,
    "대전": 127.38, "울산": 129.31, "세종": 127.29, "경기": 127.01, "강원": 127.73,
    "충북": 127.49, "충남": 126.67, "전북": 127.15, "전남": 126.46, "경북": 128.50,
    "경남": 128.69, "제주": 126.53,
}
DEFAULT_PROVINCE = "서울"  # 출생 시·도를 모를 때 지방시 보정 기준 (설계서 9-3, 2026-12-20 확정)

TimePeriod = Literal["am", "pm"]


class ManseryeokError(ValueError):
    """입력이 존재하지 않는 날짜이거나 지원 범위를 벗어났을 때."""


@dataclass(frozen=True)
class BirthInput:
    year: int
    month: int
    day: int
    is_lunar: bool = False
    is_leap_month: bool = False  # 음력 입력에서만 의미 있음
    hour: int | None = None  # None이면 출생시각 모름
    minute: int = 0
    time_period: TimePeriod | None = None  # 시각을 모를 때만 사용: 오전(00~12시) / 오후(12~24시)
    province: str | None = None  # 출생 시·도. None이면 DEFAULT_PROVINCE(서울) 경도로 보정


@dataclass(frozen=True)
class Pillars:
    year: str | None  # 시각 모름 + 입춘일처럼 확정할 수 없으면 None
    month: str | None
    day: str
    hour: str | None  # 시각 모름이면 None
    # 연·월주를 확정하지 못했을 때의 (연주, 월주) 후보. 확정되면 빈 튜플
    year_month_candidates: tuple[tuple[str, str], ...] = ()
    # True면 오전/오후를 물어 time_period를 채운 뒤 다시 계산하면 확정될 수 있다
    needs_time_period: bool = False
    engine_version: str = ENGINE_VERSION

    @property
    def is_complete(self) -> bool:
        return self.year is not None and self.month is not None


def calculate_pillars(birth: BirthInput, *, not_after: date | None = None) -> Pillars:
    """생년월일시로 네 기둥을 계산한다.

    not_after: 이 날짜보다 뒤의 출생일은 거부한다. 호출부는 한국 시간(KST) 기준 오늘 날짜를
    넘겨야 한다(UTC 날짜를 넘기면 KST 새벽 출생이 미래로 거부될 수 있다).
    """
    _validate_types(birth)
    solar = _to_solar_date(birth)
    _validate_date(solar, not_after)

    if birth.hour is not None:
        if not (0 <= birth.hour <= 23 and 0 <= birth.minute <= 59):
            raise ManseryeokError("출생시각이 올바르지 않습니다.")
        instant = datetime.combine(solar, time(birth.hour, birth.minute))
        year_p, month_p = _year_month_at(instant)
        local = instant + timedelta(minutes=_local_time_offset_minutes(birth.province))
        day_p, hour_p = _day_and_hour(local)
        return Pillars(year=year_p, month=month_p, day=day_p, hour=hour_p)

    if birth.time_period not in (None, "am", "pm"):
        raise ManseryeokError("오전/오후 값이 올바르지 않습니다.")
    _local_time_offset_minutes(birth.province)  # 시·도 값 검증만
    day_p = _gz(_day_index(solar))
    start, end = _time_window(solar, birth.time_period)
    candidates = _year_month_candidates(start, end)
    if len(candidates) == 1:
        year_p, month_p = candidates[0]
        return Pillars(year=year_p, month=month_p, day=day_p, hour=None)
    return Pillars(
        year=None, month=None, day=day_p, hour=None,
        year_month_candidates=tuple(candidates),
        needs_time_period=birth.time_period is None,
    )


# ---------- 입력 검증·변환 ----------
# 원인 예외에 입력값이 담길 수 있어(예: "year 99999 is out of range") 예외를 이어 붙이지 않는다(from None).

def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_types(birth: BirthInput) -> None:
    numbers = [birth.year, birth.month, birth.day, birth.minute]
    if birth.hour is not None:
        numbers.append(birth.hour)
    if not all(_is_int(n) for n in numbers):
        raise ManseryeokError("날짜와 시각은 정수로 입력해야 합니다.")
    if birth.province is not None and not isinstance(birth.province, str):
        raise ManseryeokError("알 수 없는 시·도입니다.")


def to_solar_date(birth: BirthInput) -> date:
    """입력 날짜를 양력으로 바꾼다(음력·윤달 처리). 잘못된 날짜는 ManseryeokError."""
    _validate_types(birth)
    return _to_solar_date(birth)


def _to_solar_date(birth: BirthInput) -> date:
    if not birth.is_lunar:
        if birth.is_leap_month:
            raise ManseryeokError("윤달은 음력 입력에서만 지정할 수 있습니다.")
        try:
            return date(birth.year, birth.month, birth.day)
        except (ValueError, OverflowError):
            raise ManseryeokError("존재하지 않는 날짜입니다.") from None
    cal = KoreanLunarCalendar()
    if not cal.setLunarDate(birth.year, birth.month, birth.day, birth.is_leap_month):
        raise ManseryeokError("존재하지 않는 음력 날짜(윤달 포함)이거나 지원 범위를 벗어났습니다.")
    return date(cal.solarYear, cal.solarMonth, cal.solarDay)


def _validate_date(solar: date, not_after: date | None) -> None:
    if not (MIN_DATE <= solar <= MAX_DATE):
        raise ManseryeokError(f"{MIN_DATE.year}~{MAX_DATE.year}년 출생만 계산할 수 있습니다.")
    if not_after is not None and solar > not_after:
        raise ManseryeokError("미래 날짜는 입력할 수 없습니다.")
    if any(start <= solar <= end for start, end in _DST_PERIODS):
        raise ManseryeokError("서머타임 기간(1987·1988년) 출생은 아직 지원하지 않습니다.")


def _local_time_offset_minutes(province: str | None) -> int:
    try:
        longitude = PROVINCE_LONGITUDE[province if province is not None else DEFAULT_PROVINCE]
    except KeyError:
        raise ManseryeokError("알 수 없는 시·도입니다.") from None
    return round((longitude - _STANDARD_MERIDIAN) * _MINUTES_PER_DEGREE)


def _time_window(solar: date, period: TimePeriod | None) -> tuple[datetime, datetime]:
    day_start = datetime.combine(solar, time(0, 0))
    noon = day_start + timedelta(hours=12)
    if period == "am":
        return day_start, noon
    if period == "pm":
        return noon, day_start + timedelta(days=1)
    return day_start, day_start + timedelta(days=1)


# ---------- 간지 계산 ----------

def _gz(index: int) -> str:
    return STEMS[index % 10] + BRANCHES[index % 12]


def _day_index(d: date) -> int:
    return (d.toordinal() + _DAY_CYCLE_OFFSET) % 60


@lru_cache(maxsize=256)
def _jie_of_lunar_year(lunar_year: int) -> tuple[tuple[datetime, str], ...]:
    """해당 음력 해의 절기표에 들어 있는 12절 시각(KST). 앞뒤 해 일부 포함."""
    out = []
    for key, s in Solar.fromYmd(lunar_year, 6, 1).getLunar().getJieQiTable().items():
        name = _JIE_ALIAS.get(key, key)
        if name in _JIE_TO_BRANCH:
            # 초는 버린다(분 단위 내림) — 모듈 docstring 참고
            beijing = datetime(s.getYear(), s.getMonth(), s.getDay(), s.getHour(), s.getMinute())
            out.append((beijing + _BEIJING_TO_KST, name))
    return tuple(out)


@lru_cache(maxsize=256)
def _jie_around(year: int) -> tuple[tuple[datetime, str], ...]:
    """양력 year 전후(전전해 12월~이듬해 3월)의 12절 시각, 시간순."""
    seen: set[tuple[datetime, str]] = set()
    for y in (year - 1, year, year + 1):
        seen.update(_jie_of_lunar_year(y))
    return tuple(sorted(seen))


def _year_month_at(instant: datetime) -> tuple[str, str]:
    branch = lichun_year = None
    for at, name in _jie_around(instant.year):
        if at > instant:
            break
        branch = _JIE_TO_BRANCH[name]
        if name == "立春":
            lichun_year = at.year
    if branch is None or lichun_year is None:  # _jie_around 범위상 발생하지 않음
        raise ManseryeokError("절기 정보를 찾지 못했습니다.")
    cycle = (lichun_year - 4) % 60  # 1984년 = 甲子
    year_stem = cycle % 10
    from_yin = (BRANCHES.index(branch) - 2) % 12  # 寅월부터 센 순서
    month_stem = ((year_stem % 5) * 2 + 2 + from_yin) % 10  # 오호둔: 甲己년 → 丙寅월
    return _gz(cycle), STEMS[month_stem] + branch


def _year_month_candidates(start: datetime, end: datetime) -> list[tuple[str, str]]:
    """[start, end) 동안 가능한 (연주, 월주). 구간 안에 절(節)이 있으면 2개가 된다."""
    candidates = [_year_month_at(start)]
    for at, _ in _jie_around(start.year):
        if start < at < end:
            value = _year_month_at(at)
            if value not in candidates:
                candidates.append(value)
    return candidates


def _day_and_hour(local: datetime) -> tuple[str, str]:
    d = local.date()
    day_index = _day_index(d)
    # 야자시 구분: 23시대 일주는 당일, 시주 천간은 다음 날 일간 기준
    stem_for_hour = _day_index(d + timedelta(days=1)) % 10 if local.hour == 23 else day_index % 10
    t = local.hour + local.minute / 60 + local.second / 3600
    branch_index = 0 if (t >= 23 or t < 1) else int((t + 1) // 2)
    hour_stem = ((stem_for_hour % 5) * 2 + branch_index) % 10  # 오자둔: 甲己일 → 甲子시
    return _gz(day_index), STEMS[hour_stem] + BRANCHES[branch_index]
