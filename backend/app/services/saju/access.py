"""사주 기능 노출 판단. /auth/me의 saju_enabled와 /api/v1/saju 라우터가 같은 기준을 쓴다."""
from app.core.config import settings


def saju_enabled_for(user_id: int | None) -> bool:
    """전체 공개(SAJU_ENABLED)이거나 베타 허용 계정이면 True."""
    if settings.SAJU_ENABLED:
        return True
    return user_id is not None and user_id in settings.saju_beta_user_ids
