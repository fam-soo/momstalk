"""
pytest 공통 픽스처.

실행 전 환경변수 설정:
  단일 DB 구조(app.db.get_db 하나)라 테스트도 SQLite 파일 DB 하나만 쓴다.
  외부 DB·Redis 없이 실행 가능(Redis 미연결 시 rate limit은 통과 처리).

  pip install aiosqlite pytest-asyncio httpx
"""
import os
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.ext.compiler import compiles


# 모델이 PostgreSQL 전용 JSONB를 쓰므로 SQLite 테스트 DB에서는 JSON으로 만든다
@compiles(JSONB, "sqlite")
def _jsonb_as_json_on_sqlite(type_, compiler, **kw):
    return "JSON"

# 테스트 전용 SQLite 인메모리 DB 사용
TEST_DB_URL = "sqlite+aiosqlite:///./test.db"

os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only"
os.environ["ANON_HASH_SECRET"] = "test-anon-hash-secret"
os.environ["DEBUG"] = "true"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"

from app.main import app
from app.db import get_db
from app.models.service_models import Base


_engine = create_async_engine(TEST_DB_URL, echo=False)
_Session = async_sessionmaker(_engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_db():
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture()
async def client():
    """앱 의존성을 테스트 DB로 오버라이드한 AsyncClient."""
    async def _override_db():
        async with _Session() as session:
            yield session

    # get_service_db는 get_db의 별칭(같은 함수 객체)이라 한 번만 오버라이드하면 된다
    app.dependency_overrides[get_db] = _override_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest_asyncio.fixture()
async def lurker_token(client: AsyncClient) -> str:
    """개발 전용 lurker 로그인 토큰 (member_grade=lurker)."""
    resp = await client.post("/api/v1/auth/dev/lurker-login")
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest_asyncio.fixture()
async def member_token(client: AsyncClient) -> str:
    """개발 전용 정회원 토큰 (dev/login → dev/approve-me)."""
    resp = await client.post("/api/v1/auth/dev/login", json={
        "phone_number": "01011112222",
        "region": "서울",
        "school_code": "B100000393",
        "school_name": "테스트초등학교",
        "grade": 2,
        "school_type": "elementary",
    })
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]

    # lurker → member 승급
    await client.post(
        "/api/v1/auth/dev/approve-me",
        headers={"Authorization": f"Bearer {token}"},
    )
    return token
