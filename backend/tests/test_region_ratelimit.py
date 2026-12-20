"""학원 추천 지역 필수 · 로그인 사용자 기준 rate limit 키 · Redis 장애 경고 제한 테스트."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from starlette.requests import Request  # noqa: E402

from app.core import rate_limit  # noqa: E402
from app.core.security import create_access_token, create_refresh_token  # noqa: E402
from app.schemas.academy import RecommendationRequest  # noqa: E402


def _req(headers: dict | None = None, ip: str = "9.9.9.9") -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": (ip, 1234), "method": "GET", "path": "/"})


# ── 지역 필수 ──
def test_region_required():
    for kw in ({}, {"regions": []}, {"regions": ["  ", ""]}, {"region": "  "}):
        with pytest.raises(ValidationError) as e:
            RecommendationRequest(subjects=["수학"], child_id=1, **kw)
        assert "지역을 1개 이상 선택해 주세요." in str(e.value)


def test_region_ok_with_regions_or_legacy_region():
    a = RecommendationRequest(subjects=["수학"], child_id=1, regions=[" 서울 강남구 ", " "])
    assert a.regions == ["서울 강남구"]
    b = RecommendationRequest(subjects=["수학"], child_id=1, region="서울 강남구")
    assert b.region == "서울 강남구" and b.regions == []


# ── rate limit 키 ──
def test_key_uses_user_id_for_valid_access_token():
    tok = create_access_token("42")
    r = _req({"Authorization": f"Bearer {tok}", "X-Forwarded-For": "1.2.3.4"})
    assert rate_limit.rate_key(r) == "u:42"


def test_key_ignores_forged_expired_refresh_and_missing_token():
    assert rate_limit.rate_key(_req({"Authorization": "Bearer forged.token.x", "X-Forwarded-For": "1.2.3.4"})) == "1.2.3.4"
    assert rate_limit.rate_key(_req({"Authorization": f"Bearer {create_refresh_token('42')}"})) == "9.9.9.9"
    assert rate_limit.rate_key(_req()) == "9.9.9.9"
    assert rate_limit.rate_key(_req({"Authorization": "Basic abc"})) == "9.9.9.9"


def test_key_not_changed_by_xff_for_logged_in_user():
    tok = create_access_token("7")
    keys = {rate_limit.rate_key(_req({"Authorization": f"Bearer {tok}", "X-Forwarded-For": ip})) for ip in ("1.1.1.1", "2.2.2.2")}
    assert keys == {"u:7"}


# ── Redis 장애 경고: 60초에 1회 ──
async def test_redis_failure_fail_open_and_warn_throttled(monkeypatch, caplog):
    monkeypatch.setattr(rate_limit, "_redis", None)
    monkeypatch.setattr(rate_limit, "_last_redis_warn", 0.0)
    import redis.asyncio as aioredis

    def _boom(*a, **k):
        raise ConnectionError("down")
    monkeypatch.setattr(aioredis, "from_url", _boom)
    with caplog.at_level("WARNING", logger="app.rate_limit"):
        for _ in range(5):
            await rate_limit._check("k", 1, 60)  # 예외 없이 통과(fail-open)
    msgs = [r for r in caplog.records if "Redis 사용 불가" in r.getMessage()]
    assert len(msgs) == 1
