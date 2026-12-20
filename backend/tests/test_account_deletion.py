"""회원 탈퇴: 개인정보 즉시 삭제, 글·댓글·후기는 '탈퇴한 사용자'로 유지.

공통 conftest는 현재 코드에 없는 get_auth_db를 import해 로드되지 않으므로(기존 문제)
auth 라우터만 올린 작은 앱과 SQLite 메모리 DB로 독립 실행한다.
실행: python -m pytest tests/test_account_deletion.py --noconftest
"""
import os
from datetime import datetime

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ANON_HASH_SECRET", "test-anon-hash-secret")

import pytest_asyncio  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.v1 import auth  # noqa: E402
from app.db import get_db  # noqa: E402
from app.models import service_models as m  # noqa: E402


@compiles(JSONB, "sqlite")
def _jsonb_as_json(type_, compiler, **kw):
    return "JSON"


@pytest_asyncio.fixture()
async def env():
    # 기본은 SQLite 메모리 DB. TEST_PG_URL(postgresql+asyncpg://...)을 주면 외래키를 강제하는 PostgreSQL로 검증
    pg_url = os.environ.get("TEST_PG_URL")
    if pg_url:
        engine = create_async_engine(pg_url)
    else:
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        if pg_url:  # users ↔ user_children 순환 FK라 drop_all 대신 스키마째 초기화
            await conn.exec_driver_sql("DROP SCHEMA public CASCADE")
            await conn.exec_driver_sql("CREATE SCHEMA public")
        await conn.run_sync(m.Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        me = m.User(anon_id="anon-me", nickname="지혜로운학부모1", kakao_id="123456", certified_nickname="행복초_지혜맘1",
                    school_short_name="행복초", region="양천구", member_grade="member", fcm_token="tok-legacy")
        other = m.User(anon_id="anon-other", nickname="다른학부모", kakao_id="999", member_grade="member")
        s.add_all([me, other])
        await s.flush()
        child = m.UserChild(user_id=me.id, school_name="행복초등학교", grade=3, class_num=2, school_type="elementary")
        s.add(child)
        await s.flush()
        me.active_child_id = child.id
        post = m.Post(author_id=me.id, board_type="free", title="제목", content="본문", nickname_snapshot="지혜로운학부모1",
                      child_ids=[child.id], is_anonymous=False)
        s.add(post)
        await s.flush()
        others_post = m.Post(author_id=other.id, board_type="free", title="남의 글", content="본문", nickname_snapshot="다른학부모")
        s.add(others_post)
        await s.flush()
        academy = m.Academy(name="테스트학원")
        s.add(academy)
        await s.flush()
        conv = m.Conversation(user_a_id=me.id, user_b_id=other.id)
        s.add(conv)
        await s.flush()
        link = m.InviteLink(issuer_id=me.id, token="tok-invite", school_code="X", school_name="행복초등학교",
                            school_type="elementary", expires_at=datetime(2099, 1, 1))
        s.add(link)
        await s.flush()
        my_comment = m.Comment(post_id=others_post.id, author_id=me.id, content="댓글", nickname_snapshot="지혜로운학부모1",
                               is_anonymous=False)
        anon_post = m.Post(author_id=me.id, board_type="free", title="익명 글", content="본문", is_anonymous=True)
        s.add_all([my_comment, anon_post])
        await s.flush()
        ids_extra = {"anon_post": anon_post.id}
        s.add_all([
            # 다른 사람 알림함의 탈퇴자 흔적(지워져야 함)과 무관한 알림(남아야 함)
            m.Notification(user_id=other.id, type="dm", title="지혜로운학부모1님의 메시지", body="안녕",
                           data={"type": "dm", "conversation_id": str(conv.id)}),
            m.Notification(user_id=other.id, type="comment", title="새 댓글이 달렸어요", body="지혜로운학부모1: 댓글",
                           data={"type": "comment", "post_id": str(others_post.id), "comment_id": str(my_comment.id)}),
            m.Notification(user_id=other.id, type="comment", title="새 댓글이 달렸어요", body="누군가: 다른 댓글",
                           data={"type": "comment", "post_id": str(others_post.id), "comment_id": "99999"}),
            m.AcademyReview(academy_id=academy.id, author_id=me.id, review_text="좋아요", rating=5, nickname_snapshot="지혜로운학부모1", is_anonymous=False),
            m.AcademyReviewUnlock(user_id=me.id, academy_id=academy.id),
            m.AuthCapture(user_id=me.id, image_data=b"\x89PNG", status="pending"),
            m.UserFcmToken(user_id=me.id, token="fcm-1"),
            m.Notification(user_id=me.id, type="comment", title="알림", body="내용"),
            m.NotificationPreference(user_id=me.id),
            m.DirectMessage(conversation_id=conv.id, sender_id=other.id, content="안녕하세요"),
            m.Block(user_id=other.id, blocked_user_id=me.id),
            m.InviteLinkUse(invite_link_id=link.id, user_id=other.id),
            m.Like(user_id=me.id, target_type="post", target_id=others_post.id),
            m.ParentVerification(anon_id="anon-me", school_code="X", school_name="X", grade=3, class_num=2, school_type="elementary"),
        ])
        await s.commit()
        ids = {"me": me.id, "other": other.id, "post": post.id, **ids_extra}

    app = FastAPI()
    app.include_router(auth.router, prefix="/api/v1")

    async def _db():
        async with Session() as session:
            yield session

    async def _me():
        async with Session() as session:
            return await session.get(m.User, ids["me"])

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _me
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, Session, ids
    await engine.dispose()


async def _count(session, model, *where) -> int:
    return (await session.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def test_personal_data_deleted_and_content_anonymized(env):
    client, Session, ids = env
    resp = await client.delete("/api/v1/auth/me")
    assert resp.status_code == 204, resp.text

    async with Session() as s:
        uid = ids["me"]
        for model in (m.UserChild, m.AuthCapture, m.UserFcmToken, m.Notification, m.NotificationPreference, m.AcademyReviewUnlock):
            assert await _count(s, model, model.user_id == uid) == 0, model.__tablename__
        assert await _count(s, m.Conversation) == 0 and await _count(s, m.DirectMessage) == 0
        assert await _count(s, m.Block) == 0
        assert await _count(s, m.InviteLink) == 0 and await _count(s, m.InviteLinkUse) == 0
        assert await _count(s, m.ParentVerification) == 0

        user = await s.get(m.User, uid)
        assert user.anon_id == f"deleted_{uid}" and user.nickname == "탈퇴한 사용자"
        for col in ("kakao_id", "certified_nickname", "school_short_name", "region", "fcm_token", "active_child_id"):
            assert getattr(user, col) is None, col
        assert user.is_banned

        post = await s.get(m.Post, ids["post"])
        assert post.content == "본문" and post.nickname_snapshot == "탈퇴한 사용자" and post.child_ids is None
        comment = (await s.execute(select(m.Comment).where(m.Comment.author_id == uid))).scalar_one()
        assert comment.content == "댓글" and comment.nickname_snapshot == "탈퇴한 사용자"
        review = (await s.execute(select(m.AcademyReview).where(m.AcademyReview.author_id == uid))).scalar_one()
        assert review.review_text == "좋아요" and review.nickname_snapshot == "탈퇴한 사용자"
        assert await _count(s, m.Like, m.Like.user_id == uid) == 1  # 좋아요는 익명 계정에 연결된 채 유지


async def test_other_users_data_untouched(env):
    client, Session, ids = env
    await client.delete("/api/v1/auth/me")
    async with Session() as s:
        other = await s.get(m.User, ids["other"])
        assert other.kakao_id == "999" and other.nickname == "다른학부모" and not other.is_banned
        assert await _count(s, m.Post, m.Post.author_id == ids["other"]) == 1


async def test_traces_in_others_notifications_removed(env):
    client, Session, ids = env
    await client.delete("/api/v1/auth/me")
    async with Session() as s:
        left = (await s.execute(select(m.Notification).where(m.Notification.user_id == ids["other"]))).scalars().all()
    assert [n.body for n in left] == ["누군가: 다른 댓글"]  # DM·탈퇴자 댓글 알림만 지워짐


async def test_anonymous_post_keeps_no_display_name(env):
    client, Session, ids = env
    await client.delete("/api/v1/auth/me")
    async with Session() as s:
        anon = await s.get(m.Post, ids["anon_post"])
    assert anon.nickname_snapshot is None  # '탈퇴한 사용자'가 보이면 익명 작성자의 탈퇴가 드러남


async def test_admin_cannot_delete_self(env):
    client, Session, ids = env
    async with Session() as s:
        me = await s.get(m.User, ids["me"])
        me.is_admin = True
        await s.commit()
    resp = await client.delete("/api/v1/auth/me")
    assert resp.status_code == 403
    async with Session() as s:
        assert (await s.get(m.User, ids["me"])).kakao_id == "123456"
