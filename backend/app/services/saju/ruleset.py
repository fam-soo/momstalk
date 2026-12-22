"""사주 규칙 엔진 — 네 기둥에서 성향·설문 힌트를 정한다.

규칙 값은 `rules/rule_set_v1.json`에 있고, 근거 문서는 docs/SAJU_RULESET_v1.md(명리 검수 전 초안)다.
검수 결과는 JSON만 고치면 되도록 계산 로직과 값을 분리했다. 규칙 ID(TG·SC·GK·S·H·E)는 문서와 같다.

AI는 여기서 계산하지 않는다. 이 모듈의 결과(성향·규칙 ID)만 문장 생성에 넘긴다.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.services.saju.manseryeok import STEMS, Pillars

__all__ = [
    "DEFAULT_RULE_SET", "Analysis", "Hint", "Trait",
    "analyze", "find_banned_expressions", "load_rule_set", "ten_god", "trait_view",
]

DEFAULT_RULE_SET = "rule_set_v1.json"
_RULE_DIR = Path(__file__).parent / "rules"
ELEMENTS = "목화토금수"  # 천간 인덱스 // 2 순서
_TEN_GODS = {
    (0, True): "비견", (0, False): "겁재", (1, True): "식신", (1, False): "상관",
    (2, True): "편재", (2, False): "정재", (3, True): "편관", (3, False): "정관",
    (4, True): "편인", (4, False): "정인",
}


@lru_cache(maxsize=4)
def load_rule_set(name: str = DEFAULT_RULE_SET) -> dict:
    return json.loads((_RULE_DIR / name).read_text(encoding="utf-8"))


def ten_god(day_stem: str, other: str) -> str:
    """TG-1: 생극(오행 차이)과 음양 일치 여부로 십성을 정한다."""
    d, o = STEMS.index(day_stem), STEMS.index(other)
    return _TEN_GODS[((o // 2 - d // 2) % 5, d % 2 == o % 2)]


@dataclass(frozen=True)
class Trait:
    ten_god: str
    role: Literal["primary", "secondary"]
    share: float
    rule_ids: tuple[str, ...]


@dataclass(frozen=True)
class Hint:
    field: str
    value: str
    source: str  # 근거 십성
    rule_id: str


@dataclass(frozen=True)
class Analysis:
    rule_set_version: str
    five_elements: dict[str, int] | None  # 월주 미확정으로 후보마다 다르면 확정된 일·시주만으로 센 값
    shares: dict[str, float]  # 십성 점유율(월주 미확정이면 후보 중 작은 값)
    gyeok: str | None
    traits: tuple[Trait, ...]
    hints: tuple[Hint, ...]
    month_undetermined: bool


def analyze(pillars: Pillars, rules: dict | None = None) -> Analysis:
    rules = rules or load_rule_set()
    extra = ("E-1",) if pillars.hour is None else ()
    if pillars.is_complete:
        chart = _chart(pillars.year, pillars.month, pillars)
        shares = _shares(chart, rules)
        gyeok, gk_rule = _gyeok(chart, rules)
        traits = _select_traits(shares, gyeok, gk_rule, rules, extra)
        return Analysis(
            rule_set_version=rules["version"],
            five_elements=_five_elements(chart, rules),
            shares=_rounded(shares),
            gyeok=gyeok,
            traits=traits,
            hints=_select_hints(traits, shares, rules),
            month_undetermined=False,
        )
    return _analyze_undetermined(pillars, rules, extra + ("E-2",))


def trait_view(trait: Trait, rules: dict | None = None, school_type: str | None = None) -> dict:
    """화면에 보여줄 성향 문구(T 규칙)와 근거 문구. school_type이 있으면 학교급별 학습 방식 문구를 쓴다."""
    rules = rules or load_rule_set()
    t = rules["traits"][trait.ten_god]
    method = rules.get("method_by_school", {}).get(trait.ten_god, {}).get(school_type or "") or t["method"]
    plain = rules["plain_names"][trait.ten_god]
    template = rules["evidence_templates"][trait.role]
    return {
        "ten_god": trait.ten_god,
        "plain_name": plain,
        "role": trait.role,
        "text": t["text"],
        "method": method,
        "fields": list(t["fields"]),
        "evidence": template.format(ten_god=trait.ten_god, plain=plain),
        "rule_ids": list(trait.rule_ids),
    }


def career_view(trait: Trait, rules: dict | None = None) -> dict:
    """진로 참고(직업군·과목·학습 방식). 직업은 전통 해석, 과목·학습 방식은 자체 설계(근거 없음)."""
    rules = rules or load_rule_set()
    c = rules["career"]["by_ten_god"][trait.ten_god]
    ls = c["learning_style"]
    return {
        "ten_god": trait.ten_god,
        "plain_name": rules["plain_names"][trait.ten_god],
        "role": trait.role,
        "job_groups": list(c["job_groups"]),
        "subjects": list(c["subjects"]),
        "learning_style": {"type": ls["type"], "label": ls["label"], "text": ls["text"]},
        "evidence_type": f"직업군: {c['evidence_type_jobs']} · 과목·학습 방식: {c['evidence_type_other']}",
        "source_ref": c["source_ref"],
    }


def find_banned_expressions(text: str, rules: dict | None = None) -> list[str]:
    """P-1~3 금지 표현이 들어 있는지 찾는다. AI 문장은 비어 있는 목록일 때만 보여준다."""
    rules = rules or load_rule_set()
    lowered = text.lower()  # IQ·ADHD 같은 영문은 대소문자 무시
    return [w for w in rules["banned_expressions"] if w.lower() in lowered]


# ---------- 내부 계산 ----------

def _chart(year: str, month: str, p: Pillars) -> dict[str, str | None]:
    return {"year": year, "month": month, "day": p.day, "hour": p.hour}


def _shares(chart: dict, rules: dict) -> dict[str, float]:
    """SC-1~3: 위치 가중치(월지 2배)와 지장간 일수 비율로 십성 점유율을 낸다."""
    day_stem = chart["day"][0]
    score: Counter[str] = Counter()
    for pos, weight in rules["weights"]["stem"].items():
        if chart.get(pos):
            score[ten_god(day_stem, chart[pos][0])] += weight
    for pos, weight in rules["weights"]["branch"].items():
        if chart.get(pos):
            for stem, days in rules["hidden_stems"][chart[pos][1]]:
                score[ten_god(day_stem, stem)] += weight * days / 30
    total = sum(score.values())
    return {k: v / total for k, v in score.items()}


def _gyeok(chart: dict, rules: dict) -> tuple[str, str]:
    """GK-1~2: 월지 지장간 중 천간(연·월·시간)에 드러난 것(본기>중기>여기), 없으면 월지 본기.

    왕지(子·卯·酉)의 여기는 투출 후보에서 뺀다(검수 GK-1, 소수 견해 배제). 점수(SC)에는 그대로 쓴다.
    """
    day_stem = chart["day"][0]
    shown = {chart[pos][0] for pos in ("year", "month", "hour") if chart.get(pos)}
    branch = chart["month"][1]
    hidden = rules["hidden_stems"][branch]
    candidates = hidden[1:] if branch in rules.get("gyeok_exclude_residual", ()) else hidden
    for stem, _ in reversed(candidates):
        if stem in shown:
            return ten_god(day_stem, stem), "GK-1"
    return ten_god(day_stem, hidden[-1][0]), "GK-2"


def _order_key(rules: dict):
    order = rules["ten_god_order"]
    return lambda item: (-item[1], order.index(item[0]))  # S-5: 점유율 같으면 십성표 순서


def _select_traits(shares: dict[str, float], gyeok: str, gk_rule: str, rules: dict,
                   extra: tuple[str, ...]) -> tuple[Trait, ...]:
    th = rules["thresholds"]
    groups: Counter[str] = Counter()
    for k, v in shares.items():
        groups[rules["groups"][k]] += v
    sources: dict[str, str] = {k: "S-2" for k, v in shares.items() if v >= th["member"]}
    for group, v in groups.items():
        if v >= th["group"]:  # S-3: 묶음 최상위 십성 1개, 주된 성향이면 S-4에서 빠짐
            members = [(k, shares[k]) for k in shares if rules["groups"][k] == group]
            top = sorted(members, key=_order_key(rules))[0][0]
            sources.setdefault(top, "S-3")
    sources.pop(gyeok, None)
    ranked = sorted(((k, shares[k]) for k in sources), key=_order_key(rules))[: th["max_secondary"]]
    primary = Trait(gyeok, "primary", round(shares.get(gyeok, 0.0), 4), (gk_rule, "S-1", f"T-{gyeok}") + extra)
    secondary = [Trait(k, "secondary", round(s, 4), (sources[k], "S-4", f"T-{k}") + extra) for k, s in ranked]
    return (primary, *secondary)


def _select_hints(traits: tuple[Trait, ...], shares: dict[str, float], rules: dict) -> tuple[Hint, ...]:
    """H-1~7: 같은 칸 충돌은 점유율(근거 성향 중 최댓값)로, 차이 0.05 미만이면 힌트 없음. 최대 2개."""
    th = rules["thresholds"]
    want: dict[str, dict[str, tuple[float, str, str]]] = {}
    for t in traits:
        mapping = rules["hints"].get(t.ten_god)
        if not mapping:
            continue
        share = shares.get(t.ten_god, t.share)
        for field, value in mapping["values"]:
            best = want.setdefault(field, {}).get(value)
            if best is None or share > best[0]:
                want[field][value] = (share, t.ten_god, mapping["rule"])
    chosen: list[tuple[str, str, float, str, str]] = []
    for field, values in want.items():
        ranked = sorted(values.items(), key=lambda x: -x[1][0])
        if len(ranked) > 1 and ranked[0][1][0] - ranked[1][1][0] < th["hint_tie"]:
            continue
        value, (share, source, rule) = ranked[0]
        chosen.append((field, value, share, source, rule))
    order = rules["hint_field_order"]
    chosen.sort(key=lambda c: (-c[2], order.index(c[0])))  # H-7
    return tuple(Hint(f, v, src, rule) for f, v, _, src, rule in chosen[: th["max_hints"]])


def _five_elements(chart: dict, rules: dict) -> dict[str, int]:
    """FE-1: 천간 + 지지 본기 오행 개수(화면 표시용)."""
    counts = {e: 0 for e in ELEMENTS}
    for pos in ("year", "month", "day", "hour"):
        pillar = chart.get(pos)
        if not pillar:
            continue
        counts[ELEMENTS[STEMS.index(pillar[0]) // 2]] += 1
        main_stem = rules["hidden_stems"][pillar[1]][-1][0]
        counts[ELEMENTS[STEMS.index(main_stem) // 2]] += 1
    return counts


def _rounded(shares: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 4) for k, v in shares.items()}


def _analyze_undetermined(p: Pillars, rules: dict, extra: tuple[str, ...]) -> Analysis:
    """E-2: (연주, 월주) 후보마다 끝까지 계산하고 최종 성향의 교집합만 쓴다. 점유율은 후보 중 작은 값."""
    results = []
    for year, month in p.year_month_candidates:
        chart = _chart(year, month, p)
        shares = _shares(chart, rules)
        gyeok, gk_rule = _gyeok(chart, rules)
        results.append((chart, shares, gyeok, _select_traits(shares, gyeok, gk_rule, rules, extra)))
    names = [{t.ten_god for t in r[3]} for r in results]
    common = set.intersection(*names)
    all_keys = set().union(*(r[1].keys() for r in results))
    min_shares = {k: min(r[1].get(k, 0.0) for r in results) for k in all_keys}
    gyeoks = {r[2] for r in results}
    primary = next(iter(gyeoks)) if len(gyeoks) == 1 and next(iter(gyeoks)) in common else None
    traits: list[Trait] = []
    if primary:
        traits.append(Trait(primary, "primary", round(min_shares.get(primary, 0.0), 4), ("S-1", f"T-{primary}") + extra))
    rest = sorted(((k, min_shares.get(k, 0.0)) for k in common if k != primary), key=_order_key(rules))
    rest = rest[: rules["thresholds"]["max_secondary"]]
    traits += [Trait(k, "secondary", round(s, 4), ("S-4", f"T-{k}") + extra) for k, s in rest]
    traits_t = tuple(traits)
    elements = [_five_elements(r[0], rules) for r in results]
    if not all(e == elements[0] for e in elements):
        # 후보마다 다르면 확정된 일·시주만으로 센다(연·월주 제외)
        elements[0] = _five_elements({"year": None, "month": None, "day": p.day, "hour": p.hour}, rules)
    return Analysis(
        rule_set_version=rules["version"],
        five_elements=elements[0],
        shares=_rounded(min_shares),
        gyeok=primary,
        traits=traits_t,
        hints=_select_hints(traits_t, min_shares, rules),
        month_undetermined=True,
    )
