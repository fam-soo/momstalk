"""사주 성향 노트 API (설계: docs/SAJU_DESIGN_v0.2.md 3-2).

SAJU_ENABLED가 꺼져 있으면 베타 허용 계정(SAJU_BETA_USER_IDS) 외에는 모든 엔드포인트가 404다. 요청 본문(생년월일)은 로그로 남기지 않는다.
다른 사람의 자녀 ID는 존재 여부를 드러내지 않도록 404로 처리한다.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, optional_bearer_scheme
from app.core.config import settings
from app.core.rate_limit import RateLimit
from app.core.security import decode_token
from app.db import get_service_db
from app.models.service_models import SajuFeedback, User, UserChild
from app.schemas.saju import (
    SajuCreateResult, SajuDetailCreate, SajuFeedbackCreate, SajuProfileCreate, SajuProfileResponse,
)
from app.services.saju import detail_service, profile_service
from app.services.saju.access import saju_enabled_for
from app.services.saju.manseryeok import ManseryeokError
from app.services.saju.ruleset import analyze


def _token_user_id(credentials: HTTPAuthorizationCredentials | None) -> int | None:
    """서명만 확인해 사용자 ID를 꺼낸다. 계정 상태 검사는 각 엔드포인트의 get_current_user가 한다."""
    if credentials is None:
        return None
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") == "refresh":
            return None
        return int(payload["sub"])
    except Exception:
        return None


def _require_enabled(credentials: HTTPAuthorizationCredentials | None = Depends(optional_bearer_scheme)) -> None:
    # 비공개 상태에서는 토큰이 없거나 틀려도 401이 아닌 404 — 기능 존재를 드러내지 않는다
    if not saju_enabled_for(_token_user_id(credentials)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


router = APIRouter(prefix="/saju", tags=["saju"], dependencies=[Depends(_require_enabled)],
                   include_in_schema=settings.SAJU_ENABLED)  # 꺼져 있으면 API 문서에도 숨김

SAJU_PATH_PREFIX = "/api/v1/saju"


async def saju_validation_exception_handler(request: Request, exc: RequestValidationError):
    """사주 경로의 422는 입력값(input·ctx)을 되돌려 주지 않는다 — 생년월일이 응답·프록시 로그에 남지 않게.

    main.py에서 앱 전역 RequestValidationError 핸들러로 등록하며, 다른 경로는 FastAPI 기본 동작 그대로다.
    """
    if not request.url.path.startswith(SAJU_PATH_PREFIX):
        return await request_validation_exception_handler(request, exc)
    # 본문 JSON 파싱은 라우터 의존성보다 먼저 실패하므로, 비공개 상태라면 여기서도 404로 숨긴다
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    credentials = HTTPAuthorizationCredentials(scheme=scheme, credentials=token) if scheme.lower() == "bearer" and token else None
    if not saju_enabled_for(_token_user_id(credentials)):
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": "Not Found"})
    errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": errors})

_CHILD_NOT_FOUND = "자녀 정보를 찾을 수 없어요."


async def _owned_child_or_404(db: AsyncSession, user: User, child_id: int) -> UserChild:
    child = await profile_service.get_owned_child(db, user, child_id)
    if child is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_CHILD_NOT_FOUND)
    return child


@router.post("/children/{child_id}/profile", response_model=SajuCreateResult)
async def create_profile(
    child_id: int,
    req: SajuProfileCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_service_db),
) -> SajuCreateResult:
    child = await _owned_child_or_404(db, user, child_id)
    school_type = child.school_type  # 아래 commit 뒤에는 객체가 만료돼 다시 읽을 수 없다
    try:
        pillars = profile_service.calculate(req)
    except ManseryeokError as e:
        # 메시지에 입력값이 들어가지 않도록 만세력 모듈이 보장한다
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from None
    basis = profile_service.required_consent_basis(req)
    if req.consent_basis != basis:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=profile_service.CONSENT_MISMATCH_MESSAGE[basis])
    if pillars.needs_time_period and req.time_period is None:
        return SajuCreateResult(needs_time_period=True)  # 저장하지 않음. 화면에서 오전/오후를 묻는다
    profile = await profile_service.save_profile(db, child_id, pillars, analyze(pillars), basis)
    return SajuCreateResult(needs_time_period=False, profile=profile_service.to_response(
        profile, await detail_service.can_unlock_child(db, user, profile), school_type))


@router.get("/children/{child_id}/profile", response_model=SajuProfileResponse)
async def read_profile(
    child_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_service_db),
) -> SajuProfileResponse:
    child = await _owned_child_or_404(db, user, child_id)
    profile = await profile_service.get_profile(db, child_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="성향 노트가 없어요.")
    return profile_service.to_response(profile, await detail_service.can_unlock_child(db, user, profile),
                                       child.school_type)


@router.post("/children/{child_id}/note/detail", response_model=SajuProfileResponse)
async def create_detail(
    child_id: int,
    req: SajuDetailCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_service_db),
) -> SajuProfileResponse:
    """AI 해설 열기(후기 해금 + 국외 이전 동의). 이미 열었으면 저장된 해설을 그대로 돌려준다."""
    child = await _owned_child_or_404(db, user, child_id)
    school_type = child.school_type  # 아래 commit·expire_all 뒤에는 다시 읽을 수 없다
    profile = await profile_service.get_profile(db, child_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="성향 노트가 없어요.")
    if profile.detail_text is None:
        await RateLimit.saju_detail(user.id)  # 유료 호출 시도 횟수 제한(이미 만든 해설 조회는 제외)
    try:
        await detail_service.create_detail(db, user, child, profile)
    except detail_service.DetailNotAvailable as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e)) from None
    except detail_service.DetailInProgress as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except detail_service.DetailGenerationFailed:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="지금은 AI 해설을 만들 수 없어요. 잠시 후 다시 시도해 주세요. 해금 기회는 그대로 남아 있어요.") from None
    db.expire_all()  # 조건부 UPDATE로 바뀐 값을 다시 읽는다
    profile = await profile_service.get_profile(db, child_id)
    return profile_service.to_response(profile, await detail_service.can_unlock_child(db, user, profile),
                                       school_type)


@router.post("/children/{child_id}/feedback", status_code=status.HTTP_204_NO_CONTENT)
async def send_feedback(
    child_id: int,
    req: SajuFeedbackCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_service_db),
) -> Response:
    """도움됐어요/불편해요. 계정·자녀·노트와 연결하지 않고 규칙표 버전·기질 키만 남긴다(횟수 제한만 사용자 단위)."""
    await _owned_child_or_404(db, user, child_id)
    profile = await profile_service.get_profile(db, child_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="성향 노트가 없어요.")
    if req.target == "detail" and profile.detail_text is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="AI 해설이 없어요.")
    await RateLimit.saju_feedback(user.id)
    db.add(SajuFeedback(
        target=req.target, rating=req.rating, reasons=req.reasons or None,
        trait_keys=[t["ten_god"] for t in profile.trait_candidates or []] or None,
        rule_set_version=profile.rule_set_version,
    ))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/children/{child_id}/profile", status_code=status.HTTP_204_NO_CONTENT)
async def remove_profile(
    child_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_service_db),
) -> Response:
    """동의 철회 = 삭제. 계산 결과와 AI 해설을 함께 지운다."""
    await _owned_child_or_404(db, user, child_id)
    await profile_service.delete_profile(db, child_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
