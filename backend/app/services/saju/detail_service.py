"""기질 노트 AI 해설(설계: docs/SAJU_DESIGN_v0.2.md 3-2·4-2·6·8장).

- 해금: 숨김 아님·시드 아님·본문 50자 이상인 내 학원 후기 수가 해금에 쓴 횟수(users.saju_detail_unlocks)보다
  많으면 1명 더 열 수 있다. 후기와 명식을 직접 연결하지 않는다(후기 ID를 저장하지 않고 개수만 센다).
  횟수는 노트 행 밖에 두므로 노트를 지우거나 다시 만들어도 줄지 않는다.
- 생성 전 '예약': 조건부 UPDATE로 노트(동의 시각)와 해금 횟수를 먼저 잡고 커밋한 뒤 Gemini를 부른다.
  동시 요청·연타로 해금이 중복되거나 같은 자녀에 두 번 과금되지 않게 하고, 대기 중 DB 트랜잭션을 붙잡지 않는다.
  실패하면 예약을 되돌린다(해금 기회 유지). 서버가 중간에 죽어 남은 예약은 STALE_RESERVATION 뒤에 다시 잡을 수 있다.
- Gemini에는 기질 문장·추천 학습 방법·학습 방식 이름·학교급만 보낸다. 생년월일·명식·십성 이름·별칭·학교명은 보내지 않는다.
- 생성문은 금지 표현(P-1~3)과 명리 용어 검사를 통과해야 저장한다.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.service_models import AcademyReview, ChildSajuProfile, User, UserChild
from app.services.saju.ruleset import Trait, career_view, find_banned_expressions, load_rule_set, trait_view

logger = logging.getLogger(__name__)

DETAIL_CONSENT_VERSION = "saju-detail-consent-v1-draft"  # docs/SAJU_CONSENT_DRAFT.md 2장 'AI 해설' 별도 동의
MIN_REVIEW_LENGTH = 50
GEMINI_TIMEOUT_SEC = 10  # 설계 6장
# 타임아웃이 나도 스레드 안의 호출은 끝까지 갈 수 있어, 그보다 넉넉히 지난 예약만 다시 잡는다
STALE_RESERVATION = timedelta(minutes=2)
# 바깥 겹에 보이는 문장이라 명리 용어를 버린다. '기운'은 일상어("기운이 나요")와 겹쳐 검사에서는 빼고 프롬프트로만 막는다
_OUTER_LAYER_TERMS = ("사주", "명리", "오행", "십성", "팔자", "명식", "운세")
_SCHOOL_LABELS = {"preschool": "미취학", "elementary": "초등학생", "middle": "중학생", "high": "고등학생"}

_PROMPT_HEAD = (
    "당신은 학부모 커뮤니티 맘스토크의 '우리 아이 기질' 해설 작성자입니다. "
    "아래 [아이 기질 정보]만 근거로, 보호자가 아이를 이해하고 학습 방식을 고르는 데 참고할 해설을 쓰세요.\n"
    "- 강점과 선호 중심으로 쓰고, 결함·낙인 표현은 쓰지 마세요.\n"
    "- 모든 문장은 '~일 수 있어요', '~하는 편일 수 있어요'처럼 가능성으로만 쓰고 단정하지 마세요.\n"
    "- 지능·성적 예측, 합격·진학 결과, 건강, 연애, 외모, 성별 고정관념은 다루지 마세요.\n"
    "- 진로·진학을 결정하라고 권하지 말고, 아이와 대화하며 정하도록 안내하세요.\n"
    "- '사주', '명리', '오행', '십성', '기운', '팔자' 같은 용어는 쓰지 마세요.\n"
    "- 다음 낱말은 어떤 뜻으로도 쓰지 마세요: {banned}\n"
    "- 정보에 없는 내용은 지어내지 마세요.\n"
    "- 존댓말, 3~4개 짧은 문단, 500자 이내. 제목·목록 기호 없이 본문만 출력하세요."
)


class DetailNotAvailable(Exception):
    """해금 조건 미충족(403)."""


class DetailInProgress(Exception):
    """같은 자녀의 해설을 이미 만들고 있음(409)."""


class DetailGenerationFailed(Exception):
    """AI 호출 실패 또는 검사 미통과(503). 메시지에 생성문을 넣지 않는다."""


async def eligible_review_count(db: AsyncSession, user_id: int) -> int:
    """앞뒤 공백·줄바꿈을 뺀 본문이 50자 이상인 후기 수. 사용자당 후기가 많지 않아 길이는 파이썬에서 잰다."""
    rows = await db.execute(
        select(AcademyReview.review_text).where(
            AcademyReview.author_id == user_id,
            AcademyReview.is_hidden.is_not(True),
            AcademyReview.is_seed.is_not(True),
        )
    )
    return sum(1 for (text,) in rows if len((text or "").strip()) >= MIN_REVIEW_LENGTH)


async def can_unlock(db: AsyncSession, user: User) -> bool:
    # 요청 중 조건부 UPDATE로 바뀔 수 있어 user 객체 값 대신 DB에서 다시 읽는다
    used = (await db.execute(select(User.saju_detail_unlocks).where(User.id == user.id))).scalar() or 0
    return await eligible_review_count(db, user.id) > used


def _is_stale_reservation(profile: ChildSajuProfile, now: datetime) -> bool:
    return (profile.detail_text is None and profile.detail_consent_at is not None
            and profile.detail_consent_at < now - STALE_RESERVATION)


async def can_unlock_child(db: AsyncSession, user: User, profile: ChildSajuProfile) -> bool:
    """이 자녀의 해설을 지금 열 수 있는지(새 해금 가능 또는 남은 예약을 다시 잡을 수 있음)."""
    if profile.detail_text is not None or not profile.trait_candidates:
        return False
    if _is_stale_reservation(profile, datetime.utcnow()):
        return True
    return profile.detail_consent_at is None and await can_unlock(db, user)


def build_prompt(profile: ChildSajuProfile, school_type: str | None) -> str:
    """기질 문장·추천 학습 방법·학습 방식 이름·학교급만 넣는다(명식·십성 이름·생년월일 제외)."""
    rules = load_rule_set()
    lines = [_PROMPT_HEAD.format(banned=", ".join(rules["banned_expressions"])), "", "[아이 기질 정보]"]
    school = _SCHOOL_LABELS.get(school_type or "")
    if school:
        lines.append(f"- 학교급: {school}")
    for t in profile.trait_candidates or []:
        trait = Trait(t["ten_god"], t["role"], t["share"], tuple(t.get("rule_ids") or ()))
        view = trait_view(trait, rules, school_type)
        style = career_view(trait, rules)["learning_style"]
        role = "주된 기질" if t["role"] == "primary" else "보조 기질"
        lines.append(f"- {role}: {view['text']}. 잘 맞을 수 있는 학습 방법: {view['method']}. "
                     f"학습 방식 유형: {style['label']}")
    return "\n".join(lines)


def is_safe(text: str) -> bool:
    return not find_banned_expressions(text) and not any(t in text for t in _OUTER_LAYER_TERMS)


def _call_gemini_sync(prompt: str) -> str:
    import google.generativeai as genai

    genai.configure(api_key=settings.GOOGLE_API_KEY)
    model = genai.GenerativeModel(settings.GEMINI_MODEL)
    resp = model.generate_content(prompt)
    return (resp.text or "").strip()


async def _generate(prompt: str) -> str:
    try:
        text = await asyncio.wait_for(asyncio.to_thread(_call_gemini_sync, prompt), timeout=GEMINI_TIMEOUT_SEC)
    except Exception as e:  # 타임아웃·API 오류
        logger.warning("saju detail generation failed: %s", type(e).__name__)
        raise DetailGenerationFailed from None
    if not text or not is_safe(text):
        logger.warning("saju detail dropped: empty or banned/outer-layer term")  # 생성문은 로그에 남기지 않는다
        raise DetailGenerationFailed
    return text


async def _reserve(db: AsyncSession, user: User, profile: ChildSajuProfile) -> bool:
    """노트와 해금 횟수를 조건부 UPDATE로 잡는다. 반환값: 새 해금을 썼는지(실패 시 되돌릴 때 필요)."""
    now = datetime.utcnow()
    stale_before = now - STALE_RESERVATION
    stale = _is_stale_reservation(profile, now)
    claim = await db.execute(
        update(ChildSajuProfile)
        .where(ChildSajuProfile.id == profile.id, ChildSajuProfile.detail_text.is_(None),
               (ChildSajuProfile.detail_consent_at < stale_before) if stale
               else ChildSajuProfile.detail_consent_at.is_(None))
        .values(detail_consent_version=DETAIL_CONSENT_VERSION, detail_consent_at=now)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        await db.rollback()
        raise DetailInProgress("AI 해설을 만들고 있어요. 잠시 후 다시 확인해 주세요.")
    if stale:
        await db.commit()  # 남은 예약은 이미 해금을 쓴 것이라 횟수를 다시 올리지 않는다
        return False
    eligible = await eligible_review_count(db, user.id)
    used = await db.execute(
        update(User)
        .where(User.id == user.id, User.saju_detail_unlocks < eligible)
        .values(saju_detail_unlocks=User.saju_detail_unlocks + 1)
        .execution_options(synchronize_session=False)
    )
    if used.rowcount != 1:
        await db.rollback()
        raise DetailNotAvailable(f"학원 후기를 1건({MIN_REVIEW_LENGTH}자 이상) 쓰면 자녀 1명의 AI 해설을 열 수 있어요.")
    await db.commit()  # Gemini를 기다리는 동안 트랜잭션·연결을 붙잡지 않는다
    return True


async def _release(db: AsyncSession, user_id: int, profile_id: int, used_unlock: bool) -> None:
    """새 해금이었으면 예약과 횟수를 모두 되돌린다. 남은 예약을 다시 잡은 경우는 해금을 이미 썼으므로
    예약을 '오래된 예약' 상태로 돌려 다음 시도에서 다시 잡을 수 있게 둔다."""
    values = ({"detail_consent_version": None, "detail_consent_at": None} if used_unlock
              else {"detail_consent_at": datetime.utcnow() - STALE_RESERVATION - timedelta(seconds=1)})
    await db.execute(
        update(ChildSajuProfile)
        .where(ChildSajuProfile.id == profile_id, ChildSajuProfile.detail_text.is_(None))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if used_unlock:
        await db.execute(
            update(User)
            .where(User.id == user_id, User.saju_detail_unlocks > 0)
            .values(saju_detail_unlocks=User.saju_detail_unlocks - 1)
            .execution_options(synchronize_session=False)
        )
    await db.commit()


async def create_detail(db: AsyncSession, user: User, child: UserChild, profile: ChildSajuProfile) -> str:
    """해설 문장을 돌려준다. 이미 있으면 그대로, 없으면 예약 → 생성 → 저장."""
    if profile.detail_text:
        return profile.detail_text
    if not profile.trait_candidates:
        raise DetailNotAvailable("뚜렷한 기질을 정하지 못한 노트는 AI 해설을 만들 수 없어요.")
    if not settings.GOOGLE_API_KEY:
        logger.warning("saju detail skipped: GOOGLE_API_KEY not configured")
        raise DetailGenerationFailed
    prompt = build_prompt(profile, child.school_type)
    profile_id, user_id = profile.id, user.id
    used_unlock = await _reserve(db, user, profile)
    try:
        text = await _generate(prompt)
    except DetailGenerationFailed:
        await _release(db, user_id, profile_id, used_unlock)
        raise
    saved = await db.execute(
        update(ChildSajuProfile)
        .where(ChildSajuProfile.id == profile_id, ChildSajuProfile.detail_text.is_(None))
        .values(detail_text=text, detail_generated_at=datetime.utcnow())
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if saved.rowcount != 1:
        # 생성 중 노트가 삭제·재등록됨 — 저장할 곳이 없다. 해금은 쓴 것으로 둔다(이미 과금됨)
        raise DetailInProgress("기질 노트가 바뀌어 AI 해설을 저장하지 못했어요. 노트를 다시 열어 주세요.")
    return text
