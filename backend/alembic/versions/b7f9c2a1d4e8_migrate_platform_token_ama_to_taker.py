"""migrate_platform_token_ama_to_taker

Revision ID: b7f9c2a1d4e8
Revises: l1234567890a
Create Date: 2026-02-28 16:55:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7f9c2a1d4e8"
down_revision: Union[str, Sequence[str], None] = "l1234567890a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_TOKEN = "AMA"
NEW_TOKEN = "TAKER"


def _update_token_symbol_columns(old_token: str, new_token: str) -> None:
    """批量更新所有包含 token_symbol 列的表。"""
    conn = op.get_bind()
    tables = conn.execute(
        sa.text(
            """
            SELECT table_schema, table_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND column_name = 'token_symbol'
            ORDER BY table_name
            """
        )
    ).fetchall()

    for row in tables:
        table_schema = row.table_schema
        table_name = row.table_name
        sql = sa.text(
            f'UPDATE "{table_schema}"."{table_name}" '
            "SET token_symbol = :new_token "
            "WHERE token_symbol = :old_token"
        )
        result = conn.execute(sql, {"old_token": old_token, "new_token": new_token})
        print(
            f"[AMA->TAKER] token_symbol update: {table_schema}.{table_name}, "
            f"affected={result.rowcount}"
        )


def _update_symbol_columns(old_token: str, new_token: str) -> None:
    """批量更新所有 symbol 列中的 /AMA -> /TAKER。"""
    conn = op.get_bind()
    tables = conn.execute(
        sa.text(
            """
            SELECT table_schema, table_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND column_name = 'symbol'
              AND data_type IN ('character varying', 'character', 'text')
            ORDER BY table_name
            """
        )
    ).fetchall()

    old_suffix = f"/{old_token}"
    new_suffix = f"/{new_token}"
    for row in tables:
        table_schema = row.table_schema
        table_name = row.table_name
        sql = sa.text(
            f'UPDATE "{table_schema}"."{table_name}" '
            "SET symbol = REPLACE(symbol, :old_suffix, :new_suffix) "
            "WHERE symbol LIKE :pattern"
        )
        result = conn.execute(
            sql,
            {
                "old_suffix": old_suffix,
                "new_suffix": new_suffix,
                "pattern": f"%{old_suffix}",
            },
        )
        print(
            f"[AMA->TAKER] symbol suffix update: {table_schema}.{table_name}, "
            f"affected={result.rowcount}"
        )


def _update_ai_prediction_configs(old_token: str, new_token: str) -> None:
    """更新 ai_prediction_configs.privilege_price.token_symbol。"""
    conn = op.get_bind()
    result = conn.execute(
        sa.text(
            """
            UPDATE ai_prediction_configs
            SET config_value = jsonb_set(
                config_value::jsonb,
                '{token_symbol}',
                to_jsonb(CAST(:new_token AS text))
            )::json
            WHERE config_key = 'privilege_price'
              AND COALESCE(config_value->>'token_symbol', '') = :old_token
            """
        ),
        {"old_token": old_token, "new_token": new_token},
    )
    print(
        "[AMA->TAKER] ai_prediction_configs privilege_price token_symbol "
        f"affected={result.rowcount}"
    )


def _update_insurance_balance_tiers(old_token: str, new_token: str) -> None:
    """更新 data_dictionary.INSURANCE_BALANCE_TIERS.currency。"""
    conn = op.get_bind()
    result = conn.execute(
        sa.text(
            """
            UPDATE data_dictionary
            SET value = jsonb_set(
                value::jsonb,
                '{currency}',
                to_jsonb(CAST(:new_token AS text))
            )::text
            WHERE name = 'INSURANCE_BALANCE_TIERS'
              AND COALESCE((value::jsonb->>'currency'), '') = :old_token
            """
        ),
        {"old_token": old_token, "new_token": new_token},
    )
    print(
        "[AMA->TAKER] data_dictionary INSURANCE_BALANCE_TIERS currency "
        f"affected={result.rowcount}"
    )


def _alter_positions_default(new_token: str) -> None:
    """修改 positions.token_symbol 的默认值。"""
    op.alter_column(
        "positions",
        "token_symbol",
        existing_type=sa.VARCHAR(length=10),
        server_default=new_token,
        existing_nullable=False,
    )
    print(f"[AMA->TAKER] positions.token_symbol server_default -> {new_token}")


def upgrade() -> None:
    """Upgrade schema."""
    print("[AMA->TAKER] migration start")
    _update_token_symbol_columns(OLD_TOKEN, NEW_TOKEN)
    _update_symbol_columns(OLD_TOKEN, NEW_TOKEN)
    _update_ai_prediction_configs(OLD_TOKEN, NEW_TOKEN)
    _update_insurance_balance_tiers(OLD_TOKEN, NEW_TOKEN)
    _alter_positions_default(NEW_TOKEN)
    print("[AMA->TAKER] migration done")


def downgrade() -> None:
    """Downgrade schema."""
    print("[TAKER->AMA] migration start")
    _update_token_symbol_columns(NEW_TOKEN, OLD_TOKEN)
    _update_symbol_columns(NEW_TOKEN, OLD_TOKEN)
    _update_ai_prediction_configs(NEW_TOKEN, OLD_TOKEN)
    _update_insurance_balance_tiers(NEW_TOKEN, OLD_TOKEN)
    _alter_positions_default(OLD_TOKEN)
    print("[TAKER->AMA] migration done")
