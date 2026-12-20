"""child_saju_profile — 자녀 사주 성향 노트.

원본 생년월일시는 저장하지 않고 계산 결과(네 기둥, 성향, 설문 힌트)만 저장한다.
네 기둥으로 생년월일을 역산할 수 있어 테이블 전체를 개인정보로 취급한다.
설계: docs/SAJU_DESIGN_v0.2.md 4장. 모델: app/models/service_models.py ChildSajuProfile.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-20
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 개발 DB에서 앱(create_all)이 먼저 테이블을 만든 경우 건너뛴다(0005~0007과 같은 방식)
    if sa.inspect(op.get_bind()).has_table("child_saju_profile"):
        return
    op.create_table(
        "child_saju_profile",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("child_id", sa.Integer(), sa.ForeignKey("user_children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("year_pillar", sa.String(2), nullable=True),
        sa.Column("month_pillar", sa.String(2), nullable=True),
        sa.Column("day_pillar", sa.String(2), nullable=False),
        sa.Column("hour_pillar", sa.String(2), nullable=True),
        sa.Column("year_month_candidates", JSONB, nullable=True),
        sa.Column("five_elements", JSONB, nullable=True),
        sa.Column("ten_gods_summary", JSONB, nullable=True),
        sa.Column("trait_candidates", JSONB, nullable=False),
        sa.Column("survey_hints", JSONB, nullable=False),
        sa.Column("detail_text", sa.Text(), nullable=True),
        sa.Column("detail_generated_at", sa.DateTime(), nullable=True),
        sa.Column("engine_version", sa.String(40), nullable=False),
        sa.Column("rule_set_version", sa.String(40), nullable=False),
        sa.Column("consent_version", sa.String(40), nullable=False),
        sa.Column("consent_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_child_saju_profile_child_id", "child_saju_profile", ["child_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_child_saju_profile_child_id", table_name="child_saju_profile")
    op.drop_table("child_saju_profile")
