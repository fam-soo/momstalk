import sys
from datetime import date, timedelta
from korean_lunar_calendar import KoreanLunarCalendar
from lunar_python import Solar
from sajupy import SajuCalculator
sys.stdout.reconfigure(encoding="utf-8")
df = SajuCalculator().data
by = {(r.year, r.month, r.day): r for r in df.itertuples()}
k = KoreanLunarCalendar()
for y in (2015, 2016, 2017, 2019, 2033):
    d, first, last, n, same_cn = date(y, 1, 1), None, None, 0, 0
    while d.year == y:
        r = by[(d.year, d.month, d.day)]
        k.setSolarDate(d.year, d.month, d.day)
        csv_l = (int(r.lunar_year), int(r.lunar_month), int(r.lunar_day))
        if csv_l != (k.lunarYear, k.lunarMonth, k.lunarDay):
            l = Solar.fromYmd(d.year, d.month, d.day).getLunar()
            cn = (l.getYear(), abs(l.getMonth()), l.getDay())
            same_cn += cn == csv_l
            n += 1; first = first or (d, csv_l, (k.lunarYear, k.lunarMonth, k.lunarDay, k.isIntercalation), cn); last = d
        d += timedelta(days=1)
    print(y, "불일치", n, "일 | CSV==중국력", same_cn, "| 시작", first, "| 끝", last)
