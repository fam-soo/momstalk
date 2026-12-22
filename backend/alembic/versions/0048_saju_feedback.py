"""saju_feedback — 기질 노트 피드백(도움됐어요/불편해요 + 선택 사유).

계정·자녀·노트와 연결하지 않는다(user_id·child_id 없음) — 동의 철회·탈퇴 뒤에도 개인과 이어지지 않게.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-22
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "saju_feedback" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "saju_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("target", sa.String(10), nullable=False),
        sa.Column("rating", sa.String(20), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=True),
        sa.Column("trait_keys", postgresql.JSONB(), nullable=True),
        sa.Column("rule_set_version", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("saju_feedback")
