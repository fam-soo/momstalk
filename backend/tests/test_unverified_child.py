"""미인증 자녀(사주 탭 전용) 테스트 — 등록·검증·한도·active 전환 거부·승격·진급 제외.

conftest가 로드되지 않는 기존 문제 때문에 test_saju_api.py와 같은 SQLite 독립 앱 방식을 쓴다.
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

from datetime import date, datetime  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest_asyncio  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.v1 import auth as auth_api  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import get_db  # noqa: E402
from app.models.service_models import Base, ChildSajuProfile, User, UserChild  # noqa: E402
from app.services import capture_service, grade_promotion_service  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_as_json(type_, compiler, **kw):
    return "JSON"


URL = "/api/v1/auth/me/children/unverified"


@pytest_asyncio.fixture()
async def env(monkeypatch):
    monkeypatch.setattr(settings, "SAJU_ENABLED", True)  # 미인증 자녀 등록은 사주 공개 시에만
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool,
                                 connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(
            c, tables=[User.__table__, UserChild.__table__, ChildSajuProfile.__table__]))
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        u = User(member_grade="lurker")  # lurker도 등록 가능해야 한다
        s.add(u)
        await s.commit()
        uid = u.id

    app = FastAPI()
    app.include_router(auth_api.router, prefix="/api/v1")

    async def _db():
        async with Session() as session:
            yield session

    async def _user(db=None):
        async with Session() as session:
            return (await session.execute(select(User).where(User.id == uid))).scalar_one()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield SimpleNamespace(client=client, Session=Session, uid=uid)
    await engine.dispose()


async def _user_row(env, s):
    return (await s.execute(select(User).where(User.id == env.uid))).scalar_one()


async def test_register_unverified_child_keeps_active_child(env):
    resp = await env.client.post(URL, json={"nickname": "콩이", "school_type": "elementary", "grade": 3, "region": "서울"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["is_verified"] is False and body["grade"] == 3 and body["school_code"] is None
    async with env.Session() as s:
        assert (await _user_row(env, s)).active_child_id is None


async def test_preschool_without_grade_ok_and_validation_rules(env):
    ok = await env.client.post(URL, json={"nickname": "콩이", "school_type": "preschool"})
    assert ok.status_code == 201 and ok.json()["grade"] is None
    bad = [
        {"school_type": "preschool", "grade": 1},
        {"school_type": "elementary"},
        {"school_type": "elementary", "grade": 7},
        {"school_type": "middle", "grade": 4},
        {"school_type": "high", "grade": 0},
        {"school_type": "college", "grade": 1},
        {"school_type": "elementary", "grade": 1, "region": "x" * 21},
    ]
    for payload in bad:
        assert (await env.client.post(URL, json=payload)).status_code == 422, payload


async def test_max_five_children_total(env):
    async with env.Session() as s:
        s.add_all([UserChild(user_id=env.uid, school_type="elementary", grade=1) for _ in range(4)])
        await s.commit()
    assert (await env.client.post(URL, json={"nickname": "콩이", "school_type": "middle", "grade": 1})).status_code == 201
    assert (await env.client.post(URL, json={"nickname": "콩이", "school_type": "middle", "grade": 1})).status_code == 400


async def test_set_active_child_rejects_unverified(env):
    child_id = (await env.client.post(URL, json={"nickname": "콩이", "school_type": "high", "grade": 1})).json()["id"]
    resp = await env.client.post(f"/api/v1/auth/me/active-child/{child_id}")
    assert resp.status_code == 400
    async with env.Session() as s:
        assert (await _user_row(env, s)).active_child_id is None


async def test_patch_unverified_child_school_is_rejected(env):
    child_id = (await env.client.post(URL, json={"nickname": "콩이", "school_type": "elementary", "grade": 1})).json()["id"]
    resp = await env.client.patch(f"/api/v1/auth/me/children/{child_id}", json={
        "school_code": "X1", "school_name": "가짜초", "grade": 1, "school_type": "elementary"})
    assert resp.status_code == 400


async def test_capture_upsert_promotes_unverified_and_keeps_saju_note(env):
    async with env.Session() as s:
        s.add(UserChild(user_id=env.uid, school_type="elementary", grade=5, is_verified=False))  # 오래된 것
        s.add(UserChild(user_id=env.uid, school_type="elementary", grade=2, is_verified=False))
        s.add(UserChild(user_id=env.uid, school_type="middle", grade=1, is_verified=False))
        await s.flush()
        rows = (await s.execute(select(UserChild).order_by(UserChild.id))).scalars().all()
        grade2 = rows[1]
        s.add(ChildSajuProfile(child_id=grade2.id, day_pillar="丁未", trait_candidates=[], survey_hints=[],
                               engine_version="t", rule_set_version="t", consent_version="t",
                               consent_at=datetime.utcnow()))
        await s.commit()
        grade2_id = grade2.id

    async with env.Session() as s:
        user = await _user_row(env, s)
        child = await capture_service._upsert_child(user, "S100", "테스트초", 2, 3, "elementary", "서울", s)
        await s.commit()
        assert child.id == grade2_id  # 학년 일치 우선
        assert child.is_verified is True and child.school_code == "S100" and child.class_num == 3
        assert user.active_child_id == grade2_id

    async with env.Session() as s:
        rows = (await s.execute(select(UserChild).order_by(UserChild.id))).scalars().all()
        assert len(rows) == 3  # 새 행이 생기지 않음
        assert [r.is_verified for r in rows] == [False, True, False]
        note = (await s.execute(select(ChildSajuProfile))).scalar_one()
        assert note.child_id == grade2_id and note.day_pillar == "丁未"


async def test_promotes_only_exact_type_and_grade_match(env):
    """형제 오인 방지: 학교급·학년이 정확히 맞지 않으면 승격하지 않고 새 자녀를 만든다."""
    async with env.Session() as s:
        s.add_all([UserChild(user_id=env.uid, school_type="elementary", grade=2, is_verified=False),
                   UserChild(user_id=env.uid, school_type="elementary", grade=5, is_verified=False)])
        await s.commit()
    async with env.Session() as s:
        user = await _user_row(env, s)
        fifth = await capture_service._upsert_child(user, "S1", "가초", 5, None, "elementary", None, s)
        third = await capture_service._upsert_child(user, "S2", "나초", 3, None, "elementary", None, s)  # 맞는 학년 없음
        await s.commit()
        rows = (await s.execute(select(UserChild).order_by(UserChild.id))).scalars().all()
        assert fifth.id == rows[1].id and rows[1].is_verified
        assert not rows[0].is_verified and rows[0].grade == 2  # 첫째(초2)는 그대로
        assert third.id not in (rows[0].id, rows[1].id) and third.is_verified is True


async def test_grade_promotion_skips_unverified(env, monkeypatch):
    class FakeDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 3, 2)

    monkeypatch.setattr(grade_promotion_service, "date", FakeDate)
    async with env.Session() as s:
        s.add_all([UserChild(user_id=env.uid, school_code="A", school_type="elementary", grade=2),
                   UserChild(user_id=env.uid, school_type="elementary", grade=2, is_verified=False)])
        await s.commit()
    async with env.Session() as s:
        user = await _user_row(env, s)
        await grade_promotion_service.maybe_promote_grade(user, s)
        rows = (await s.execute(select(UserChild).order_by(UserChild.id))).scalars().all()
        assert [r.grade for r in rows] == [3, 2]


async def test_nickname_rules_and_optional_school(env):
    ok = await env.client.post(URL, json={"nickname": "  콩이  "})
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["nickname"] == "콩이" and body["school_type"] is None and body["grade"] is None
    for payload in [{}, {"nickname": ""}, {"nickname": "   "}, {"nickname": "가" * 11},
                    {"nickname": "a", "grade": 2}]:
        assert (await env.client.post(URL, json=payload)).status_code == 422, payload


async def test_untyped_unverified_child_is_never_auto_promoted(env):
    async with env.Session() as s:
        s.add(UserChild(user_id=env.uid, nickname="a", is_verified=False))
        await s.commit()
    async with env.Session() as s:
        user = await _user_row(env, s)
        c = await capture_service._upsert_child(user, "E1", "나초", 1, None, "elementary", None, s)
        await s.commit()
        rows = (await s.execute(select(UserChild).order_by(UserChild.id))).scalars().all()
        assert len(rows) == 2 and c.id == rows[1].id and rows[0].is_verified is False


async def test_unverified_endpoint_hidden_when_saju_disabled(env, monkeypatch):
    monkeypatch.setattr(settings, "SAJU_ENABLED", False)
    monkeypatch.setattr(settings, "SAJU_BETA_USER_IDS", "")
    resp = await env.client.post("/api/v1/auth/me/children/unverified", json={"nickname": "콩이"})
    assert resp.status_code == 404
