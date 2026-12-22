"""자녀 사주 성향 노트 저장·조회.

개인정보 원칙(설계서 5장): 생년월일·출생시각·출생지는 계산에만 쓰고 저장하거나 로그로 남기지 않는다.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.service_models import ChildSajuProfile, User, UserChild
from app.schemas.saju import SajuCareer, SajuHint, SajuPillars, SajuProfileCreate, SajuProfileResponse, SajuTrait
from app.services.saju.manseryeok import BirthInput, Pillars, calculate_pillars, to_solar_date
from app.services.saju.ruleset import Analysis, Trait, analyze, career_view, load_rule_set, trait_view

# docs/SAJU_CONSENT_DRAFT.md. 문구가 바뀌면 올린다. 저장값 끝에 동의 주체(-guardian / -subject)를 붙인다
CONSENT_VERSION = "saju-consent-v2-draft"
_KST = timezone(timedelta(hours=9))
# 법률 검토 A3: 만 14세 이상은 법정대리인 동의 특례 대상이 아니므로 자녀 본인의 동의를 받는다
GUARDIAN_CONSENT_AGE = 14
CONSENT_MISMATCH_MESSAGE = {
    "guardian": "만 14세 미만 자녀는 법정대리인 동의가 필요해요. 동의 항목을 다시 확인해 주세요.",
    "subject": "만 14세 이상 자녀는 자녀 본인의 동의가 필요해요. 동의 항목을 다시 확인해 주세요.",
}


def kst_today() -> date:
    return datetime.now(_KST).date()


async def get_owned_child(db: AsyncSession, user: User, child_id: int) -> UserChild | None:
    result = await db.execute(select(UserChild).where(UserChild.id == child_id, UserChild.user_id == user.id))
    return result.scalar_one_or_none()


def _birth_input(req: SajuProfileCreate) -> BirthInput:
    return BirthInput(
        year=req.year, month=req.month, day=req.day,
        is_lunar=req.is_lunar, is_leap_month=req.is_leap_month,
        hour=req.hour, minute=req.minute,
        time_period=req.time_period if req.time_period in ("am", "pm") else None,
        province=req.province,
    )


def calculate(req: SajuProfileCreate) -> Pillars:
    """ManseryeokError(입력값 미포함 메시지)는 호출부에서 422로 바꾼다."""
    return calculate_pillars(_birth_input(req), not_after=kst_today())


def is_under_age_limit(req: SajuProfileCreate, today: date | None = None) -> bool:
    """만 나이(양력 생일 기준)가 GUARDIAN_CONSENT_AGE 미만이면 True. calculate()가 통과한 입력에만 호출한다."""
    birth = to_solar_date(_birth_input(req))
    today = today or kst_today()
    age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return age < GUARDIAN_CONSENT_AGE


def required_consent_basis(req: SajuProfileCreate, today: date | None = None) -> str:
    """만 14세 미만이면 'guardian'(법정대리인), 이상이면 'subject'(자녀 본인)."""
    return "guardian" if is_under_age_limit(req, today) else "subject"


def consent_version_for(basis: str) -> str:
    return f"{CONSENT_VERSION}-{basis}"


async def save_profile(db: AsyncSession, child_id: int, pillars: Pillars, analysis: Analysis,
                       consent_basis: str) -> ChildSajuProfile:
    """자녀당 1건. 다시 등록하면 이전 결과(AI 해설 포함)를 지우고 새로 만든다.

    같은 자녀로 동시에 요청이 오면 child_id 유니크 충돌이 날 수 있어 한 번 다시 시도한다.
    """
    try:
        return await _replace_profile(db, child_id, pillars, analysis, consent_basis)
    except IntegrityError:
        await db.rollback()
        return await _replace_profile(db, child_id, pillars, analysis, consent_basis)


async def _replace_profile(db: AsyncSession, child_id: int, pillars: Pillars, analysis: Analysis,
                           consent_basis: str) -> ChildSajuProfile:
    await db.execute(delete(ChildSajuProfile).where(ChildSajuProfile.child_id == child_id))
    now = datetime.utcnow()
    profile = ChildSajuProfile(
        child_id=child_id,
        year_pillar=pillars.year,
        month_pillar=pillars.month,
        day_pillar=pillars.day,
        hour_pillar=pillars.hour,
        year_month_candidates=[list(c) for c in pillars.year_month_candidates] or None,
        five_elements=analysis.five_elements,
        ten_gods_summary=analysis.shares,
        trait_candidates=[
            {"ten_god": t.ten_god, "role": t.role, "share": t.share, "rule_ids": list(t.rule_ids)}
            for t in analysis.traits
        ],
        survey_hints=[
            {"field": h.field, "value": h.value, "source": h.source, "rule_id": h.rule_id}
            for h in analysis.hints
        ],
        engine_version=pillars.engine_version,
        rule_set_version=analysis.rule_set_version,
        consent_version=consent_version_for(consent_basis),
        consent_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def get_profile(db: AsyncSession, child_id: int) -> ChildSajuProfile | None:
    result = await db.execute(select(ChildSajuProfile).where(ChildSajuProfile.child_id == child_id))
    return result.scalar_one_or_none()


async def delete_profile(db: AsyncSession, child_id: int) -> bool:
    result = await db.execute(delete(ChildSajuProfile).where(ChildSajuProfile.child_id == child_id))
    await db.commit()
    return (result.rowcount or 0) > 0


def to_response(profile: ChildSajuProfile, can_unlock_detail: bool = False,
                school_type: str | None = None) -> SajuProfileResponse:
    rules = load_rule_set()
    traits = [
        SajuTrait(**{k: v for k, v in trait_view(Trait(t["ten_god"], t["role"], t["share"], tuple(t["rule_ids"])), rules, school_type).items()
                     if k != "rule_ids"})
        for t in profile.trait_candidates
    ]
    return SajuProfileResponse(
        child_id=profile.child_id,
        pillars=SajuPillars(year=profile.year_pillar, month=profile.month_pillar,
                            day=profile.day_pillar, hour=profile.hour_pillar),
        month_undetermined=profile.month_pillar is None,
        year_month_candidates=profile.year_month_candidates or [],
        five_elements=profile.five_elements,
        traits=traits,
        survey_hints=[
            SajuHint(field=h["field"], value=h["value"],
                     display_text=rules.get("hint_display_text", {}).get(h["field"], {}).get(h["value"]))
            for h in profile.survey_hints
        ],
        career=[SajuCareer(**career_view(Trait(t["ten_god"], t["role"], t["share"], tuple(t["rule_ids"])), rules))
                for t in profile.trait_candidates],
        career_notice=rules["career"]["notice"],
        message=None if traits else rules["messages"]["no_common_trait"],
        has_detail=profile.detail_text is not None,
        detail_text=profile.detail_text,
        can_unlock_detail=profile.detail_text is None and bool(profile.trait_candidates) and can_unlock_detail,
        disclaimer=rules["messages"]["disclaimer"],
        engine_version=profile.engine_version,
        rule_set_version=profile.rule_set_version,
    )
