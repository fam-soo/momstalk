"""sajupy 0.2.0 검증 스크립트.

기준(reference)
- 절기 시각: lunar_python(6tail, MIT) 천문 계산값(베이징시 UTC+8) + 1시간 = KST
- 일진: 율리우스일 산술(lunar_python 일진과 교차 확인)
- 음력·윤달: korean_lunar_calendar(KASI 기준, MIT)
- 연주: 입춘 시각 기준 / 월주: 12절(節) 시각 기준 + 오호둔 / 시주: 오자둔
- 절기 비교는 실제 시각(KST)으로, 시주·일주는 (보정 시) 지방평균태양시로 판단

실행: <venv>/Scripts/python -I verify_sajupy.py <출력 폴더>
"""
import csv
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from korean_lunar_calendar import KoreanLunarCalendar
from lunar_python import Solar
from sajupy import SajuCalculator

sys.stdout.reconfigure(encoding="utf-8")  # Windows cp949 콘솔에서 한자 출력 오류 방지
random.seed(20261220)  # 재현용 고정 시드
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

STEMS = "甲乙丙丁戊己庚辛壬癸"
BR = "子丑寅卯辰巳午未申酉戌亥"
JIE = {"立春": "寅", "惊蛰": "卯", "清明": "辰", "立夏": "巳", "芒种": "午", "小暑": "未",
       "立秋": "申", "白露": "酉", "寒露": "戌", "立冬": "亥", "大雪": "子", "小寒": "丑"}
ALIAS = {"LI_CHUN": "立春", "JING_ZHE": "惊蛰", "XIAO_HAN": "小寒", "DA_XUE": "大雪"}
# sajupy CSV 표기 → lunar_python 표기
CSV_NAME = {"立春": "立春", "驚蟄": "惊蛰", "淸明": "清明", "清明": "清明", "立夏": "立夏", "芒種": "芒种",
            "小暑": "小暑", "立秋": "立秋", "白露": "白露", "寒露": "寒露", "立冬": "立冬", "大雪": "大雪", "小寒": "小寒"}

calc = SajuCalculator()
df = calc.data

# ---------- 기준 계산 ----------
_jie_by_year: dict[int, set] = {}


def _jie_of_lunar_year(y: int) -> set:
    if y not in _jie_by_year:
        s = set()
        for k, v in Solar.fromYmd(y, 6, 1).getLunar().getJieQiTable().items():
            name = ALIAS.get(k, k)
            if name in JIE:
                dt = datetime(v.getYear(), v.getMonth(), v.getDay(), v.getHour(), v.getMinute(), v.getSecond())
                s.add((dt + timedelta(hours=1), name))  # UTC+8 → KST
        _jie_by_year[y] = s
    return _jie_by_year[y]


def jie_around(y: int) -> list:
    out = set()
    for yy in (y - 1, y, y + 1):
        out |= _jie_of_lunar_year(yy)
    return sorted(out)


def ref_year_month(T: datetime) -> tuple[str, str]:
    js = jie_around(T.year)
    prev = [x for x in js if x[0] <= T][-1]
    branch = JIE[prev[1]]
    lichun = [dt for dt, n in js if n == "立春" and dt <= T][-1]
    yi = (lichun.year - 4) % 60
    ys = yi % 10
    k = (BR.index(branch) - 2) % 12
    start = (ys % 5) * 2 + 2
    return STEMS[ys] + BR[yi % 12], STEMS[(start + k) % 10] + branch


_DAY_OFFSET = None


def day_gz(d: date) -> str:
    global _DAY_OFFSET
    if _DAY_OFFSET is None:
        anchor = date(2000, 1, 1)
        gz = Solar.fromYmd(2000, 1, 1).getLunar().getDayInGanZhi()
        idx = next(i for i in range(60) if STEMS[i % 10] + BR[i % 12] == gz)
        _DAY_OFFSET = (idx - anchor.toordinal()) % 60
    i = (d.toordinal() + _DAY_OFFSET) % 60
    return STEMS[i % 10] + BR[i % 12]


def ref_hour(day_stem: str, h: int, m: int) -> str:
    t = h + m / 60
    bi = 0 if (t >= 23 or t < 1) else int((t + 1) // 2)
    return STEMS[((STEMS.index(day_stem) % 5) * 2 + bi) % 10] + BR[bi]


def ref_saju(T: datetime, early_zi: bool = True, lon: float | None = None) -> tuple:
    """T: KST 표준시. lon이 있으면 시·일은 지방평균태양시, 연·월은 실제 시각으로 판단."""
    yp, mp = ref_year_month(T)
    L = T + timedelta(minutes=(lon - 135) * 4) if lon is not None else T
    d = L.date()
    if L.hour == 23:
        nd = d + timedelta(days=1)
        dp = day_gz(d) if early_zi else day_gz(nd)
        hp = ref_hour(day_gz(nd)[0], L.hour, L.minute)
    else:
        dp = day_gz(d)
        hp = ref_hour(dp[0], L.hour, L.minute)
    return yp, mp, dp, hp


def saju(T: datetime, early_zi: bool = True, lon: float | None = None) -> tuple:
    r = calc.calculate_saju(T.year, T.month, T.day, T.hour, T.minute,
                            longitude=lon, use_solar_time=lon is not None, early_zi_time=early_zi)
    return r["year_pillar"], r["month_pillar"], r["day_pillar"], r["hour_pillar"]


summary: dict = {}

# ---------- 전수 검사 A: 일주 ----------
for _ in range(500):  # 산술 일진 ↔ lunar_python 교차 확인
    d = date(1900, 1, 1) + timedelta(days=random.randrange(73000))
    assert day_gz(d) == Solar.fromYmd(d.year, d.month, d.day).getLunar().getDayInGanZhi()
bad_day = [(r.year, r.month, r.day, r.day_pillar, day_gz(date(r.year, r.month, r.day)))
           for r in df.itertuples() if r.day_pillar != day_gz(date(r.year, r.month, r.day))]
summary["A_day_pillar"] = {"rows": len(df), "mismatch": len(bad_day), "examples": bad_day[:5]}

# ---------- 전수 검사 B: 절기 시각 ----------
term_rows = df[df["solar_term_hanja"].isin(CSV_NAME.keys())]
diffs, wrong_day, by_era = [], [], {}
for r in term_rows.itertuples():
    if r.year < 1901 or r.year > 2099:
        continue
    name = CSV_NAME[r.solar_term_hanja]
    ref = [dt for dt, n in jie_around(r.year) if n == name and abs((dt.date() - date(r.year, r.month, r.day)).days) <= 2]
    if not ref:
        continue
    ref_dt = ref[0]
    s = str(int(float(r.term_time)))
    csv_dt = datetime(int(s[:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]))
    diff = round((csv_dt - ref_dt).total_seconds() / 60, 1)
    diffs.append(diff)
    era = "1901-1953" if r.year < 1954 else "1954-1961" if r.year <= 1961 else "1962-2099"
    by_era.setdefault(era, []).append(diff)
    if ref_dt.date() != date(r.year, r.month, r.day):
        wrong_day.append((str(date(r.year, r.month, r.day)), name, str(ref_dt)))


def dist(xs):
    a = [abs(x) for x in xs]
    return {"n": len(xs), "le1min": sum(x <= 1 for x in a), "le5min": sum(x <= 5 for x in a),
            "gt5min": sum(x > 5 for x in a), "max_abs": max(a) if a else None,
            "median": sorted(xs)[len(xs) // 2] if xs else None}


summary["B_term_time"] = {"all": dist(diffs), "by_era": {k: dist(v) for k, v in by_era.items()},
                          "term_on_wrong_date": len(wrong_day), "examples": wrong_day[:5]}

# ---------- 전수 검사 C: 절기가 없는 날의 연·월주 (정오 기준) ----------
bad_ym = []
for r in df.itertuples():
    if r.year < 1901 or r.year > 2099 or isinstance(r.solar_term_hanja, str):
        continue
    yp, mp = ref_year_month(datetime(r.year, r.month, r.day, 12))
    if (r.year_pillar, r.month_pillar) != (yp, mp):
        bad_ym.append((r.year, r.month, r.day, r.year_pillar, r.month_pillar, yp, mp))
summary["C_year_month_non_term_days"] = {"mismatch": len(bad_ym), "examples": bad_ym[:5]}

# ---------- 전수 검사 D: 음력 (KASI 기준, 1900-02-01 ~ 2050-11-18) ----------
klc = KoreanLunarCalendar()
bad_lunar, checked = [], 0
dup = int(df.duplicated(["year", "month", "day"]).sum())
summary["csv_shape"] = {"rows": len(df), "duplicate_dates": dup,
                        "first": f"{df.iloc[0].year}-{df.iloc[0].month}-{df.iloc[0].day}",
                        "last": f"{df.iloc[-1].year}-{df.iloc[-1].month}-{df.iloc[-1].day}"}
by_date = {(r.year, r.month, r.day): r for r in df.itertuples()}
d = date(1900, 2, 1)
while d <= date(2050, 11, 18):
    r = by_date[(d.year, d.month, d.day)]
    if klc.setSolarDate(d.year, d.month, d.day):
        checked += 1
        if (int(r.lunar_year), int(r.lunar_month), int(r.lunar_day)) != (klc.lunarYear, klc.lunarMonth, klc.lunarDay):
            bad_lunar.append((str(d), (int(r.lunar_year), int(r.lunar_month), int(r.lunar_day)),
                              (klc.lunarYear, klc.lunarMonth, klc.lunarDay, klc.isIntercalation)))
    d += timedelta(days=1)
summary["D_lunar"] = {"checked": checked, "mismatch": len(bad_lunar), "examples": bad_lunar[:5]}

# ---------- 50건 대조 ----------
cases = []  # (분류, T, early_zi, lon, 비고)
# 1) 일반 20건 (2005~2025)
for _ in range(20):
    T = datetime(2005, 1, 1) + timedelta(minutes=random.randrange(21 * 365 * 24 * 60))
    cases.append(("일반", T.replace(second=0), True, None, ""))
# 2) 절기 경계 12건: 절기 10분 전/후 (입춘 2쌍 포함)
picks = [(2010, "立春"), (2019, "立春"), (2012, "惊蛰"), (2016, "芒种"), (2021, "白露"), (2024, "小寒")]
for y, name in picks:
    jt = [dt for dt, n in jie_around(y) if n == name and dt.year == y][0].replace(second=0)
    cases.append(("절기 경계", jt - timedelta(minutes=10), True, None, f"{name} {jt:%m-%d %H:%M} 10분 전"))
    cases.append(("절기 경계", jt + timedelta(minutes=10), True, None, f"{name} {jt:%m-%d %H:%M} 10분 후"))
# 3) 자시 8건
for dd in (date(2015, 3, 10), date(2020, 11, 2)):
    for hh, mm in ((23, 10), (23, 50), (0, 10), (0, 50)):
        cases.append(("자시", datetime(dd.year, dd.month, dd.day, hh, mm), hh != 23 or dd.year == 2015, None,
                      "야자시 구분(기본)" if (hh != 23 or dd.year == 2015) else "23시 일진 교체(early_zi_time=False)"))
# 4) 음력 윤달 6건은 아래에서 별도 처리
# 5) 진태양시 4건 (서울 경도 126.98)
cases.append(("진태양시", datetime(2018, 5, 15, 9, 10), True, 126.98, "시 경계"))
cases.append(("진태양시", datetime(2018, 5, 15, 9, 40), True, 126.98, "시 경계"))
jt = [dt for dt, n in jie_around(2022) if n == "立夏" and dt.year == 2022][0].replace(second=0)
cases.append(("진태양시", jt + timedelta(minutes=15), True, 126.98, f"立夏 {jt:%m-%d %H:%M} 15분 후"))
jt = [dt for dt, n in jie_around(2017) if n == "立春" and dt.year == 2017][0].replace(second=0)
cases.append(("진태양시", jt + timedelta(minutes=20), True, 126.98, f"立春 {jt:%m-%d %H:%M} 20분 후"))
# 3-보강) 23시 일진 교체 방식 + 다음날 절기 (월주 오류 의심 경로)
jt = [dt for dt, n in jie_around(2023) if n == "立夏" and dt.year == 2023][0]
cases.append(("자시", datetime(jt.year, jt.month, jt.day, 23, 30) - timedelta(days=1), False, None,
              f"23시 일진 교체 + 다음날 立夏 {jt:%H:%M}"))
jt = [dt for dt, n in jie_around(2018) if n == "立春" and dt.year == 2018][0]
cases.append(("자시", datetime(jt.year, jt.month, jt.day, 23, 30) - timedelta(days=1), False, None,
              f"23시 일진 교체 + 다음날 立春 {jt:%H:%M}"))

rows = []
for cat, T, ez, lon, note in cases:
    got, exp = saju(T, ez, lon), ref_saju(T, ez, lon)
    rows.append({"분류": cat, "입력(KST)": f"{T:%Y-%m-%d %H:%M}", "비고": note,
                 "sajupy": " ".join(got), "기준": " ".join(exp),
                 "불일치": ",".join(n for n, a, b in zip(("연", "월", "일", "시"), got, exp) if a != b) or "-"})

leap_cases = [(2006, 7, 15), (2009, 5, 1), (2012, 3, 15), (2017, 5, 15), (2020, 4, 15), (2023, 2, 15)]
for y, m, dd in leap_cases:
    k = KoreanLunarCalendar()
    ok = k.setLunarDate(y, m, dd, True)
    exp = f"{k.solarYear}-{k.solarMonth:02d}-{k.solarDay:02d}" if ok else "윤달 없음"
    try:
        got = calc.lunar_to_solar(y, m, dd, is_leap_month=True)["solar_date"]
    except ValueError as e:
        got = f"오류: {e}"
    s2l = "-"
    if ok:
        back = calc.solar_to_lunar(k.solarYear, k.solarMonth, k.solarDay)
        s2l = "윤달 표시 맞음" if back["is_leap_month"] else "윤달 표시 누락"
    rows.append({"분류": "음력 윤달", "입력(KST)": f"음력 {y}-윤{m}-{dd}", "비고": f"역변환 {s2l}",
                 "sajupy": got, "기준": exp, "불일치": "-" if got == exp else "양력일"})

with open(OUT / "cases.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

summary["cases"] = {"total": len(rows), "mismatch": sum(r["불일치"] != "-" for r in rows)}
leap_flag = [r["비고"] for r in rows if r["분류"] == "음력 윤달"]
summary["leap_flag"] = {k: leap_flag.count(k) for k in set(leap_flag)}

# 시간 모름 영향: 2005~2025 중 절(節)이 든 날 비율
days = (date(2025, 12, 31) - date(2005, 1, 1)).days + 1
jdays = {dt.date() for y in range(2005, 2026) for dt, n in jie_around(y) if 2005 <= dt.year <= 2025}
summary["unknown_time_ambiguous_days"] = {"days": days, "jie_days": len(jdays), "ratio": round(len(jdays) / days, 4)}

(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
for r in rows:
    print(" | ".join(r.values()))
