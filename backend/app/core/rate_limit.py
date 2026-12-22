"""Redis 슬라이딩 윈도우 Rate Limiter.

사용법:
    from app.core.rate_limit import RateLimit
    @router.post("/sms/send")
    async def send_sms(req: Request, ...):
        await RateLimit.sms(req)
        ...
"""
import logging
import time
from typing import Optional

from fastapi import HTTPException, Request, status

_redis = None
_logger = logging.getLogger("app.rate_limit")
_WARN_INTERVAL_SEC = 60.0
_last_redis_warn = 0.0


def _warn_redis_unavailable(reason: str) -> None:
    """Redis 장애 시 제한이 생략(fail-open)된다는 경고. 요청마다 찍히면 로그가 폭주하므로 60초에 1회."""
    global _last_redis_warn
    now = time.monotonic()
    if now - _last_redis_warn >= _WARN_INTERVAL_SEC:
        _last_redis_warn = now
        _logger.warning("rate limit 생략(Redis 사용 불가): %s", reason)


async def _get_redis():
    global _redis
    if _redis is None:
        try:
            import redis.asyncio as aioredis
            from app.core.config import settings
            _redis = aioredis.from_url(settings.REDIS_URL, encoding="utf-8", decode_responses=True)
            await _redis.ping()
        except Exception as e:
            _redis = None
            _warn_redis_unavailable(f"연결 실패 {type(e).__name__}")
    return _redis


def _user_id_from_request(request: Request) -> Optional[int]:
    """Authorization Bearer 액세스 토큰이 서명 검증을 통과하면 사용자 ID, 아니면 None.

    refresh 토큰·만료/위조 토큰은 None — 이 경우 IP 기준으로 떨어진다."""
    auth = request.headers.get("Authorization") or ""
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    try:
        from app.core.security import decode_token
        payload = decode_token(token.strip())
        if payload.get("type") == "refresh":
            return None
        return int(payload["sub"])
    except Exception:
        return None


def rate_key(request: Request) -> str:
    """제한 키: 유효한 로그인 토큰이면 `u:{id}`, 아니면 IP.

    X-Forwarded-For 위조로 로그인 사용자의 제한을 우회하지 못하게 한다."""
    uid = _user_id_from_request(request)
    return f"u:{uid}" if uid is not None else _client_ip(request)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def _check(key: str, limit: int, window_sec: int, request: Optional[Request] = None) -> None:
    """슬라이딩 윈도우: Redis ZSET 기반. Redis 미사용 시 통과."""
    r = await _get_redis()
    if r is None:
        return

    now = time.time()
    window_start = now - window_sec

    try:
        pipe = r.pipeline()
        pipe.zremrangebyscore(key, "-inf", window_start)
        pipe.zadd(key, {str(now): now})
        pipe.zcard(key)
        pipe.expire(key, window_sec + 1)
        results = await pipe.execute()
    except Exception as e:  # Redis 장애로 서비스 전체가 500이 되지 않게 fail-open
        _warn_redis_unavailable(f"명령 실패 {type(e).__name__}")
        return

    count = results[2]
    if count > limit:
        # 2026-08-15: 실제 시도 횟수보다 훨씬 적은데도 429가 발생한 사례가
        # 있었다 — X-Forwarded-For 해석이 잘못돼 서로 다른 기기가 같은 키로
        # 합산되고 있을 가능성을 의심 중. 원인 특정 전까지 재발 시 바로 조사할
        # 수 있게 실제 카운트/키를 로그에 남긴다.
        import logging
        logging.getLogger("app.rate_limit").warning(
            "rate limit exceeded: key=%s count=%d limit=%d window=%ds", key, count, limit, window_sec
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"요청이 너무 많습니다. {window_sec}초 후 다시 시도해주세요.",
            headers={"Retry-After": str(window_sec)},
        )


class RateLimit:
    """엔드포인트별 Rate Limit 규칙."""

    @staticmethod
    async def sms(request: Request) -> None:
        """SMS 발송: IP당 5분에 3회"""
        ip = _client_ip(request)
        await _check(f"rl:sms:{ip}", limit=3, window_sec=300, request=request)

    @staticmethod
    async def post_create(request: Request) -> None:
        """게시글 작성: 사용자(비로그인은 IP)당 1분에 5회"""
        ip = rate_key(request)
        await _check(f"rl:post:{ip}", limit=5, window_sec=60, request=request)

    @staticmethod
    async def comment_create(request: Request) -> None:
        """댓글 작성: IP당 1분에 10회"""
        ip = rate_key(request)
        await _check(f"rl:comment:{ip}", limit=10, window_sec=60, request=request)

    @staticmethod
    async def login(request: Request) -> None:
        """카카오 로그인 시도: IP당 5분에 30회.

        비밀번호 대입이 불가능한 구조(카카오 OAuth로 이미 검증된 access
        token만 받음)라 브루트포스 방어 목적은 크지 않다 — 원래 10회였는데
        가구/사무실 공유 와이파이에서 계정 여러 개로 동시에 테스트만 해도
        걸려서(2026-08-15) 완화했다. 대신 신규가입은 signup()으로 별도
        타이트하게 제한한다."""
        ip = _client_ip(request)
        await _check(f"rl:login:{ip}", limit=30, window_sec=300, request=request)

    @staticmethod
    async def kakao_account(kakao_id: str) -> None:
        """카카오 계정 ID당 5분에 10회.

        IP 기준 login()과 별개로 둔다 — 국내 이동통신사 CGNAT 특성상 서로
        무관한 여러 사용자가 같은 순간 같은 공인 IP를 공유하는 경우가
        흔해서(2026-08-15, 실제 시도 2회인데 IP 제한에 걸린 사례), IP만으로는
        "누가 진짜 반복 시도 중인지"를 정확히 못 가른다. kakao_id는 실제
        계정을 정확히 식별하므로 CGNAT 영향을 받지 않는다."""
        await _check(f"rl:kakao_acct:{kakao_id}", limit=10, window_sec=300)

    @staticmethod
    async def signup(request: Request) -> None:
        """신규 계정 생성: IP당 1시간에 5회.

        login()과 별도 키 — 재로그인 폭주는 완화했지만, 계정 대량 생성(어뷰징/
        DB 오염) 경로는 계속 타이트하게 막는다. 정상적인 가구/사무실에서
        1시간 내 신규 가입이 5명을 넘는 경우는 드물다."""
        ip = _client_ip(request)
        await _check(f"rl:signup:{ip}", limit=5, window_sec=3600, request=request)

    @staticmethod
    async def report(request: Request) -> None:
        """신고: IP당 1분에 5회"""
        ip = rate_key(request)
        await _check(f"rl:report:{ip}", limit=5, window_sec=60, request=request)

    @staticmethod
    async def academy_search(request: Request) -> None:
        """학원 검색: IP당 1분에 30회 (스크래핑 방어)"""
        ip = rate_key(request)
        await _check(f"rl:acad_search:{ip}", limit=30, window_sec=60, request=request)

    @staticmethod
    async def academy_detail(request: Request) -> None:
        """학원 상세/후기: IP당 1분에 60회"""
        ip = rate_key(request)
        await _check(f"rl:acad_detail:{ip}", limit=60, window_sec=60, request=request)

    @staticmethod
    async def saju_detail(user_id: int) -> None:
        """기질 노트 AI 해설 생성 시도: 사용자당 하루 5회(유료 Gemini 호출 — 검사 탈락 재시도 남용 방지)"""
        await _check(f"rl:saju_detail:{user_id}", limit=5, window_sec=86400)

    @staticmethod
    async def saju_feedback(user_id: int) -> None:
        """기질 노트 피드백: 사용자당 하루 20회"""
        await _check(f"rl:saju_feedback:{user_id}", limit=20, window_sec=86400)

    @staticmethod
    async def school_search(request: Request) -> None:
        """학교 검색: IP당 1분에 20회"""
        ip = rate_key(request)
        await _check(f"rl:school:{ip}", limit=20, window_sec=60, request=request)
