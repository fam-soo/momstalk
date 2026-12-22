"""기질 노트 AI 해설: 국외 이전 별도 동의 기록 + 해금 사용 횟수.

- child_saju_profile.detail_consent_version·detail_consent_at: 해설을 열 때 받은 Gemini 국외 이전 동의(법률 검토 Q3).
  기존 행은 해설을 연 적이 없으므로 NULL.
- users.saju_detail_unlocks: 해금에 쓴 횟수. 노트 행 밖에 둬야 노트 삭제·재등록으로 횟수가 초기화되지 않는다. 기존 행 0.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-22
"""
from alembic import op
import sqlalchemy as sa

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("child_saju_profile")}
    if "detail_consent_version" not in cols:
        op.add_column("child_saju_profile", sa.Column("detail_consent_version", sa.String(40), nullable=True))
    if "detail_consent_at" not in cols:
        op.add_column("child_saju_profile", sa.Column("detail_consent_at", sa.DateTime(), nullable=True))
    user_cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "saju_detail_unlocks" not in user_cols:
        op.add_column("users", sa.Column("saju_detail_unlocks", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("users", "saju_detail_unlocks")
    op.drop_column("child_saju_profile", "detail_consent_at")
    op.drop_column("child_saju_profile", "detail_consent_version")
