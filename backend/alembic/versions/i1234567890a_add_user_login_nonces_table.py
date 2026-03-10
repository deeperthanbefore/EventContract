"""add_user_login_nonces_table

Revision ID: i1234567890a
Revises: h1234567890a
Create Date: 2026-02-27 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "i1234567890a"
down_revision: Union[str, Sequence[str], None] = "h1234567890a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_login_nonces",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.Column("wallet_address", sa.String(length=42), nullable=False, comment="钱包地址（小写）"),
        sa.Column("nonce", sa.String(length=64), nullable=False, comment="登录挑战 nonce"),
        sa.Column("message", sa.String(length=500), nullable=False, comment="用于签名的完整消息"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, comment="挑战过期时间"),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True, comment="挑战消费时间（为空表示未消费）"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_login_nonces_wallet_address"), "user_login_nonces", ["wallet_address"], unique=True)
    op.create_index(op.f("ix_user_login_nonces_nonce"), "user_login_nonces", ["nonce"], unique=True)
    op.create_index(op.f("ix_user_login_nonces_expires_at"), "user_login_nonces", ["expires_at"], unique=False)
    op.create_index(op.f("ix_user_login_nonces_used_at"), "user_login_nonces", ["used_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_login_nonces_used_at"), table_name="user_login_nonces")
    op.drop_index(op.f("ix_user_login_nonces_expires_at"), table_name="user_login_nonces")
    op.drop_index(op.f("ix_user_login_nonces_nonce"), table_name="user_login_nonces")
    op.drop_index(op.f("ix_user_login_nonces_wallet_address"), table_name="user_login_nonces")
    op.drop_table("user_login_nonces")

