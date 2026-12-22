"""학원 추천의 기질 라벨(두 겹 설계 0-0) 테스트.

실행: python -m pytest tests/test_academy_temperament.py --noconftest
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

from datetime import datetime  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.models.service_models import Base, ChildSajuProfile, User, UserChild  # noqa: E402
from app.services import academy_ai_service  # noqa: E402
from app.services.academy_service import _temperament_labels  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_as_json(type_, compiler, **kw):
    return "JSON"


@pytest_asyncio.fixture()
async def session():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool,
                                 connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(
            c, tables=[User.__table__, UserChild.__table__, ChildSajuProfile.__table__]))
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def _child_with_profile(s, consent_version: str | None) -> int:
    user = User(member_grade="member")
    s.add(user)
    await s.flush()
    child = UserChild(user_id=user.id, school_type="elementary", grade=2)
    s.add(child)
    await s.flush()
    if consent_version:
        now = datetime.utcnow()
        s.add(ChildSajuProfile(
            child_id=child.id, day_pillar="甲子",
            trait_candidates=[{"ten_god": "편인", "role": "primary", "share": 0.4, "rule_ids": []},
                              {"ten_god": "정인", "role": "secondary", "share": 0.3, "rule_ids": []}],
            survey_hints=[], engine_version="t", rule_set_version="t",
            consent_version=consent_version, consent_at=now, created_at=now, updated_at=now))
    await s.commit()
    return child.id


async def test_labels_only_for_v2_consent(session):
    v2 = await _child_with_profile(session, "saju-consent-v2-draft-guardian")
    v1 = await _child_with_profile(session, "saju-consent-v1-draft")
    none = await _child_with_profile(session, None)
    assert await _temperament_labels(session, v2) == ["깊이 파는 심화형"]  # 편인·정인 모두 심화형 → 중복 제거
    assert await _temperament_labels(session, v1) == []
    assert await _temperament_labels(session, none) == []


@pytest.mark.parametrize("text,use,ok", [
    ("A학원은 깊이 있는 수업이라 아이와 맞을 수 있어요.", True, True),
    ("사주로 보면 A학원이 좋아요.", True, False),
    ("A학원이 반드시 맞아요.", True, False),
    ("사주 단어가 있어도 기질 미사용이면 검사하지 않아요.", False, True),
    # 학원 이름·설문 옵션에 흔한 말은 막지 않는다(성향 노트 금지어와 다름)
    ("○○영재교육원은 의대 준비 문제풀이 수업이 있어요.", True, True),
    ("타고난 기질 덕분에 잘할 거예요.", True, False),
])
def test_safe_text(text, use, ok):
    assert academy_ai_service._is_safe_text(text, use) is ok


async def test_generated_text_with_banned_term_is_dropped(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "x")
    monkeypatch.setattr(academy_ai_service, "_call_gemini_sync", lambda prompt: "명리로 보면 A학원이 맞아요.")
    item = type("R", (), {"academy": type("A", (), {
        "name": "A", "region": "r", "subjects": [], "curriculum_focus": None, "class_style": None,
        "avg_class_capacity": None, "avg_tuition_10k_won": None, "shuttle_bus": None, "avg_rating": None,
        "user_review_count": 0, "has_seed": False})(), "match_score": 50})()
    assert await academy_ai_service.generate_comparison({"temperament": ["깊이 파는 심화형"]}, [item]) is None
    monkeypatch.setattr(academy_ai_service, "_call_gemini_sync", lambda prompt: "A학원은 깊이 있는 수업일 수 있어요.")
    assert await academy_ai_service.generate_comparison({"temperament": ["깊이 파는 심화형"]}, [item])
