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
from app.models.service_models import AcademyReview, Base, ChildSajuProfile, SajuFeedback, User, UserChild  # noqa: E402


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
            c, tables=[User.__table__, UserChild.__table__, ChildSajuProfile.__table__, AcademyReview.__table__,
                     SajuFeedback.__table__]))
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
        yield SimpleNamespace(client=client, child_id=child.id, other_child_id=other_child.id, Session=Session,
                              owner_id=owner.id)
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
        {"field": "desired_style", "value": "자유로운 분위기", "display_text": None},
        {"field": "goals", "value": "즐겁게 다니는 분위기", "display_text": None},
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


async def test_beta_user_sees_endpoints_when_flag_off(env, monkeypatch):
    from app.core.security import create_access_token, create_refresh_token
    monkeypatch.setattr(settings, "SAJU_ENABLED", False)
    async with env.Session() as s:
        owner_id = (await s.execute(select(UserChild.user_id).where(UserChild.id == env.child_id))).scalar_one()
    monkeypatch.setattr(settings, "SAJU_BETA_USER_IDS", f"999, {owner_id}")
    url = BASE.format(env.child_id)
    auth = {"Authorization": f"Bearer {create_access_token(str(owner_id))}"}
    assert (await env.client.post(url, json=SOLAR_WITH_TIME, headers=auth)).status_code == 200
    # 토큰 없음·리프레시 토큰·베타 아닌 계정·위조 토큰은 404(401 아님)
    assert (await env.client.get(url)).status_code == 404
    assert (await env.client.get(url, headers={"Authorization": f"Bearer {create_refresh_token(str(owner_id))}"})).status_code == 404
    assert (await env.client.get(url, headers={"Authorization": f"Bearer {create_access_token('999999')}"})).status_code == 404
    assert (await env.client.get(url, headers={"Authorization": "Bearer not-a-token"})).status_code == 404


def test_saju_enabled_for(monkeypatch):
    from app.services.saju.access import saju_enabled_for
    monkeypatch.setattr(settings, "SAJU_ENABLED", False)
    monkeypatch.setattr(settings, "SAJU_BETA_USER_IDS", " 3,x,,7 ")
    assert [saju_enabled_for(i) for i in (None, 3, 5, 7)] == [False, True, False, True]
    monkeypatch.setattr(settings, "SAJU_ENABLED", True)
    assert saju_enabled_for(None) is True


async def test_child_aged_14_or_more_needs_subject_consent(env):
    # 이전 앱처럼 법정대리인 확인만 보내면 거절하고 저장하지 않는다
    resp = await env.client.post(BASE.format(env.child_id), json={**SOLAR_WITH_TIME, "year": 2010})
    assert resp.status_code == 422 and "본인" in resp.json()["detail"]
    assert "2010" not in resp.text
    async with env.Session() as s:
        assert (await s.execute(select(ChildSajuProfile))).first() is None

    ok = await env.client.post(BASE.format(env.child_id), json={
        "year": 2010, "month": 5, "day": 15, "hour": 9, "agree_collection": True,
        "consent_basis": "subject", "consent_confirmed": True})
    assert ok.status_code == 200 and ok.json()["profile"] is not None
    async with env.Session() as s:
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
    assert row.consent_version.endswith("-subject")


async def test_child_under_14_needs_guardian_consent(env):
    body = {k: v for k, v in SOLAR_WITH_TIME.items() if k != "is_legal_guardian"}
    resp = await env.client.post(BASE.format(env.child_id), json={**body, "consent_basis": "subject", "consent_confirmed": True})
    assert resp.status_code == 422 and "법정대리인" in resp.json()["detail"]

    ok = await env.client.post(BASE.format(env.child_id), json={**body, "consent_basis": "guardian", "consent_confirmed": True})
    assert ok.status_code == 200
    async with env.Session() as s:
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
    assert row.consent_version.endswith("-guardian")


async def test_legacy_guardian_flag_still_works_and_confirmation_is_required(env):
    legacy = await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert legacy.status_code == 200
    body = {k: v for k, v in SOLAR_WITH_TIME.items() if k != "is_legal_guardian"}
    for extra in ({}, {"consent_basis": "guardian"}, {"consent_basis": "guardian", "consent_confirmed": False}):
        assert (await env.client.post(BASE.format(env.child_id), json={**body, **extra})).status_code == 422


def test_age_limit_boundary():
    from datetime import date
    from app.schemas.saju import SajuProfileCreate
    from app.services.saju.profile_service import is_under_age_limit
    base = {"agree_collection": True, "is_legal_guardian": True}
    today = date(2026, 12, 21)
    assert is_under_age_limit(SajuProfileCreate(year=2012, month=12, day=22, **base), today) is True   # 내일 14세
    assert is_under_age_limit(SajuProfileCreate(year=2012, month=12, day=21, **base), today) is False  # 오늘 14세
    # 음력은 양력으로 바꿔 판단: 음력 2012-11-10 = 양력 2012-12-22
    assert is_under_age_limit(SajuProfileCreate(year=2012, month=11, day=10, is_lunar=True, **base), today) is True


async def test_malformed_json_is_404_when_hidden(env, monkeypatch):
    monkeypatch.setattr(settings, "SAJU_ENABLED", False)
    resp = await env.client.post(BASE.format(env.child_id), content=b"{bad",
                                 headers={"Content-Type": "application/json"})
    assert resp.status_code == 404


def test_beta_ids_ignore_non_ascii_digits(monkeypatch):
    monkeypatch.setattr(settings, "SAJU_BETA_USER_IDS", "²,١,5")
    assert settings.saju_beta_user_ids == frozenset({5})


def test_age_limit_feb_29_birthday():
    from datetime import date
    from app.schemas.saju import SajuProfileCreate
    from app.services.saju.profile_service import is_under_age_limit
    req = SajuProfileCreate(year=2012, month=2, day=29, agree_collection=True, is_legal_guardian=True)
    assert is_under_age_limit(req, date(2026, 2, 28)) is True   # 평년에는 3월 1일에 만 14세
    assert is_under_age_limit(req, date(2026, 3, 1)) is False


# ---------- AI 해설(해금 + 국외 이전 동의) ----------

DETAIL = "/api/v1/saju/children/{}/note/detail"
SAFE_TEXT = "관심 있는 분야를 스스로 깊이 파고드는 편일 수 있어요. 개념을 충분히 이해할 시간을 주면 편하게 배울 수 있어요."


async def _add_review(env, text="가" * 50, **kw):
    async with env.Session() as s:
        s.add(AcademyReview(academy_id=1, author_id=env.owner_id, review_text=text, rating=4, **kw))
        await s.commit()


@pytest.fixture()
def gemini(monkeypatch):
    from app.services.saju import detail_service
    calls: list[str] = []
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "x")

    def fake(prompt: str) -> str:
        calls.append(prompt)
        return SAFE_TEXT
    monkeypatch.setattr(detail_service, "_call_gemini_sync", fake)
    return SimpleNamespace(calls=calls, set=lambda f: monkeypatch.setattr(detail_service, "_call_gemini_sync", f))


async def test_detail_needs_review_and_consent(env, gemini):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert (await env.client.get(BASE.format(env.child_id))).json()["can_unlock_detail"] is False
    assert (await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})).status_code == 403

    await _add_review(env, text="짧은 후기")          # 50자 미만
    await _add_review(env, is_hidden=True)            # 숨김
    await _add_review(env, is_seed=True)              # 시드
    assert (await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})).status_code == 403

    await _add_review(env)
    assert (await env.client.get(BASE.format(env.child_id))).json()["can_unlock_detail"] is True
    assert (await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": False})).status_code == 422

    resp = await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    body = resp.json()
    assert resp.status_code == 200 and body["detail_text"] == SAFE_TEXT and body["has_detail"] is True
    assert body["can_unlock_detail"] is False
    async with env.Session() as s:
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
    assert row.detail_consent_version and row.detail_consent_at is not None

    # 다시 불러도 새로 만들지 않는다
    again = await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    assert again.json()["detail_text"] == SAFE_TEXT and len(gemini.calls) == 1


async def test_detail_prompt_has_no_birth_data_or_pillars(env, gemini):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await _add_review(env)
    await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    prompt = gemini.calls[0]
    async with env.Session() as s:
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
    for leaked in ("2018", "05-15", row.day_pillar, *(t["ten_god"] for t in row.trait_candidates)):
        assert leaked not in prompt.split("[아이 기질 정보]")[1]
    assert "초등학생" in prompt


async def test_detail_banned_text_is_not_saved_and_unlock_kept(env, gemini):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await _add_review(env)
    gemini.set(lambda p: "사주로 보면 반드시 성공해요.")
    resp = await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    assert resp.status_code == 503 and "사주로" not in resp.text
    after = (await env.client.get(BASE.format(env.child_id))).json()
    assert after["detail_text"] is None and after["can_unlock_detail"] is True
    async with env.Session() as s:
        assert (await s.execute(select(ChildSajuProfile))).scalar_one().detail_consent_at is None


async def test_detail_other_users_child_is_404(env, gemini):
    resp = await env.client.post(DETAIL.format(env.other_child_id), json={"agree_overseas_transfer": True})
    assert resp.status_code == 404


async def test_detail_unlock_not_reset_by_recreating_note(env, gemini):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await _add_review(env, text="가" * 49 + "\n\n\n")   # 줄바꿈을 빼면 49자 → 인정 안 됨
    assert (await env.client.get(BASE.format(env.child_id))).json()["can_unlock_detail"] is False
    await _add_review(env, text="  " + "가" * 50 + "  ")
    assert (await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})).status_code == 200

    # 노트를 지우고 다시 만들어도 후기 1건으로는 다시 열 수 없다
    await env.client.delete(BASE.format(env.child_id))
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert (await env.client.get(BASE.format(env.child_id))).json()["can_unlock_detail"] is False
    assert (await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})).status_code == 403
    assert len(gemini.calls) == 1


async def test_detail_stale_reservation_can_be_retaken_without_new_unlock(env, gemini):
    from datetime import datetime, timedelta
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await _add_review(env)
    async with env.Session() as s:  # 서버가 생성 중 죽어 예약만 남은 상황
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
        row.detail_consent_version, row.detail_consent_at = "v", datetime.utcnow() - timedelta(minutes=5)
        user = await s.get(User, env.owner_id)
        user.saju_detail_unlocks = 1
        await s.commit()
    assert (await env.client.get(BASE.format(env.child_id))).json()["can_unlock_detail"] is True
    resp = await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    assert resp.status_code == 200 and resp.json()["detail_text"] == SAFE_TEXT
    async with env.Session() as s:
        assert (await s.get(User, env.owner_id)).saju_detail_unlocks == 1  # 다시 올리지 않음


async def test_detail_in_progress_reservation_is_409(env, gemini):
    from datetime import datetime
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    await _add_review(env)
    async with env.Session() as s:  # 다른 요청이 방금 예약함
        row = (await s.execute(select(ChildSajuProfile))).scalar_one()
        row.detail_consent_version, row.detail_consent_at = "v", datetime.utcnow()
        await s.commit()
    resp = await env.client.post(DETAIL.format(env.child_id), json={"agree_overseas_transfer": True})
    assert resp.status_code == 409 and gemini.calls == []



# ---------- 피드백 ----------

FEEDBACK = "/api/v1/saju/children/{}/feedback"


async def test_feedback_saves_only_version_and_trait_keys(env):
    assert (await env.client.post(FEEDBACK.format(env.child_id), json={"rating": "helpful"})).status_code == 404  # 노트 없음
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    resp = await env.client.post(FEEDBACK.format(env.child_id),
                                 json={"rating": "uncomfortable", "reasons": ["expression", "expression", "not_fit"]})
    assert resp.status_code == 204
    helpful = await env.client.post(FEEDBACK.format(env.child_id), json={"rating": "helpful", "reasons": ["not_fit"]})
    assert helpful.status_code == 204
    async with env.Session() as s:
        rows = (await s.execute(select(SajuFeedback).order_by(SajuFeedback.id))).scalars().all()
        profile = (await s.execute(select(ChildSajuProfile))).scalar_one()
    assert rows[0].reasons == ["expression", "not_fit"] and rows[0].target == "note"
    assert rows[1].reasons is None  # 도움됐어요는 사유를 버린다
    assert rows[0].trait_keys == [t["ten_god"] for t in profile.trait_candidates]
    assert not hasattr(rows[0], "child_id") and not hasattr(rows[0], "user_id")  # 계정·자녀와 연결하지 않음


async def test_feedback_rejects_unknown_values_and_other_child(env):
    await env.client.post(BASE.format(env.child_id), json=SOLAR_WITH_TIME)
    assert (await env.client.post(FEEDBACK.format(env.child_id), json={"rating": "great"})).status_code == 422
    assert (await env.client.post(FEEDBACK.format(env.child_id),
                                  json={"rating": "uncomfortable", "reasons": ["free text"]})).status_code == 422
    assert (await env.client.post(FEEDBACK.format(env.child_id),
                                  json={"rating": "helpful", "target": "detail"})).status_code == 422  # 해설 없음
    assert (await env.client.post(FEEDBACK.format(env.other_child_id), json={"rating": "helpful"})).status_code == 404
