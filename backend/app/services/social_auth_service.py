"""
카카오 로그인 서비스.
카카오 서버에서 전화번호 동의항목을 포함한 사용자 정보를 가져와
anon_id(HMAC)로 변환 후 서비스 DB에 User를 생성/조회한다.

전화번호는 이 함수 내에서만 사용되고 서비스 DB에 저장되지 않는다.
"""
from datetime import datetime

import httpx

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.rate_limit import RateLimit
from app.core.security import make_anon_id, create_access_token, create_refresh_token
from app.models.service_models import User
from app.services.auth_service import _random_anon_nickname as _random_nickname


KAKAO_ME_URL = "https://kapi.kakao.com/v2/user/me"


async def _fetch_kakao_profile(kakao_access_token: str) -> dict:
    """카카오 API로 사용자 정보 조회. 카카오 고유 ID만 사용."""
    headers = {"Authorization": f"Bearer {kakao_access_token}"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(KAKAO_ME_URL, headers=headers)
    if resp.status_code != 200:
        raise ValueError(f"카카오 API 오류: {resp.status_code}")
    data = resp.json()
    kakao_id = str(data["id"])
    return {"kakao_id": kakao_id}



async def kakao_login(
    kakao_access_token: str,
    service_db: AsyncSession,
    request: Request | None = None,
) -> tuple[str, str, User]:
    """
    카카오 AccessToken → JWT(access, refresh) 반환.
    신규 유저는 member_grade='lurker', auth_pending=False로 생성된다.
    """
    profile = await _fetch_kakao_profile(kakao_access_token)
    # IP 기준 RateLimit.login()과 별개로 계정 자체를 기준으로도 제한한다 —
    # CGNAT로 IP가 겹쳐도 이건 영향받지 않는다(RateLimit.kakao_account 참고).
    await RateLimit.kakao_account(profile["kakao_id"])
    anon_id = make_anon_id(profile["kakao_id"])

    result = await service_db.execute(select(User).where(User.anon_id == anon_id))
    user = result.scalar_one_or_none()

    raw_kakao_id = profile["kakao_id"]

    if not user:
        # 신규 계정 생성 경로만 별도로 더 타이트하게 제한한다(재로그인 폭주와
        # 분리 — RateLimit.login 참고). request가 없는 호출부(레거시/테스트)는
        # 건너뛴다.
        if request is not None:
            await RateLimit.signup(request)
        # 카카오 버튼 연타, 느린 네트워크로 인한 클라이언트 재시도, 여러 탭에서
        # 동시 로그인 등으로 같은 anon_id에 대해 두 요청이 동시에 들어오면
        # 두 번째 INSERT가 UNIQUE 제약(anon_id)을 위반해 처리되지 않은
        # IntegrityError → 500으로 로그인 자체가 실패했다. dev_lurker_login과
        # 동일하게 방금 다른 요청이 만든 행을 다시 조회해 그대로 로그인 처리한다.
        try:
            user = User(
                anon_id=anon_id,
                kakao_id=raw_kakao_id,
                nickname=_random_nickname(),
                # school 정보는 이후 단계(캡처/초대)에서 채움
                school_code="__pending__",
                school_name="",
                grade=1,
                school_type=None,
                social_provider="kakao",
                member_grade="lurker",
                auth_pending=False,
            )
            service_db.add(user)
            await service_db.commit()
            await service_db.refresh(user)
        except IntegrityError:
            await service_db.rollback()
            result = await service_db.execute(select(User).where(User.anon_id == anon_id))
            user = result.scalar_one()
    else:
        # 기존 유저 — 소셜 프로바이더·kakao_id 업데이트
        if not user.social_provider:
            user.social_provider = "kakao"
        if not user.kakao_id:
            user.kakao_id = raw_kakao_id

    # 관리자 화면 접속 통계 (신규/기존 유저 공통 — 카카오 로그인 성공 시마다 갱신)
    user.last_login_at = datetime.utcnow()
    user.login_count = (user.login_count or 0) + 1
    await service_db.commit()
    await service_db.refresh(user)

    access_token = create_access_token(str(user.id))
    refresh_token = create_refresh_token(str(user.id))
    return access_token, refresh_token, user
