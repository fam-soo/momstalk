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


def test_banned_expression_review_additions():  # P-1~3·7, 검수 반영
    for text in ("느린 편", "문제를 푸는", "잘 할 것이다", "ADHD 의심", "adhd", "iq가 높", "남편운", "배우자 복",
                 "타고난 재능", "평생 간다", "흉운이", "서울대 합격"):
        assert find_banned_expressions(text), text
    for text in ("흉내 내기를 좋아하는 편", "살펴보며 익히는 편"):  # 흉·살 단독은 넣지 않음(오탐 방지)
        assert find_banned_expressions(text) == [], text


def test_review_wording_changes():
    assert "승부욕" not in RULES["traits"]["겁재"]["text"] and "도전 의식" in RULES["traits"]["겁재"]["text"]
    assert RULES["traits"]["편인"]["text"].endswith("스스로 깊이 파고드는 편")
    assert RULES["hint_display_text"]["management_need"]["가끔관리필요"].startswith("체계적인 확인")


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
    assert v["evidence"] == "태어난 달에서 두드러진 기운이 내가 표현하는 기운(상관)이에요."


def test_gyeok_ignores_residual_of_wang_branches():  # GK-1 검수 반영
    # 甲일간·子월: 연간 壬이 있어도 여기 壬은 투출 후보가 아님 → 본기 癸(정인격). 수정 전에는 편인격
    a = analyze(Pillars(year="壬辰", month="丙子", day="甲午", hour=None))
    assert a.gyeok == "정인" and a.traits[0].rule_ids[0] == "GK-2"
    # 子월이 아니면(丑월: 여기 癸 투출) 여기 투출을 그대로 인정
    b = analyze(Pillars(year="癸巳", month="丁丑", day="甲午", hour=None))
    assert b.gyeok == "정인" and b.traits[0].rule_ids[0] == "GK-1"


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
    return RecommendationRequest(subjects=["수학"], child_id=1, regions=["서울 강남구"], **kw)


def test_recommendation_request_saju_hint_fields_optional_and_validated():
    assert _rec().saju_hint_fields == []
    assert _rec(saju_hint_fields=["goals", "desired_style", "goals"]).saju_hint_fields == ["desired_style", "goals"]
    with pytest.raises(ValidationError):
        _rec(saju_hint_fields=["homework_tolerance"])


# ---------- 진로 참고(career) ----------

def test_career_blocks_complete_and_safe():
    rules = load_rule_set()
    by = rules["career"]["by_ten_god"]
    assert set(by) == set(rules["ten_god_order"])
    texts = [rules["career"]["notice"]]
    for k, c in by.items():
        assert 3 <= len(c["job_groups"]) <= 5 and c["subjects"]
        assert c["learning_style"]["type"] in rules["career"]["learning_style_types"]
        assert c["evidence_type_jobs"] == "전통 해석(명리 교재)" and c["evidence_type_other"] == "자체 설계"
        assert c["source_ref"] is None  # 근거 문헌이 확인되지 않은 항목에 출처를 지어 달지 않는다
        texts += c["job_groups"] + c["subjects"] + [c["learning_style"]["label"], c["learning_style"]["text"]]
    for t in texts:
        assert find_banned_expressions(t, rules) == [], t


def test_career_view_fields():
    from app.services.saju.ruleset import Trait, career_view
    v = career_view(Trait("정인", "primary", 0.4, ()), load_rule_set())
    assert v["job_groups"] and v["subjects"] and v["learning_style"]["type"] == "deep"
    assert "자체 설계" in v["evidence_type"]


def test_to_response_includes_career_from_saved_traits():
    from app.models.service_models import ChildSajuProfile
    from app.services.saju.profile_service import to_response
    p = ChildSajuProfile(
        child_id=1, year_pillar="丙午", month_pillar="辛卯", day_pillar="甲子", hour_pillar=None,
        five_elements={"목": 2, "화": 1, "토": 0, "금": 1, "수": 1},
        trait_candidates=[{"ten_god": "정인", "role": "primary", "share": 0.4, "rule_ids": []},
                          {"ten_god": "식신", "role": "secondary", "share": 0.3, "rule_ids": []}],
        survey_hints=[], engine_version="x", rule_set_version="v1-draft", detail_text=None,
    )
    r = to_response(p)
    assert [c.ten_god for c in r.career] == ["정인", "식신"]
    assert r.career[0].learning_style.type == "deep" and r.career_notice


def test_hint_display_text_in_response():
    from types import SimpleNamespace
    from app.services.saju.profile_service import to_response
    p = SimpleNamespace(child_id=1, year_pillar="戊戌", month_pillar="丁巳", day_pillar="丁未", hour_pillar=None,
                        year_month_candidates=None, five_elements=None, trait_candidates=[],
                        survey_hints=[{"field": "management_need", "value": "가끔관리필요"},
                                      {"field": "desired_style", "value": "적당한 관리"}],
                        detail_text=None, engine_version="e", rule_set_version="r")
    hints = to_response(p).survey_hints
    assert hints[0].display_text == "체계적인 확인이 있으면 편하게 느낄 수 있어요" and hints[0].value == "가끔관리필요"
    assert hints[1].display_text is None


def test_method_by_school_covers_all_traits_and_is_safe():
    by_school = RULES["method_by_school"]
    assert set(by_school) == set(RULES["traits"])
    for k, levels in by_school.items():
        assert set(levels) == {"preschool", "middle", "high"}, k
        for text in levels.values():
            assert text and find_banned_expressions(text) == [], (k, text)


def test_trait_view_uses_school_method_and_falls_back():
    from app.services.saju.ruleset import Trait
    t = Trait("편인", "primary", 0.4, ())
    assert trait_view(t, RULES, "middle")["method"] == RULES["method_by_school"]["편인"]["middle"]
    assert trait_view(t, RULES, "elementary")["method"] == RULES["traits"]["편인"]["method"]  # 초등은 기본 문구
    assert trait_view(t, RULES, None)["method"] == RULES["traits"]["편인"]["method"]
