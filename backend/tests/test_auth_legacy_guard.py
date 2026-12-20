"""레거시 SMS 가입·개발용 캡처 경로가 운영(DEBUG=false)에서 막혔는지 확인.

공통 conftest는 현재 코드에 없는 get_auth_db를 import해 로드되지 않으므로(기존 문제)
auth 라우터만 올린 작은 앱으로 독립 실행한다.
실행: python -m pytest tests/test_auth_legacy_guard.py --noconftest
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.v1 import auth  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import get_db  # noqa: E402

BLOCKED = [
    ("/api/v1/auth/sms/send", {"phone_number": "01000000000"}),
    ("/api/v1/auth/sms/verify", {"phone_number": "01000000000", "code": "000000"}),
    ("/api/v1/auth/parent/verify", {"sms_token": "x", "school_code": "X", "school_name": "X", "grade": 1}),
    ("/api/v1/auth/capture/submit", {"school_code": "X", "school_name": "X", "grade": 1}),
]


def _db_must_not_be_used():
    raise AssertionError("운영 모드에서 막힌 경로가 DB에 접근함")
    yield  # pragma: no cover


def _user_must_not_be_resolved():
    raise AssertionError("운영 모드에서 막힌 경로가 인증 단계까지 진행함")


@pytest.fixture()
def app(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    application = FastAPI()
    application.include_router(auth.router, prefix="/api/v1")
    application.dependency_overrides[get_db] = _db_must_not_be_used
    application.dependency_overrides[get_current_user] = _user_must_not_be_resolved
    return application


@pytest.mark.parametrize("path, body", BLOCKED)
async def test_legacy_paths_return_404_in_production(app, path, body):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(path, json=body)
    assert resp.status_code == 404


def test_legacy_paths_hidden_from_openapi_in_production():
    # include_in_schema는 import 시점의 DEBUG(테스트 환경 기본 False)로 정해진다
    assert settings.DEBUG is False
    application = FastAPI()
    application.include_router(auth.router, prefix="/api/v1")
    paths = application.openapi()["paths"]
    for path, _ in BLOCKED:
        assert path not in paths
    assert "/api/v1/auth/kakao" in paths  # 실제 로그인 경로는 그대로 노출
