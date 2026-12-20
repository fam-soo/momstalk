"""user_children.is_verified·nickname — 미인증 자녀(사주 성향 노트 전용).

카카오 로그인 직후 사주 탭에서 학교 인증 없이 자녀를 등록할 수 있게 한다.
기존 행은 모두 인증된 자녀이므로 true로 백필한다(server_default).

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-21
"""
from alembic import op
import sqlalchemy as sa

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("user_children")}
    if "is_verified" not in cols:
        op.add_column(
            "user_children",
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if "nickname" not in cols:
        op.add_column("user_children", sa.Column("nickname", sa.String(10), nullable=True))


def downgrade() -> None:
    op.drop_column("user_children", "nickname")
    op.drop_column("user_children", "is_verified")
