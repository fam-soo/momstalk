"""사주 성향 노트 API 스키마 (설계: docs/SAJU_DESIGN_v0.2.md 3-2)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class SajuProfileCreate(BaseModel):
    """자녀 사주 등록 요청. 생년월일시는 계산에만 쓰고 저장·로그하지 않는다."""
    year: int = Field(ge=1900, le=2100)  # 실제 지원 범위(1950~2050)는 만세력 모듈이 검사. 여기선 과대 정수만 차단
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    is_lunar: bool = False
    is_leap_month: bool = False
    hour: Optional[int] = Field(default=None, ge=0, le=23)  # None = 출생시각 모름
    minute: int = Field(default=0, ge=0, le=59)
    # 시각을 모를 때만: 오전/오후. "unknown"은 물어봤지만 모른다는 뜻(후보 2개로 저장)
    time_period: Optional[Literal["am", "pm", "unknown"]] = None
    province: Optional[str] = Field(default=None, max_length=10)  # 출생 시·도, None이면 서울 기준
    agree_collection: bool  # [필수] 자녀 정보 수집·이용 동의
    # [필수] 동의 주체 확인. 만 14세 미만은 법정대리인(guardian), 만 14세 이상은 자녀 본인(subject) 동의.
    # 실제로 필요한 유형은 서버가 생년월일로 정하고, 보낸 consent_basis가 다르면 422.
    consent_basis: Optional[Literal["guardian", "subject"]] = None
    consent_confirmed: Optional[bool] = None
    # 이전 앱(PWA 캐시) 호환: is_legal_guardian=true만 보내면 consent_basis="guardian" 확인으로 본다
    is_legal_guardian: Optional[bool] = None

    @field_validator("agree_collection")
    @classmethod
    def must_agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("필수 동의 항목에 동의해야 성향 노트를 만들 수 있어요.")
        return v

    @model_validator(mode="after")
    def must_confirm_consent(self) -> "SajuProfileCreate":
        if self.consent_basis is None and self.is_legal_guardian:
            self.consent_basis, self.consent_confirmed = "guardian", True
        if self.consent_basis is None or not self.consent_confirmed:
            raise ValueError("필수 동의 항목에 동의해야 성향 노트를 만들 수 있어요.")
        return self


class SajuPillars(BaseModel):
    year: Optional[str]
    month: Optional[str]
    day: str
    hour: Optional[str]


class SajuTrait(BaseModel):
    ten_god: str
    plain_name: str
    role: Literal["primary", "secondary"]
    text: str
    method: str
    fields: list[str]
    evidence: str


class SajuLearningStyle(BaseModel):
    type: Literal["advance", "deep", "steady"]
    label: str
    text: str


class SajuCareer(BaseModel):
    ten_god: str
    plain_name: str
    role: Literal["primary", "secondary"]
    job_groups: list[str]
    subjects: list[str]
    learning_style: SajuLearningStyle
    evidence_type: str
    source_ref: Optional[str] = None


class SajuHint(BaseModel):
    field: Literal["management_need", "desired_style", "goals"]
    value: str  # 설문 선택값(그대로 저장·전송)
    display_text: Optional[str] = None  # 화면 표시용 순화 문구(규칙표 H-1). 없으면 value를 보여 준다


class SajuProfileResponse(BaseModel):
    child_id: int
    pillars: SajuPillars
    month_undetermined: bool
    year_month_candidates: list[list[str]] = []
    five_elements: Optional[dict[str, int]]
    traits: list[SajuTrait]
    survey_hints: list[SajuHint]
    career: list[SajuCareer] = []  # 진로 참고. 저장된 성향에서 계산(DB 저장 없음)
    career_notice: Optional[str] = None
    message: Optional[str] = None  # 성향을 정하지 못했을 때 안내
    has_detail: bool
    detail_text: Optional[str] = None  # AI 해설(열었을 때만). 화면에 'AI가 작성한 참고용 해설' 표시
    can_unlock_detail: bool = False  # 지금 이 자녀의 AI 해설을 열 수 있는지(후기 수 > 이미 연 자녀 수)
    disclaimer: str
    engine_version: str
    rule_set_version: str


class SajuDetailCreate(BaseModel):
    """AI 해설 열기. Gemini 국외 이전 별도 동의(법률 검토 Q3)가 필수."""
    agree_overseas_transfer: bool

    @field_validator("agree_overseas_transfer")
    @classmethod
    def must_agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("국외 이전에 동의해야 AI 해설을 열 수 있어요.")
        return v


class SajuFeedbackCreate(BaseModel):
    """기질 노트 피드백. 자유 입력은 받지 않는다(개인정보가 섞이지 않게)."""
    target: Literal["note", "detail"] = "note"
    rating: Literal["helpful", "uncomfortable"]
    reasons: list[Literal["expression", "not_fit", "hard_to_understand"]] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def reasons_only_when_uncomfortable(self) -> "SajuFeedbackCreate":
        if self.rating == "helpful":
            self.reasons = []
        self.reasons = sorted(set(self.reasons))
        return self


class SajuCreateResult(BaseModel):
    """needs_time_period=True면 저장하지 않았다. 오전/오후를 물어 time_period를 채워 다시 보낸다."""
    needs_time_period: bool
    profile: Optional[SajuProfileResponse] = None
