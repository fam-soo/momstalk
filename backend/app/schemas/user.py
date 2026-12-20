from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class ChildProfile(BaseModel):
    id: int
    school_code: Optional[str] = None
    school_name: Optional[str] = None
    grade: Optional[int] = None
    class_num: Optional[int] = None
    school_type: Optional[str] = None
    region: Optional[str] = None
    expected_entry_year: Optional[int] = None
    # 학원 추천용 — 가입 시엔 선택 입력, 학원 검색 시 필수로 요구됨(프론트에서 게이팅)
    learning_goals: Optional[list[str]] = None
    nickname: Optional[str] = None
    is_verified: bool = True  # false = 사주 탭에서 만든 미인증 자녀

    model_config = {"from_attributes": True}


class LearningGoalsUpdate(BaseModel):
    learning_goals: list[str]

    @field_validator("learning_goals")
    @classmethod
    def check_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("학습 목표를 1개 이상 선택해주세요.")
        return v


class UserProfile(BaseModel):
    id: int
    nickname: Optional[str] = None
    region: Optional[str] = None
    school_name: Optional[str] = None
    grade: Optional[int] = None
    school_type: Optional[str] = None
    manner_score: int
    temperature: float = 36.5
    member_grade: str = "lurker"
    auth_pending: bool = False
    is_admin: bool = False
    is_trusted: bool = False
    admin_username: Optional[str] = None
    reject_reason: Optional[str] = None
    needs_school_verification: bool = False   # 미취학 자녀가 입학 예정연도를 넘겼을 때 True
    profile_updated_at: Optional[datetime] = None
    created_at: datetime
    children: list[ChildProfile] = []
    active_child_id: Optional[int] = None
    academy_review_count: int = 0
    learning_goals: Optional[list[str]] = None
    saju_enabled: bool = False  # 사주 성향 노트 노출 여부(전체 공개 또는 베타 계정)

    model_config = {"from_attributes": True}


class UpdateNicknameRequest(BaseModel):
    nickname: str

    def model_post_init(self, __context) -> None:
        if len(self.nickname) < 2 or len(self.nickname) > 20:
            raise ValueError("닉네임은 2~20자 사이여야 합니다.")


class UpdateProfileRequest(BaseModel):
    region: str
    school_code: Optional[str] = None
    school_name: Optional[str] = None
    grade: Optional[int] = None
    school_type: str

    @field_validator("grade")
    @classmethod
    def check_grade(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not (1 <= v <= 6):
            raise ValueError("학년은 1~6 사이여야 합니다.")
        return v

    @field_validator("school_type")
    @classmethod
    def check_school_type(cls, v: str) -> str:
        if v not in ("elementary", "middle", "high", "preschool"):
            raise ValueError("school_type은 elementary / middle / high / preschool 중 하나여야 합니다.")
        return v

    def model_post_init(self, __context) -> None:
        if self.school_type != "preschool" and not (self.school_code and self.school_name and self.grade):
            raise ValueError("school_code/school_name/grade는 preschool이 아니면 필수입니다.")


class UnverifiedChildCreate(BaseModel):
    """사주 탭에서 만드는 미인증 자녀. 별칭만 필수이고 생년월일 등은 사주 API로 따로 받는다.
    school_type·grade는 앱이 생년월일로 추정해 보내는 선택값."""
    nickname: str
    school_type: Optional[str] = None
    grade: Optional[int] = None
    region: Optional[str] = Field(default=None, max_length=20)

    @field_validator("nickname")
    @classmethod
    def check_nickname(cls, v: str) -> str:
        v = v.strip()
        if not (1 <= len(v) <= 10):
            raise ValueError("별칭은 1~10자여야 합니다.")
        from app.core.profanity import contains_profanity
        if contains_profanity(v):
            raise ValueError("별칭에 사용할 수 없는 단어가 포함되어 있습니다.")
        return v

    @field_validator("school_type")
    @classmethod
    def check_school_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if v not in ("preschool", "elementary", "middle", "high"):
            raise ValueError("school_type은 preschool / elementary / middle / high 중 하나여야 합니다.")
        return v

    @model_validator(mode="after")
    def check_grade(self):
        if self.school_type is None:
            if self.grade is not None:
                raise ValueError("school_type 없이 학년만 보낼 수 없습니다.")
            return self
        limits = {"preschool": None, "elementary": 6, "middle": 3, "high": 3}
        mx = limits[self.school_type]
        if mx is None:
            if self.grade is not None:
                raise ValueError("미취학은 학년을 보내지 않습니다.")
        elif self.grade is None or not (1 <= self.grade <= mx):
            raise ValueError(f"학년은 1~{mx} 사이여야 합니다.")
        return self


class AddChildRequest(BaseModel):
    school_code: Optional[str] = None
    school_name: Optional[str] = None
    grade: Optional[int] = None
    class_num: Optional[int] = None
    school_type: str
    region: Optional[str] = None
    expected_entry_year: Optional[int] = None

    @field_validator("grade")
    @classmethod
    def check_grade(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not (1 <= v <= 6):
            raise ValueError("학년은 1~6 사이여야 합니다.")
        return v

    @field_validator("school_type")
    @classmethod
    def check_school_type(cls, v: str) -> str:
        if v not in ("elementary", "middle", "high", "preschool"):
            raise ValueError("school_type은 elementary / middle / high / preschool 중 하나여야 합니다.")
        return v

    def model_post_init(self, __context) -> None:
        if self.school_type != "preschool" and not (self.school_code and self.school_name and self.grade):
            raise ValueError("school_code/school_name/grade는 preschool이 아니면 필수입니다.")
