"""
AI预测配置初始化脚本

向ai_prediction_configs表中插入初始配置数据
"""
import asyncio
import logging
import sys
import os

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from models.ai_prediction_config import AIPredictionConfig

logger = logging.getLogger(__name__)


async def seed_ai_prediction_configs():
    """
    初始化AI预测配置数据
    
    向ai_prediction_configs表中插入初始配置数据，包括：
    1. AI预测特权价格
    2. 每日购买上限
    """
    async with AsyncSessionLocal() as session:
        try:
            # 初始配置数据
            initial_configs = [
                {
                    "config_key": "privilege_price",
                    "config_value": {"amount": 18, "token_symbol": "TAKER"}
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
                result = await session.execute(
                    AIPredictionConfig.__table__.select()
                    .where(AIPredictionConfig.config_key == config_data["config_key"])
                )
                existing_config = result.fetchone()
                
                if existing_config:
                    # 更新现有配置
                    await session.execute(
                        AIPredictionConfig.__table__.update()
                        .where(AIPredictionConfig.config_key == config_data["config_key"])
                        .values(config_value=config_data["config_value"])
                    )
                    logger.info(f"更新AI预测配置: {config_data['config_key']}")
                else:
                    # 插入新配置
                    new_config = AIPredictionConfig(
                        config_key=config_data["config_key"],
                        config_value=config_data["config_value"]
                    )
                    session.add(new_config)
                    logger.info(f"插入AI预测配置: {config_data['config_key']}")
            
            # 提交事务
            await session.commit()
            logger.info("AI预测配置初始化完成")
        except Exception as e:
            await session.rollback()
            logger.error(f"AI预测配置初始化失败: {str(e)}")
            raise
        finally:
            await session.close()


if __name__ == "__main__":
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    # 运行初始化脚本
    asyncio.run(seed_ai_prediction_configs())
