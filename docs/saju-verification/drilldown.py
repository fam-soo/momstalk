"""verify_sajupy.py 결과 세부 분석: 연대별 분포, 중복 행, 기준값 상식 확인."""
import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.argv = [sys.argv[0], str(Path(__file__).parent / "results")]
import verify_sajupy as v  # noqa: E402  (전수 검사가 다시 돌지만 결과 재사용 목적)

out = {}
df = v.df

# 1) 기준값 상식 확인: 공표된 KASI 입춘 시각(KST)과 비교
known = {2020: "2020-02-04 18:03", 2023: "2023-02-04 11:42", 2024: "2024-02-04 17:27", 2025: "2025-02-03 23:10"}
sanity = {}
for y, k in known.items():
    ref = [dt for dt, n in v.jie_around(y) if n == "立春" and dt.year == y][0]
    row = df[(df.year == ref.year) & (df.month == ref.month) & (df.solar_term_hanja == "立春")]
    csv_t = str(int(float(row.iloc[0].term_time))) if len(row) else None
    sanity[y] = {"KASI_known": k, "ref": f"{ref:%Y-%m-%d %H:%M:%S}", "csv": csv_t}
out["sanity_lichun"] = sanity

# 2) 절기 시각 오차: 2000~2030
diffs = []
for r in df[df.solar_term_hanja.isin(v.CSV_NAME.keys()) & df.year.between(2000, 2030)].itertuples():
    name = v.CSV_NAME[r.solar_term_hanja]
    ref = [dt for dt, n in v.jie_around(r.year) if n == name and abs((dt.date() - date(r.year, r.month, r.day)).days) <= 2][0]
    s = str(int(float(r.term_time)))
    c = datetime(int(s[:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]))
    diffs.append(((c - ref).total_seconds() / 60, f"{r.year}-{r.month:02d}-{r.day:02d}", name, f"{ref:%H:%M}", f"{c:%H:%M}"))
a = sorted(abs(d[0]) for d in diffs)
out["term_2000_2030"] = {"n": len(a), "le1": sum(x <= 1 for x in a), "le5": sum(x <= 5 for x in a),
                         "le15": sum(x <= 15 for x in a), "gt15": sum(x > 15 for x in a),
                         "p50": a[len(a) // 2], "p90": a[int(len(a) * 0.9)], "max": a[-1],
                         "worst": sorted(diffs, key=lambda d: -abs(d[0]))[:6]}

# 3) 연·월주 오류(절기 없는 날) 연도 분포
bad_years = Counter()
for r in df.itertuples():
    if 1901 <= r.year <= 2099 and not isinstance(r.solar_term_hanja, str):
        if (r.year_pillar, r.month_pillar) != v.ref_year_month(datetime(r.year, r.month, r.day, 12)):
            bad_years[r.year] += 1
out["ym_bad_by_decade"] = dict(sorted(Counter((y // 10) * 10 for y in bad_years.elements()).items()))
out["ym_bad_2000_2030"] = {y: c for y, c in bad_years.items() if 2000 <= y <= 2030}

# 4) 음력 오류 연도 분포 (KASI 기준)
klc = v.KoreanLunarCalendar()
by_date = {(r.year, r.month, r.day): r for r in df.itertuples()}
lunar_bad = Counter()
d = date(1900, 2, 1)
while d <= date(2050, 11, 18):
    r = by_date[(d.year, d.month, d.day)]
    if klc.setSolarDate(d.year, d.month, d.day) and \
            (int(r.lunar_year), int(r.lunar_month), int(r.lunar_day)) != (klc.lunarYear, klc.lunarMonth, klc.lunarDay):
        lunar_bad[d.year] += 1
    d += timedelta(days=1)
out["lunar_bad_by_decade"] = dict(sorted(Counter((y // 10) * 10 for y in lunar_bad.elements()).items()))
out["lunar_bad_1960_2050"] = {y: c for y, c in sorted(lunar_bad.items()) if y >= 1960}

# 5) 중복 날짜 행
dups = df[df.duplicated(["year", "month", "day"], keep=False)]
out["duplicates"] = {"rows": len(dups),
                     "years": sorted(set(dups.year.tolist())),
                     "sample": dups.head(6).to_dict("records")}

# 6) 2005~2025 출생 영향 추정: 절기 시각 오차 구간에 걸리는 분(minute) 비율
mins = sum(abs(dd[0]) for dd in diffs if 2005 <= int(dd[1][:4]) <= 2025)
total = ((date(2026, 1, 1) - date(2005, 1, 1)).days) * 24 * 60
out["affected_share_2005_2025"] = {"misassigned_minutes": round(mins), "ratio": f"{mins / total:.6%}"}

Path(__file__).with_name("results").joinpath("drilldown.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
