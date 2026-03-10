"""
滑点配置初始化脚本

向数据库中添加默认的滑点配置数据
"""
import asyncio
import logging
import sys
from decimal import Decimal
from pathlib import Path

# 将项目根目录添加到 Python 路径
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession

from database import async_engine
from models.slippage_config import SlippageConfig

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def seed_slippage_configs():
    """
    向数据库中添加默认的滑点配置数据
    """
    logger.info("Starting to seed slippage configs...")
    
    # 创建异步数据库会话
    async with async_engine.begin() as conn:
        async with AsyncSession(bind=conn) as db:
            # 检查是否已存在滑点配置
            result = await db.execute(
                SlippageConfig.__table__.select().limit(1)
            )
            if result.scalar_one_or_none() is not None:
                logger.info("Slippage configs already exist, skipping seed...")
                return
            
            # 定义默认滑点配置
            default_configs = [
                # type=0, level=0: 金额范围(0,50), 滑点比例 1/1000
                {
                    "type": 0,
                    "level": 0,
                    "min_amount": Decimal(0),
                    "max_amount": Decimal(50),
                    "slippage_ratio": Decimal("0.001"),
                    "additional_step_amount": None,
                    "additional_step_ratio": None,
                    "token_symbol": "TAKER"
                },
                # type=0, level=1: 金额范围[50,100), 滑点比例 2/1000
                {
                    "type": 0,
                    "level": 1,
                    "min_amount": Decimal(50),
                    "max_amount": Decimal(100),
                    "slippage_ratio": Decimal("0.002"),
                    "additional_step_amount": None,
                    "additional_step_ratio": None,
                    "token_symbol": "TAKER"
                },
                # type=0, level=2: 金额范围[100,150), 滑点比例 4/1000, 额外档位步进金额100，步进比例1/1000
                {
                    "type": 0,
                    "level": 2,
                    "min_amount": Decimal(100),
                    "max_amount": Decimal(150),
                    "slippage_ratio": Decimal("0.004"),
                    "additional_step_amount": Decimal(100),
                    "additional_step_ratio": Decimal("0.001"),
                    "token_symbol": "TAKER"
                },
                # type=1, level=0: 金额范围[0,50), 滑点比例 1/1000
                {
                    "type": 1,
                    "level": 0,
                    "min_amount": Decimal(0),
                    "max_amount": Decimal(50),
                    "slippage_ratio": Decimal("0.001"),
                    "additional_step_amount": None,
                    "additional_step_ratio": None,
                    "token_symbol": "TAKER"
                },
                # type=1, level=1: 金额范围[50,100), 滑点比例 3/1000
                {
                    "type": 1,
                    "level": 1,
                    "min_amount": Decimal(50),
                    "max_amount": Decimal(100),
                    "slippage_ratio": Decimal("0.003"),
                    "additional_step_amount": Decimal(100),
                    "additional_step_ratio": Decimal("0.001"),
                    "token_symbol": "TAKER"
                }
            ]
            
            # 批量插入配置
            for config_data in default_configs:
                config = SlippageConfig(**config_data)
                db.add(config)
            
            # 提交事务
            await db.commit()
            logger.info(f"Successfully seeded {len(default_configs)} slippage configs")


if __name__ == "__main__":
    # 运行异步函数
    asyncio.run(seed_slippage_configs())
