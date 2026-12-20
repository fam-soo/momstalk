"""규칙표 v1 초안(docs/SAJU_RULESET_v1.md) 기준값 보정용 시뮬레이션.

가상 생년월일(2006-01-01~2025-12-31 매일 1건, 시각 무작위)을 만세력 모듈로 계산해
십성 점수·격·성향 선택·설문 힌트 분포를 본다. 실제 개인정보는 쓰지 않는다. 고정 시드.

실행(프로젝트 venv):
    python -I docs/saju-verification/simulate_ruleset_v1.py docs/saju-verification/results/ruleset_v1_simulation.json
"""
import json
import random
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.saju.manseryeok import BirthInput, calculate_pillars  # noqa: E402

STEMS = "甲乙丙丁戊己庚辛壬癸"
TEN = {
    (0, True): "비견", (0, False): "겁재", (1, True): "식신", (1, False): "상관",
    (2, True): "편재", (2, False): "정재", (3, True): "편관", (3, False): "정관",
    (4, True): "편인", (4, False): "정인",
}
GROUP = {"비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상", "편재": "재성", "정재": "재성",
         "편관": "관성", "정관": "관성", "편인": "인성", "정인": "인성"}
HIDDEN = {  # HJ-1 지장간(월률분야 일수, 여기 → 중기 → 본기)
    "子": [("壬", 10), ("癸", 20)], "丑": [("癸", 9), ("辛", 3), ("己", 18)],
    "寅": [("戊", 7), ("丙", 7), ("甲", 16)], "卯": [("甲", 10), ("乙", 20)],
    "辰": [("乙", 9), ("癸", 3), ("戊", 18)], "巳": [("戊", 7), ("庚", 7), ("丙", 16)],
    "午": [("丙", 10), ("己", 9), ("丁", 11)], "未": [("丁", 9), ("乙", 3), ("己", 18)],
    "申": [("戊", 7), ("壬", 7), ("庚", 16)], "酉": [("庚", 10), ("辛", 20)],
    "戌": [("辛", 9), ("丁", 3), ("戊", 18)], "亥": [("戊", 7), ("甲", 7), ("壬", 16)],
}
W_STEM = {"year": 1.0, "month": 1.0, "hour": 1.0}  # SC-1
W_BRANCH = {"year": 1.0, "month": 2.0, "day": 1.0, "hour": 1.0}  # SC-1 (월지 2배)
GROUP_TH, MEMBER_TH, TIE, MAX_SECONDARY, MAX_HINTS = 0.30, 0.20, 0.05, 2, 2
# 동점 처리(S-5, H-7): 점유율이 같으면 이 순서가 앞선 쪽. set 순회 순서에 기대지 않도록 명시
TEN_ORDER = ["비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인"]
FIELD_ORDER = ["management_need", "desired_style", "goals"]


def ten_god(day_stem: str, other: str) -> str:  # TG-1
    d, o = STEMS.index(day_stem), STEMS.index(other)
    return TEN[((o // 2 - d // 2) % 5, d % 2 == o % 2)]


def score(p: dict) -> dict[str, float]:  # SC-1~3
    ds, s = p["day"][0], Counter()
    for pos, w in W_STEM.items():
        if p.get(pos):
            s[ten_god(ds, p[pos][0])] += w
    for pos, w in W_BRANCH.items():
        if p.get(pos):
            for stem, days in HIDDEN[p[pos][1]]:
                s[ten_god(ds, stem)] += w * days / 30
    total = sum(s.values())
    return {k: v / total for k, v in s.items()}


GYEOK_EXCLUDE_RESIDUAL = "子卯酉"  # GK-1(검수 반영): 왕지 여기는 투출 후보에서 제외


def gyeok(p: dict) -> str:  # GK-1~2
    ds = p["day"][0]
    shown = {p[pos][0] for pos in ("year", "month", "hour") if p.get(pos)}
    hidden = HIDDEN[p["month"][1]]
    candidates = hidden[1:] if p["month"][1] in GYEOK_EXCLUDE_RESIDUAL else hidden
    for stem, _ in reversed(candidates):
        if stem in shown:
            return ten_god(ds, stem)
    return ten_god(ds, hidden[-1][0])


def select_traits(p: dict) -> tuple[list[str], dict[str, float]]:  # S-1~4
    sc = score(p)
    primary = gyeok(p)
    groups = Counter()
    for k, v in sc.items():
        groups[GROUP[k]] += v
    cand = {k for k, v in sc.items() if v >= MEMBER_TH}
    for g, v in groups.items():
        if v >= GROUP_TH:  # S-3: 묶음 최상위 십성 1개. 그것이 주된 성향이면 S-4에서 빠져 추가 없음
            cand.add(min((k for k in sc if GROUP[k] == g), key=lambda k: (-sc[k], TEN_ORDER.index(k))))
    cand.discard(primary)
    secondary = sorted(cand, key=lambda k: (-sc[k], TEN_ORDER.index(k)))[:MAX_SECONDARY]
    return [primary] + secondary, sc


HINT_RULES = {  # H-1~4
    "정관": [("management_need", "가끔관리필요"), ("desired_style", "적당한 관리")],
    "정인": [("management_need", "가끔관리필요"), ("desired_style", "적당한 관리")],
    "식신": [("desired_style", "자유로운 분위기")],
    "상관": [("desired_style", "자유로운 분위기")],
    "편인": [("management_need", "자기주도형")],
    "비견": [("goals", "즐겁게 다니는 분위기")],
    "겁재": [("goals", "즐겁게 다니는 분위기")],
}


def select_hints(traits: list[str], sc: dict[str, float]) -> tuple[dict[str, str], bool]:  # H-5~6
    want: dict[str, dict[str, float]] = {}
    for k in traits:
        for field, value in HINT_RULES.get(k, []):
            want.setdefault(field, {})
            want[field][value] = max(want[field].get(value, 0.0), sc.get(k, 0.0))
    chosen, conflict = {}, False
    for field, values in want.items():
        ranked = sorted(values.items(), key=lambda x: -x[1])
        if len(ranked) > 1:
            conflict = True
            if ranked[0][1] - ranked[1][1] < TIE:
                continue
        chosen[field] = ranked[0]
    top = sorted(chosen.items(), key=lambda x: (-x[1][1], FIELD_ORDER.index(x[0])))[:MAX_HINTS]
    return {f: v for f, (v, _) in top}, conflict


def as_dict(r) -> dict:
    return {"year": r.year, "month": r.month, "day": r.day, "hour": r.hour}


def main(out_path: Path) -> None:
    rng = random.Random(20261220)
    result = {}
    for label, with_hour in (("with_hour", True), ("no_hour", False)):
        n = 0
        strong_groups, traits_n, hints_n, hint_rate, gk = Counter(), Counter(), Counter(), Counter(), Counter()
        member_none = conflicts = 0
        sweep_group = {th: Counter() for th in (0.25, 0.30, 0.35)}
        sweep_member = {th: Counter() for th in (0.15, 0.20, 0.25)}
        sweep_member_none = Counter()
        d = date(2006, 1, 1)
        while d <= date(2025, 12, 31):
            hour = rng.randrange(24) if with_hour else None
            minute = rng.randrange(60)
            r = calculate_pillars(BirthInput(d.year, d.month, d.day, hour=hour, minute=minute))
            d += timedelta(days=1)
            if not r.is_complete:  # 시각 모름 + 절기일(오전/오후 질문 대상)은 별도 처리(E-2)
                continue
            p = as_dict(r)
            traits, sc = select_traits(p)
            hints, conflict = select_hints(traits, sc)
            groups = Counter()
            for k, v in sc.items():
                groups[GROUP[k]] += v
            n += 1
            for th, c in sweep_group.items():
                c[sum(v >= th for v in groups.values())] += 1
            for th, c in sweep_member.items():
                over = [k for k, v in sc.items() if v >= th]
                c.update(over)
                sweep_member_none[th] += not over
            strong_groups[sum(v >= GROUP_TH for v in groups.values())] += 1
            member_none += not any(v >= MEMBER_TH for v in sc.values())
            traits_n[len(traits)] += 1
            hints_n[len(hints)] += 1
            conflicts += conflict
            gk[traits[0]] += 1
            for f, v in hints.items():
                hint_rate[f"{f}={v}"] += 1
        result[label] = {
            "n": n,
            "strong_group_count": {k: round(v / n, 3) for k, v in sorted(strong_groups.items())},
            "no_member_over_threshold": round(member_none / n, 3),
            "traits_per_child": {k: round(v / n, 3) for k, v in sorted(traits_n.items())},
            "hints_per_child": {k: round(v / n, 3) for k, v in sorted(hints_n.items())},
            "hint_conflict_rate": round(conflicts / n, 3),
            "hint_rate": {k: round(v / n, 3) for k, v in hint_rate.most_common()},
            "gyeok_rate": {k: round(v / n, 3) for k, v in gk.most_common()},
            "threshold_sweep": {
                "group": {str(th): {k: round(v / n, 3) for k, v in sorted(c.items())} for th, c in sweep_group.items()},
                "member": {str(th): {"none": round(sweep_member_none[th] / n, 3),
                                     "rate_min": round(min(c.values()) / n, 3),
                                     "rate_max": round(max(c.values()) / n, 3)} for th, c in sweep_member.items()},
            },
        }
    # 예시 계산(문서용): 가상 생년월일 2018-05-15 09:10, 서울
    ex = as_dict(calculate_pillars(BirthInput(2018, 5, 15, hour=9, minute=10)))
    traits, sc = select_traits(ex)
    hints, _ = select_hints(traits, sc)
    result["example"] = {"pillars": ex, "shares": {k: round(v, 3) for k, v in sorted(sc.items(), key=lambda x: -x[1])},
                         "gyeok": gyeok(ex), "traits": traits, "hints": hints}
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
