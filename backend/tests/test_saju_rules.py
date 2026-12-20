"""사주 규칙 엔진 테스트 (docs/SAJU_RULESET_v1.md 초안 기준)."""
import pytest
from pydantic import ValidationError

from app.schemas.academy import RecommendationRequest
from app.services.saju.manseryeok import BirthInput, Pillars, calculate_pillars
from app.services.saju.ruleset import analyze, find_banned_expressions, load_rule_set, ten_god, trait_view

RULES = load_rule_set()
TEN_GODS = RULES["ten_god_order"]


# ---------- 규칙 파일 무결성 ----------

def test_rule_file_integrity():
    assert all(sum(days for _, days in v) == 30 for v in RULES["hidden_stems"].values())  # HJ-1
    assert len(RULES["hidden_stems"]) == 12
    for k in TEN_GODS:
        assert k in RULES["groups"] and k in RULES["plain_names"] and k in RULES["traits"]
    for mapping in RULES["hints"].values():
        assert all(field in RULES["hint_field_order"] for field, _ in mapping["values"])


def test_trait_texts_have_no_banned_expressions():  # P-1~3
    for k, t in RULES["traits"].items():
        for text in (t["text"], t["method"], *t["fields"]):
            assert find_banned_expressions(text) == [], (k, text)


def test_banned_expression_check():
    assert find_banned_expressions("조금 산만한 편이에요") == ["산만"]
    assert find_banned_expressions("논리적 사고력이 좋은 편이에요") == []


def test_ten_god_table_spot_checks():  # TG-1
    assert ten_god("甲", "丙") == "식신" and ten_god("乙", "丙") == "상관"
    assert ten_god("丁", "戊") == "상관" and ten_god("丁", "甲") == "정인"
    assert ten_god("戊", "甲") == "편관" and ten_god("癸", "癸") == "비견"


# ---------- 문서 10장 예시 계산 ----------

EXAMPLE = Pillars(year="戊戌", month="丁巳", day="丁未", hour="甲辰")


def test_example_shares_and_gyeok():
    a = analyze(EXAMPLE)
    assert a.shares["상관"] == pytest.approx(0.3333, abs=1e-4)
    assert a.shares["비견"] == pytest.approx(0.175, abs=1e-4)
    assert a.gyeok == "상관"  # 월지 巳의 여기 戊가 연간에 투출(GK-1)
    assert a.five_elements == {"목": 1, "화": 3, "토": 4, "금": 0, "수": 0}  # FE-1


def test_example_traits_and_hints():
    a = analyze(EXAMPLE)
    assert [(t.ten_god, t.role) for t in a.traits] == [("상관", "primary"), ("비견", "secondary")]
    assert a.traits[0].rule_ids[:2] == ("GK-1", "S-1")
    assert a.traits[1].rule_ids[0] == "S-3"  # 비겁 묶음 0.308 ≥ 0.30
    assert [(h.field, h.value) for h in a.hints] == [
        ("desired_style", "자유로운 분위기"), ("goals", "즐겁게 다니는 분위기"),
    ]


def test_trait_view_uses_rule_texts():
    v = trait_view(analyze(EXAMPLE).traits[0])
    assert v["text"] == RULES["traits"]["상관"]["text"]
    assert v["evidence"] == "태어난 달의 중심 기운이 상관(내가 표현하는 기운)이에요."


# ---------- 예외 처리 ----------

def test_unknown_hour_excludes_hour_pillar():  # E-1
    a = analyze(Pillars(year="戊戌", month="丁巳", day="丁未", hour=None))
    assert sum(a.five_elements.values()) == 6
    assert all("E-1" in t.rule_ids for t in a.traits)


def test_undetermined_month_uses_common_traits_only():  # E-2
    p = calculate_pillars(BirthInput(2024, 2, 4))  # 입춘일, 시각 모름 → 연·월주 후보 2개
    assert not p.is_complete
    a = analyze(p)
    assert a.month_undetermined
    per_candidate = [
        {t.ten_god for t in analyze(Pillars(year=y, month=m, day=p.day, hour=None)).traits}
        for y, m in p.year_month_candidates
    ]
    assert {t.ten_god for t in a.traits} == set.intersection(*per_candidate)
    assert all("E-2" in t.rule_ids for t in a.traits)
    assert len(a.hints) <= RULES["thresholds"]["max_hints"]
    assert a.five_elements is not None  # 후보마다 다르면 일·시주만으로 셈
    assert len([t for t in a.traits if t.role == "secondary"]) <= RULES["thresholds"]["max_secondary"]


def test_traits_and_hints_are_bounded():
    for args in [(2014, 6, 30, 3), (2020, 11, 5, 7), (2009, 2, 20, 5), (2019, 8, 20, 15)]:
        a = analyze(calculate_pillars(BirthInput(*args[:3], hour=args[3])))
        assert 1 <= len(a.traits) <= 3 and a.traits[0].role == "primary"
        assert len(a.hints) <= 2
        assert len({h.field for h in a.hints}) == len(a.hints)


# ---------- 학원 추천 요청의 힌트 필드 ----------

def _rec(**kw):
    return RecommendationRequest(subjects=["수학"], child_id=1, **kw)


def test_recommendation_request_saju_hint_fields_optional_and_validated():
    assert _rec().saju_hint_fields == []
    assert _rec(saju_hint_fields=["goals", "desired_style", "goals"]).saju_hint_fields == ["desired_style", "goals"]
    with pytest.raises(ValidationError):
        _rec(saju_hint_fields=["homework_tolerance"])
