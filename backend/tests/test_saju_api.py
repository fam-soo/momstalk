"""사주 성향 노트 API 테스트.

공통 conftest는 현재 코드에 없는 get_auth_db를 import해 로드되지 않으므로(기존 문제),
여기서는 사주 라우터만 올린 작은 앱과 SQLite 메모리 DB로 독립 실행한다.
실행: python -m pytest tests/test_saju_api.py --noconftest
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.v1 import saju as saju_api  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import get_service_db  # noqa: E402
from app.models.service_models import Base, ChildSajuProfile, User, UserChild  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_as_json(type_, compiler, **kw):  # 테스트용 SQLite에서 JSONB 대신 JSON
    return "JSON"


BASE = "/api/v1/saju/children/{}/profile"
SOLAR_WITH_TIME = {"year": 2018, "month": 5, "day": 15, "hour": 9, "minute": 10,
                   "agree_collection": True, "is_legal_guardian": True}


@pytest_asyncio.fixture()
async def env(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool,
                                 connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(
            c, tables=[User.__table__, UserChild.__table__, ChildSajuProfile.__table__]))
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        owner, other = User(member_grade="member"), User(member_grade="member")
        s.add_all([owner, other])
        await s.flush()
        child = UserChild(user_id=owner.id, school_type="elementary", grade=2)
        other_child = UserChild(user_id=other.id, school_type="elementary", grade=3)
        s.add_all([child, other_child])
        await s.commit()

    app = FastAPI()
    app.include_router(saju_api.router, prefix="/api/v1")
    app.add_exception_handler(RequestValidationError, saju_api.saju_validation_exception_handler)  # main.py와 동일

    async def _db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_service_db] = _db
    app.dependency_overrides[get_current_user] = lambda: owner
    monkeypatch.setattr(settings, "SAJU_ENABLED", True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield SimpleNamespace(client=client, child_id=child.id, other_child_id=other_child.id, Session=Session)
    await engine.dispose()


async def test_disabled_flag_hides_all_endpoints(env, monkeypatch):
    monkeypatch.setattr(settings, "SAJU_ENABLED", False)
    resp = await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert resp.status_code == 404
    assert (await env.client.get(BASE.format(env.child_id))).status_code == 404


async def test_create_then_read_profile(env):
    resp = await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["needs_time_period"] is False
    profile = body["profile"]
    assert profile["pillars"] == {"year": "戊戌", "month": "丁巳", "day": "丁未", "hour": "甲辰"}
    assert [t["ten_god"] for t in profile["traits"]] == ["상관", "비견"]
    assert profile["survey_hints"] == [
        {"field": "desired_style", "value": "자유로운 분위기"},
        {"field": "goals", "value": "즐겁게 다니는 분위기"},
    ]
    assert profile["has_detail"] is False and profile["disclaimer"]
    read = await env.client.get(BASE.format(env.child_id))
    assert read.status_code == 200 and read.json() == profile


async def test_raw_birth_data_is_not_stored(env):
    await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, "province": "부산"})
    async with env.Session() as s:
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
    stored = " ".join(str(getattr(row, c.name)) for c in ChildSajuProfile.__table__.columns)
    for raw in ("2018", "05-15", "09:10", "부산"):
        assert raw not in stored
    assert row.consent_version and row.consent_at is not None


async def test_jie_day_without_time_asks_period_and_does_not_save(env):
    payload = {"year": 2024, "month": 2, "day": 4, "agree_collection": True, "is_legal_guardian": True}
    first = await env.client.post(BASE.format(env.child_id), json=payload)
    assert first.status_code == 200 and first.json() == {"needs_time_period": True, "profile": None}
    assert (await env.client.get(BASE.format(env.child_id))).status_code == 404

    second = await env.client.post(BASE.format(env.child_id), json={**payload, "time_period": "pm"})
    profile = second.json()["profile"]
    assert profile["month_undetermined"] is True
    assert profile["pillars"]["year"] is None and len(profile["year_month_candidates"]) == 2

    am = await env.client.post(BASE.format(env.child_id), json={**payload, "time_period": "am"})
    assert am.json()["profile"]["pillars"]["month"] == "乙丑"


async def test_other_users_child_is_404(env):
    resp = await env.client.post(BASE.format(env.other_child_id), json=SOLAR_WITH_TIME)
    assert resp.status_code == 404
    assert (await env.client.delete(BASE.format(env.other_child_id))).status_code == 404


async def test_consent_is_required(env):
    resp = await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, "is_legal_guardian": False})
    assert resp.status_code == 422


@pytest.mark.parametrize("override", [
    {"year": 2023, "month": 2, "day": 29},  # 없는 날짜
    {"year": 2099, "month": 1, "day": 1},   # 미래 날짜
    {"province": "평양"},
])
async def test_invalid_birth_input_is_422_without_echo(env, override):
    resp = await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, **override})
    assert resp.status_code == 422
    for raw in ("2023", "2099", "평양"):
        assert raw not in resp.json()["detail"]


@pytest.mark.parametrize("override", [
    {"month": 13},
    {"year": 10 ** 30},  # 과대 정수: 500이 아니라 422
    {"time_period": "noon"},
    {"agree_collection": False},
])
async def test_validation_errors_do_not_echo_input(env, override):
    resp = await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, **override})
    assert resp.status_code == 422
    assert '"input"' not in resp.text and '"ctx"' not in resp.text
    assert all(set(e) == {"loc", "msg", "type"} for e in resp.json()["detail"])


def test_routes_hidden_from_openapi_when_disabled():
    assert settings.SAJU_ENABLED is False  # import 시점 기본값
    app = FastAPI()
    app.include_router(saju_api.router, prefix="/api/v1")
    assert not any(path.startswith("/api/v1/saju") for path in app.openapi()["paths"])


async def test_recreate_replaces_and_delete_removes(env):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, "hour": 15})
    async with env.Session() as s:
        rows = (await s.execute(select(ChildSajuProfile))).scalars().all()
    assert len(rows) == 1 and rows[0].hour_pillar.endswith("未")  # 서울 보정 14:38 → 未시
    assert (await env.client.delete(BASE.format(env.child_id))).status_code == 204
    assert (await env.client.get(BASE.format(env.child_id))).status_code == 404
