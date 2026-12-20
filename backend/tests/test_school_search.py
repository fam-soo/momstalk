"""학교 검색 API — DB에 없는 '동' 검색어의 NEIS 폴백 테스트(NEIS 호출은 monkeypatch)."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.v1 import schools as schools_api  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import get_db  # noqa: E402
from app.models.service_models import Base  # noqa: E402
from app.services import neis_service  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_as_json(type_, compiler, **kw):
    return "JSON"


@pytest_asyncio.fixture()
async def client(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:", poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async def _db():
        async with Session() as s:
            yield s

    async def _no_limit(request):
        return None

    monkeypatch.setattr(schools_api.RateLimit, "school_search", staticmethod(_no_limit))
    app = FastAPI()
    app.include_router(schools_api.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as ac:
        yield ac
    await engine.dispose()


class _Resp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def _patch_neis(monkeypatch, data=None, exc=None):
    class _Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            if exc:
                raise exc
            return _Resp(data)

    monkeypatch.setattr(neis_service.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(settings, "NEIS_API_KEY", "real-key")


def _neis(rows):
    return {"schoolInfo": [{"head": []}, {"row": rows}]}


async def test_dong_query_uses_neis_rows(client, monkeypatch):
    _patch_neis(monkeypatch, _neis([
        {"SD_SCHUL_CODE": "A1", "SCHUL_NM": "역삼초등학교", "SCHUL_KND_SC_NM": "초등학교",
         "ORG_RDNMA": "서울특별시 강남구 역삼동 1"},
        {"SD_SCHUL_CODE": "A2", "SCHUL_NM": "타지역초", "SCHUL_KND_SC_NM": "초등학교",
         "ORG_RDNMA": "서울특별시 서초구 서초동 1"},
    ]))
    r = await client.get("/api/v1/schools/search", params={"q": "역삼동"})
    assert r.status_code == 200, r.text
    assert [s["school_code"] for s in r.json()] == ["A1"]


async def test_dong_query_null_fields_no_500(client, monkeypatch):
    # NEIS가 필드를 null로 주는 행이 있어도 500이 나면 안 된다
    _patch_neis(monkeypatch, _neis([
        {"SD_SCHUL_CODE": None, "SCHUL_NM": None, "SCHUL_KND_SC_NM": "초등학교",
         "ORG_RDNMA": "서울특별시 강남구 역삼동 1"},
        {"SD_SCHUL_CODE": "A1", "SCHUL_NM": "역삼초", "SCHUL_KND_SC_NM": "초등학교",
         "ORG_RDNMA": None},
    ]))
    r = await client.get("/api/v1/schools/search", params={"q": "역삼동"})
    assert r.status_code == 200, r.text


async def test_dong_query_neis_failure_returns_empty(client, monkeypatch):
    _patch_neis(monkeypatch, exc=RuntimeError("boom"))
    r = await client.get("/api/v1/schools/search", params={"q": "역삼동"})
    assert r.status_code == 200
    assert r.json() == []


async def test_invalid_school_type_no_500(client, monkeypatch):
    monkeypatch.setattr(settings, "NEIS_API_KEY", "")
    r = await client.get("/api/v1/schools/search", params={"q": "역삼동", "school_type": "foo"})
    assert r.status_code == 200, r.text


async def test_no_key_dong_query_dummy(client, monkeypatch):
    monkeypatch.setattr(settings, "NEIS_API_KEY", "")
    r = await client.get("/api/v1/schools/search", params={"q": "역삼동"})
    assert r.status_code == 200, r.text
