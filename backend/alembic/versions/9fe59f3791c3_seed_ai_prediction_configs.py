"""seed_ai_prediction_configs

Revision ID: 9fe59f3791c3
Revises: e995d205243f
Create Date: 2025-12-11 03:41:23.757486

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9fe59f3791c3'
down_revision: Union[str, Sequence[str], None] = 'e995d205243f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 初始化AI预测配置数据
    seed_ai_prediction_configs()


def downgrade() -> None:
    """Downgrade schema."""
    pass


def seed_ai_prediction_configs():
    """
    初始化AI预测配置数据
    
    向ai_prediction_configs表中插入初始配置数据，包括：
    1. AI预测特权价格
    2. 每日购买上限
    3. 特权包含的预测次数
    4. 免费AI预测启动时间
    5. 免费AI预测每次释放的次数
    6. 免费AI预测间隔
    """
    # 获取表对象
    ai_prediction_configs = sa.table(
        'ai_prediction_configs',
        sa.column('id', sa.Integer),
        sa.column('config_key', sa.String),
        sa.column('config_value', sa.JSON),
        sa.column('created_at', sa.DateTime),
        sa.column('updated_at', sa.DateTime)
    )
    
    try:
        # 初始配置数据
        initial_configs = [
            {
                "config_key": "privilege_price",
                "config_value": {"amount": 18, "token_symbol": "AXI"}
            },
            {
                "config_key": "daily_purchase_limit",
                "config_value": 1
            },
            {
                "config_key": "privilege_prediction_count",
                "config_value": 30
            },
            {
                "config_key": "free_ai_prediction_launch_time",
                "config_value": ["04:30:00", "11:30:00"]
            },
            {
                "config_key": "free_ai_prediction_count_per_release",
                "config_value": 15
            },
            {
                "config_key": "free_ai_prediction_interval",
                "config_value": 120
            }
        ]
        
        # 遍历初始配置，插入或更新数据
        for config_data in initial_configs:
            # 检查配置是否已存在
            result = op.get_bind().execute(
                sa.select(ai_prediction_configs.c.id)
                .where(ai_prediction_configs.c.config_key == config_data["config_key"])
            )
            existing_config = result.fetchone()
            
            if existing_config:
                # 更新现有配置
                op.get_bind().execute(
                    sa.update(ai_prediction_configs)
                    .where(ai_prediction_configs.c.config_key == config_data["config_key"])
                    .values(config_value=config_data["config_value"])
                )
                print(f"更新AI预测配置: {config_data['config_key']}")
            else:
                # 插入新配置
                op.get_bind().execute(
                    sa.insert(ai_prediction_configs)
                    .values(
                        config_key=config_data["config_key"],
                        config_value=config_data["config_value"]
                    )
                )
                print(f"插入AI预测配置: {config_data['config_key']}")
        
        print("AI预测配置初始化完成")
    except Exception as e:
        print(f"AI预测配置初始化失败: {str(e)}")
        raise
