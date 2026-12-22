"""만세력 계산 모듈 테스트.

기대값 출처: 한국천문연구원(KASI) 공표 절기 시각, korean_lunar_calendar(KASI 음력),
lunar_python 八字(별도 구현). 교차 검증은 고정 시드로 재현 가능하다.
"""
import random
from datetime import date, datetime, timedelta

import pytest
from lunar_python import Solar

from app.services.saju.manseryeok import (
    DEFAULT_PROVINCE,
    MAX_DATE,
    MIN_DATE,
    PROVINCE_LONGITUDE,
    BirthInput,
    ManseryeokError,
    _civil_to_kst,
    _jie_around,
    calculate_pillars,
)

# 시·도 미입력 시 기본 보정(서울 -32분). 시주·일주 기대값은 이 지방시 기준이다.
_DEFAULT_OFFSET = timedelta(minutes=round((PROVINCE_LONGITUDE[DEFAULT_PROVINCE] - 135) * 4))


def _four(p) -> tuple:
    return p.year, p.month, p.day, p.hour


# ---------- 고정 기대값 ----------

@pytest.mark.parametrize("hour, minute, expected", [
    # 2024 입춘 KASI 17:27 — 직전은 癸卯년 乙丑월, 직후는 甲辰년 丙寅월. 시주는 지방시 16:54·16:56(申시)
    (17, 26, ("癸卯", "乙丑", "戊戌", "庚申")),
    (17, 28, ("甲辰", "丙寅", "戊戌", "庚申")),
])
def test_lichun_boundary(hour, minute, expected):
    assert _four(calculate_pillars(BirthInput(2024, 2, 4, hour=hour, minute=minute))) == expected


@pytest.mark.parametrize("args, expected", [
    ((2014, 6, 30, 3, 6), ("甲午", "庚午", "壬申", "辛丑")),  # 지방시 02:34
    ((2020, 11, 5, 7, 30), ("庚子", "丙戌", "壬子", "癸卯")),  # 지방시 06:58
])
def test_known_charts(args, expected):
    y, m, d, h, mi = args
    assert _four(calculate_pillars(BirthInput(y, m, d, hour=h, minute=mi))) == expected


def test_birth_in_same_minute_as_jie_counts_as_new_month():
    # 2024 입춘 17:27:07 → 분 단위 내림 17:27. 그 분에 태어나면 새해·새 달
    p = calculate_pillars(BirthInput(2024, 2, 4, hour=17, minute=27))
    assert (p.year, p.month) == ("甲辰", "丙寅")


def test_jie_in_last_minute_of_day():
    # 1964 白露 23:59:26 → 23:59. 23:59 출생은 새 달, 시각 모름(오후)이면 후보 2개
    assert calculate_pillars(BirthInput(1964, 9, 7, hour=23, minute=58)).month == "壬申"
    assert calculate_pillars(BirthInput(1964, 9, 7, hour=23, minute=59)).month == "癸酉"
    p = calculate_pillars(BirthInput(1964, 9, 7, time_period="pm"))
    assert p.year_month_candidates == (("甲辰", "壬申"), ("甲辰", "癸酉"))


@pytest.mark.parametrize("args, day, hour", [
    # 입력은 KST, 괄호는 서울 지방시
    ((2015, 3, 10, 23, 31), "乙酉", "丁亥"),  # (22:59)
    ((2015, 3, 10, 23, 32), "乙酉", "戊子"),  # (23:00) 당일 일주, 다음 날(丙) 일간 기준 시주
    ((2015, 3, 11, 0, 31), "乙酉", "戊子"),  # (3/10 23:59)
    ((2015, 3, 11, 0, 32), "丙戌", "戊子"),  # (3/11 00:00)
])
def test_yajasi_boundaries(args, day, hour):
    y, m, d, h, mi = args
    p = calculate_pillars(BirthInput(y, m, d, hour=h, minute=mi))
    assert (p.day, p.hour) == (day, hour)


def test_missing_province_defaults_to_seoul():
    for h, mi in ((0, 10), (9, 31), (9, 32), (23, 31), (23, 32)):
        assert calculate_pillars(BirthInput(2018, 5, 15, hour=h, minute=mi)) == \
            calculate_pillars(BirthInput(2018, 5, 15, hour=h, minute=mi, province="서울"))


def test_local_time_correction_can_move_day_pillar_to_previous_day():
    # 서울 00:10 → 지방시 전날 23:38. 야자시 규칙상 일주는 전날(甲申), 시주는 당일(乙) 일간 기준 丙子
    p = calculate_pillars(BirthInput(2015, 3, 10, hour=0, minute=10, province="서울"))
    assert (p.day, p.hour) == ("甲申", "丙子")


@pytest.mark.parametrize("minute, hour", [(31, "甲辰"), (32, "乙巳")])
def test_local_time_correction_is_whole_minutes(minute, hour):
    # 서울 보정 -32분(정수 반올림): 09:31 → 08:59 辰시, 09:32 → 09:00 巳시
    assert calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=minute, province="서울")).hour == hour


def test_range_edges():
    first = calculate_pillars(BirthInput(1962, 1, 1, hour=0))
    assert (first.year, first.month) == ("辛丑", "庚子")
    last = calculate_pillars(BirthInput(2050, 11, 18, hour=23, minute=59))
    assert (last.year, last.month) == ("庚午", "丁亥")


def test_local_time_correction_affects_hour_only():
    # 서울 경도 보정 약 -32분: 09:10 → 08:38(辰시), 보정 없으면 巳시
    assert calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=10, province="서울")).hour == "甲辰"
    assert calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=40, province="서울")).hour == "乙巳"
    # 부산은 -24분: 09:30 → 09:06 巳시, 서울은 08:58 辰시
    assert calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=30, province="부산")).hour == "乙巳"
    assert calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=30, province="서울")).hour == "甲辰"
    # 2022 입하 21:25(KST). 월주는 실제 시각으로 판단하므로 보정해도 입하 이후면 새 달
    after = calculate_pillars(BirthInput(2022, 5, 5, hour=21, minute=30, province="서울"))
    assert (after.month, after.hour) == ("乙巳", "壬戌")
    before = calculate_pillars(BirthInput(2022, 5, 5, hour=21, minute=20, province="서울"))
    assert before.month == "甲辰"


@pytest.mark.parametrize("lunar, expected_day", [
    ((2016, 1, 1, False), "庚申"),  # 2016 설날 = 양력 02-08
    ((2020, 4, 15, True), "庚辰"),  # 윤4월 15일 = 양력 06-06
    ((2020, 4, 15, False), "庚戌"),  # 평4월 15일 = 양력 05-07
])
def test_lunar_input(lunar, expected_day):
    y, m, d, leap = lunar
    p = calculate_pillars(BirthInput(y, m, d, is_lunar=True, is_leap_month=leap, hour=12))
    assert p.day == expected_day


# ---------- 출생시각 모름 ----------

def test_unknown_time_normal_day_is_complete():
    p = calculate_pillars(BirthInput(2020, 11, 5))
    assert (p.year, p.month, p.day, p.hour) == ("庚子", "丙戌", "壬子", None)
    assert p.is_complete and not p.needs_time_period


def test_unknown_time_on_lichun_asks_period():
    p = calculate_pillars(BirthInput(2024, 2, 4))
    assert not p.is_complete and p.needs_time_period
    assert p.year_month_candidates == (("癸卯", "乙丑"), ("甲辰", "丙寅"))
    assert p.day == "戊戌"


def test_unknown_time_am_resolves_when_jie_is_pm():
    p = calculate_pillars(BirthInput(2024, 2, 4, time_period="am"))
    assert (p.year, p.month) == ("癸卯", "乙丑") and not p.needs_time_period


def test_unknown_time_pm_still_ambiguous_returns_candidates():
    p = calculate_pillars(BirthInput(2024, 2, 4, time_period="pm"))
    assert p.year is None and p.month is None
    assert len(p.year_month_candidates) == 2 and not p.needs_time_period


def test_unknown_time_matches_minute_level_results():
    """2005~2025 절(節)이 든 날마다, 시각 모름 결과가 그 구간의 실제 분 단위 결과 집합과 같은지 확인."""
    windows = {None: (0, 1440), "am": (0, 720), "pm": (720, 1440)}
    for year in range(2005, 2026):
        for at, _ in _jie_around(year):
            if at.year != year:
                continue
            d = at.date()
            jie_minute = at.hour * 60 + at.minute
            for period, (lo, hi) in windows.items():
                samples = {lo, hi - 1} | {m for m in (jie_minute - 1, jie_minute) if lo <= m < hi}
                actual = set()
                for m in samples:
                    p = calculate_pillars(BirthInput(d.year, d.month, d.day, hour=m // 60, minute=m % 60))
                    actual.add((p.year, p.month))
                got = calculate_pillars(BirthInput(d.year, d.month, d.day, time_period=period))
                expected = set(got.year_month_candidates) if not got.is_complete else {(got.year, got.month)}
                assert expected == actual, (d, period)


# ---------- 입력 검증 ----------

@pytest.mark.parametrize("birth, kwargs", [
    (BirthInput(MIN_DATE.year - 1, 12, 31, hour=12), {}),
    (BirthInput(2050, 11, 19, hour=12), {}),
    (BirthInput(1987, 5, 10, hour=2, minute=30), {}),  # 서머타임 시작으로 건너뛴 시각
    (BirthInput(2023, 2, 29), {}),
    (BirthInput(2016, 5, 1, is_lunar=True, is_leap_month=True), {}),  # 2016년엔 윤5월 없음
    (BirthInput(2020, 4, 15, is_leap_month=True), {}),  # 양력에 윤달 지정
    (BirthInput(2020, 1, 1, hour=24), {}),
    (BirthInput(2020, 1, 1, province="평양"), {}),
    (BirthInput(2020, 1, 1, time_period="noon"), {}),  # type: ignore[arg-type]
    (BirthInput(2026, 12, 21, hour=9), {"not_after": date(2026, 12, 20)}),
    (BirthInput(2020, 1, 1, hour="9"), {}),  # type: ignore[arg-type]
    (BirthInput(2020, 1, 1, hour=True), {}),  # type: ignore[arg-type]
    (BirthInput("2020", 1, 1), {}),  # type: ignore[arg-type]
    (BirthInput(2020, 1, 1, province=["서울"]), {}),  # type: ignore[arg-type]
])
def test_invalid_input_raises(birth, kwargs):
    with pytest.raises(ManseryeokError):
        calculate_pillars(birth, **kwargs)


def test_error_does_not_chain_exception_with_input():
    # date(99999, ...)의 원인 예외 메시지에 연도가 들어가므로 체인을 끊어야 한다
    with pytest.raises(ManseryeokError) as e:
        calculate_pillars(BirthInput(99999, 1, 1))
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_error_message_does_not_echo_birth_date():
    with pytest.raises(ManseryeokError) as e:
        calculate_pillars(BirthInput(2023, 2, 29))
    assert "2023" not in str(e.value) and "29" not in str(e.value)


# ---------- 독립 구현(lunar_python 八字)과 교차 검증 ----------

def _reference(t: datetime) -> tuple:
    """lunar_python 기준값. 연·월주는 같은 순간의 베이징 시각으로, 일·시주는 서울 지방시로 계산."""
    bj = t - timedelta(hours=1)
    lt = t + _DEFAULT_OFFSET
    ym = Solar.fromYmdHms(bj.year, bj.month, bj.day, bj.hour, bj.minute, 0).getLunar().getEightChar()
    dh = Solar.fromYmdHms(lt.year, lt.month, lt.day, lt.hour, lt.minute, 0).getLunar().getEightChar()
    dh.setSect(2)  # 23시대 일주는 당일(야자시 구분)
    return ym.getYear(), ym.getMonth(), dh.getDay(), dh.getTime()


def _instants_for_cross_check() -> list[datetime]:
    rng = random.Random(20261220)
    span = int((datetime.combine(MAX_DATE, datetime.min.time()) - datetime.combine(MIN_DATE, datetime.min.time())).total_seconds() // 60)
    out = [datetime.combine(MIN_DATE, datetime.min.time()) + timedelta(minutes=rng.randrange(span)) for _ in range(300)]
    # 자녀 연령대(2005~2025)와 시각 보정이 있는 해(1950~61·1987·88) 모든 절(節) 시각 ±1분
    for year in [*range(1950, 1962), 1987, 1988, *range(2005, 2026)]:
        for at, _ in _jie_around(year):
            if at.year == year:
                base = at.replace(second=0)
                out += [base - timedelta(minutes=1), base + timedelta(minutes=2)]
    return out


def test_cross_check_with_independent_implementation():
    mismatches = []
    for t in _instants_for_cross_check():
        try:
            kst = _civil_to_kst(t, strict=True)
        except ManseryeokError:
            continue  # 서머타임 시작으로 건너뛴 시각
        got = _four(calculate_pillars(BirthInput(t.year, t.month, t.day, hour=t.hour, minute=t.minute)))
        if got != _reference(kst):
            mismatches.append((t.isoformat(), got, _reference(kst)))
    assert mismatches == []



# ---------- 시계 시각 → KST (서머타임·UTC+8:30) ----------

def _seoul_or_skip():
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        return zoneinfo.ZoneInfo("Asia/Seoul")
    except Exception:
        pytest.skip("tzdata 없음")


def test_offset_table_matches_tzdata():
    """내장 전환표가 IANA tzdata(Asia/Seoul)의 1950~2051년 전환 목록과 분 단위까지 같은지."""
    from datetime import timezone
    from app.services.saju.manseryeok import _OFFSET_TRANSITIONS
    seoul = _seoul_or_skip()

    def off(t):
        return int(t.replace(tzinfo=timezone.utc).astimezone(seoul).utcoffset().total_seconds() // 60)
    found, t, prev = [], datetime(1949, 12, 31, 0, 0), None
    while t < datetime(2051, 1, 1):
        cur = off(t)
        if cur != prev:
            lo = t - timedelta(minutes=30) if prev is not None else t
            while off(lo) != cur:
                lo += timedelta(minutes=1)
            found.append((lo, cur))
            prev = cur
        t += timedelta(minutes=30)
    assert found[1:] == list(_OFFSET_TRANSITIONS[1:]) and found[0][1] == _OFFSET_TRANSITIONS[0][1]


def test_civil_to_kst_matches_zoneinfo_around_every_transition():
    """전환 시각 앞뒤 3시간을 1분 단위로 zoneinfo(fold=0) 역변환과 대조. 건너뛴 시각은 오류여야 한다."""
    from datetime import timezone
    from app.services.saju.manseryeok import _OFFSET_TRANSITIONS
    seoul = _seoul_or_skip()
    for at, _ in _OFFSET_TRANSITIONS[1:]:
        civil_at = at.replace(tzinfo=timezone.utc).astimezone(seoul).replace(tzinfo=None)
        t = civil_at - timedelta(hours=3)
        while t < civil_at + timedelta(hours=3):
            aware = t.replace(tzinfo=seoul, fold=0)
            roundtrip = aware.astimezone(timezone.utc).astimezone(seoul).replace(tzinfo=None)
            if roundtrip != t:  # 존재하지 않는 시각
                with pytest.raises(ManseryeokError):
                    _civil_to_kst(t, strict=True)
            else:
                expected = aware.astimezone(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
                assert _civil_to_kst(t, strict=True) == expected, t
            t += timedelta(minutes=1)


def test_dst_birth_equals_one_hour_earlier_kst():
    # 1987-07-01 12:00(서머타임, UTC+10) = KST 11:00
    dst = calculate_pillars(BirthInput(1987, 7, 1, hour=12))
    assert _civil_to_kst(datetime(1987, 7, 1, 12, 0), strict=True) == datetime(1987, 7, 1, 11, 0)
    assert _four(dst) == _reference(datetime(1987, 7, 1, 11, 0))


def test_utc_830_period_and_its_dst():
    assert _civil_to_kst(datetime(1958, 1, 15, 12, 0), strict=True) == datetime(1958, 1, 15, 12, 30)  # UTC+8:30
    assert _civil_to_kst(datetime(1958, 7, 15, 12, 0), strict=True) == datetime(1958, 7, 15, 11, 30)  # UTC+9:30
    assert _four(calculate_pillars(BirthInput(1958, 7, 15, hour=12))) == _reference(datetime(1958, 7, 15, 11, 30))


def test_dst_end_repeated_hour_uses_first_pass():
    # 1987-10-11 02:30은 두 번 지난다 → 서머타임(UTC+10) 쪽 = KST 01:30
    assert _civil_to_kst(datetime(1987, 10, 11, 2, 30), strict=True) == datetime(1987, 10, 11, 1, 30)


def test_before_supported_range_rejected():
    with pytest.raises(ManseryeokError):
        calculate_pillars(BirthInput(1949, 12, 31, hour=12))
