"""회원 탈퇴 — 개인정보는 즉시 삭제하고, 작성한 글·댓글·후기는 '탈퇴한 사용자'로 남긴다(2026-12-20 결정).

즉시 삭제: 자녀 정보(사주 프로필은 FK CASCADE로 함께), 알림장 캡처(이미지 포함), 푸시 토큰,
          알림·알림 설정, DM 대화방·메시지, 차단 관계(양방향), 초대 링크·사용 기록, 후기 열람 기록,
          SMS 경로 인증 레코드.
익명 처리: users 행은 게시글·댓글·후기의 FK 때문에 남기되 식별 정보를 모두 비운다.
유지: 글·댓글·후기 본문, 좋아요·스크랩(익명화된 계정에 연결), 신고·경고 이력(운영 기록).
"""
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.service_models import (
    AcademyReview, AcademyReviewUnlock, AuthCapture, Block, Comment, Conversation, DirectMessage,
    InviteLink, InviteLinkUse, Notification, NotificationPreference, ParentVerification, Post,
    User, UserChild, UserFcmToken,
)

DELETED_NICKNAME = "탈퇴한 사용자"
WITHDRAWN_ANON_PREFIX = "deleted_"  # 탈퇴 계정 표시(별도 상태 컬럼이 없어 anon_id 접두어로 구분)


async def delete_account(db: AsyncSession, user: User) -> None:
    # 다른 세션에서 읽은 객체여도 이 세션에서 변경이 저장되도록 다시 읽는다
    user = await db.get(User, user.id)
    uid = user.id
    old_anon_id = user.anon_id

    # FK(users.active_child_id → user_children) 먼저 끊는다
    user.active_child_id = None
    await db.flush()

    # 다른 사람 알림함에 남은 탈퇴자 흔적(DM 본문·닉네임, 비익명 댓글 닉네임)부터 지운다
    await _delete_others_notifications(db, uid)

    conversation_ids = select(Conversation.id).where(or_(Conversation.user_a_id == uid, Conversation.user_b_id == uid))
    await db.execute(delete(DirectMessage).where(DirectMessage.conversation_id.in_(conversation_ids)))
    await db.execute(delete(Conversation).where(or_(Conversation.user_a_id == uid, Conversation.user_b_id == uid)))
    await db.execute(delete(Block).where(or_(Block.user_id == uid, Block.blocked_user_id == uid)))

    issued_links = select(InviteLink.id).where(InviteLink.issuer_id == uid)
    await db.execute(delete(InviteLinkUse).where(or_(InviteLinkUse.user_id == uid, InviteLinkUse.invite_link_id.in_(issued_links))))
    await db.execute(update(InviteLink).where(InviteLink.used_by == uid).values(used_by=None))
    await db.execute(delete(InviteLink).where(InviteLink.issuer_id == uid))

    for model in (AcademyReviewUnlock, AuthCapture, Notification, NotificationPreference, UserFcmToken, UserChild):
        await db.execute(delete(model).where(model.user_id == uid))
    if old_anon_id:
        await db.execute(delete(ParentVerification).where(ParentVerification.anon_id == old_anon_id))

    # 남는 글의 표시 이름·자녀 배지 제거. 익명 글은 원래 표시 이름이 없으므로 그대로 둔다
    # (익명 글에 '탈퇴한 사용자'가 보이면 작성자의 탈퇴 사실이 드러난다)
    await db.execute(update(Post).where(Post.author_id == uid).values(child_ids=None))
    for model in (Post, Comment, AcademyReview):
        await db.execute(
            update(model).where(model.author_id == uid, model.is_anonymous.isnot(True))
            .values(nickname_snapshot=DELETED_NICKNAME)
        )

    # users 행 식별 정보 제거
    user.anon_id = f"{WITHDRAWN_ANON_PREFIX}{uid}"
    user.nickname = DELETED_NICKNAME
    user.kakao_id = None
    user.certified_nickname = None
    user.school_short_name = None
    user.region = None
    user.school_code = None
    user.school_name = None
    user.grade = None
    user.class_num = None
    user.school_type = None
    user.fcm_token = None
    user.admin_username = None
    user.admin_password_hash = None
    user.last_login_at = None
    user.is_banned = True  # 탈퇴 계정의 토큰 재사용 방지(get_current_user에서 403)
    await db.commit()


def is_withdrawn(user: User) -> bool:
    return bool(user.anon_id and user.anon_id.startswith(WITHDRAWN_ANON_PREFIX))


async def _delete_others_notifications(db: AsyncSession, uid: int) -> None:
    """DM 알림(제목에 탈퇴자 닉네임, 본문에 메시지)과 탈퇴자 비익명 댓글 알림(본문에 닉네임)을 지운다.

    data는 JSON이라 DB 종류마다 필터 문법이 달라, 후보를 좁혀 읽은 뒤 Python에서 고른다.
    """
    convs = (await db.execute(
        select(Conversation.id, Conversation.user_a_id, Conversation.user_b_id)
        .where(or_(Conversation.user_a_id == uid, Conversation.user_b_id == uid))
    )).all()
    conv_ids = {str(c.id) for c in convs}
    partners = {c.user_b_id if c.user_a_id == uid else c.user_a_id for c in convs}

    comment_rows = (await db.execute(
        select(Comment.id, Comment.post_id).where(Comment.author_id == uid, Comment.is_anonymous.isnot(True))
    )).all()
    comment_ids = {str(c.id) for c in comment_rows}
    post_authors = set((await db.execute(
        select(Post.author_id).where(Post.id.in_({c.post_id for c in comment_rows}))
    )).scalars().all()) if comment_rows else set()

    targets: list[int] = []
    for kind, owners, key, wanted in (("dm", partners, "conversation_id", conv_ids),
                                      ("comment", post_authors, "comment_id", comment_ids)):
        if not owners or not wanted:
            continue
        rows = (await db.execute(
            select(Notification.id, Notification.data)
            .where(Notification.type == kind, Notification.user_id.in_(owners))
        )).all()
        targets += [r.id for r in rows if str((r.data or {}).get(key)) in wanted]
    if targets:
        await db.execute(delete(Notification).where(Notification.id.in_(targets)))
