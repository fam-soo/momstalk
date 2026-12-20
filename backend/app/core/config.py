from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "MomsTalk"
    DEBUG: bool = False

    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # 익명화 해시용 별도 시크릿 (서비스 DB와 인증 DB 연결 고리 단절)
    ANON_HASH_SECRET: str

    SMS_API_KEY: str = ""
    SMS_API_SECRET: str = ""
    SMS_SENDER: str = ""

    NEIS_API_KEY: str = ""

    # 학원 추천 결과 상위 후보 AI 비교 설명용 (scripts/summarize_reviews.py와 동일 키 재사용)
    # 미설정 시 AI 비교 없이 규칙 기반 매칭 이유만 노출 (graceful degradation)
    GOOGLE_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"

    # 사주 성향 노트(/api/v1/saju) 기능 플래그 — 규칙표 검수·동의 문구 법률 검토 전까지 꺼 둔다.
    # 꺼져 있으면 모든 사주 API가 404를 반환한다.
    SAJU_ENABLED: bool = False
    # 플래그가 꺼져 있어도 사주 기능을 보여 줄 베타 계정 ID(쉼표 구분). 예: "12,34"
    SAJU_BETA_USER_IDS: str = ""

    # 카카오 로그인
    KAKAO_CLIENT_ID: str = ""           # REST API 키
    KAKAO_REDIRECT_URI: str = ""        # 앱 딥링크 (카카오 콘솔 등록 필요)

    # 추천 링크 웹 URL (Flutter Web PWA — HTTPS 필수)
    INVITE_DEEPLINK_BASE: str = "https://momstalk.co.kr/invite"

    # Firebase Cloud Messaging — service account JSON 내용을 그대로 환경변수에 주입
    # 값이 없으면 FCM 발송 없이 무시 (graceful degradation)
    FCM_SERVICE_ACCOUNT_JSON: str = ""

    # Supabase Storage (S3 대신 사용 — SUPABASE_URL, SUPABASE_SERVICE_KEY 만 필요)
    SUPABASE_URL: str = ""          # e.g. https://xxxx.supabase.co
    SUPABASE_SERVICE_KEY: str = ""  # service_role key (Supabase > Settings > API)

    # AWS S3 (레거시 — 미설정 시 Supabase Storage 사용)
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_BUCKET: str = "momstalk-media"
    AWS_REGION: str = "ap-northeast-2"

    ALLOWED_ORIGINS: str = "http://localhost:3000,https://momstalk.co.kr,https://www.momstalk.co.kr"

    @property
    def saju_beta_user_ids(self) -> frozenset[int]:
        # isdigit()은 "²" 같은 문자도 True라 int()가 실패한다 — ASCII 숫자만 받아 설정 오타로 500이 나지 않게
        ids = (v.strip() for v in self.SAJU_BETA_USER_IDS.split(","))
        return frozenset(int(v) for v in ids if v.isascii() and v.isdecimal())

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    class Config:
        env_file = ".env"


settings = Settings()
