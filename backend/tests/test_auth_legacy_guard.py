"""레거시 SMS 가입·개발용 캡처 경로가 운영(DEBUG=false)에서 막혔는지 확인.

auth 라우터만 올린 작은 앱으로 검사한다. 공통 conftest와 함께 실행해도 된다.
실행: python -m pytest tests/test_auth_legacy_guard.py
"""
import os
import subprocess
import sys
from pathlib import Path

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


_OPENAPI_CHECK = '''
import json
from fastapi import FastAPI
from app.api.v1 import auth
application = FastAPI()
application.include_router(auth.router, prefix="/api/v1")
print(json.dumps(sorted(application.openapi()["paths"])))
'''


def test_legacy_paths_hidden_from_openapi_in_production():
    # include_in_schema는 import 시점의 DEBUG로 정해진다. 공통 conftest가 DEBUG=true로
    # 이미 import했을 수 있으므로 DEBUG=false인 새 프로세스에서 확인한다.
    env = {**os.environ, "DEBUG": "false"}
    proc = subprocess.run(
        [sys.executable, "-c", _OPENAPI_CHECK],
        cwd=Path(__file__).resolve().parents[1], env=env,
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    import json
    paths = json.loads(proc.stdout.strip().splitlines()[-1])
    for path, _ in BLOCKED:
        assert path not in paths
    assert "/api/v1/auth/kakao" in paths  # 실제 로그인 경로는 그대로 노출
