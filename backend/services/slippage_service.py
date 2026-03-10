"""
滑点配置服务模块

提供滑点配置的业务逻辑处理，包括滑点比例计算和滑点金额计算
"""
import logging
import re
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from models.slippage_config import SlippageConfig
from schemas.slippage_config import CreateSlippageConfigRequest, UpdateSlippageConfigRequest

# 配置日志
logger = logging.getLogger(__name__)


class SlippageConfigNotFoundError(Exception):
    """滑点配置未找到错误"""
    pass


class SlippageService:
    """
    滑点配置服务类
    
    提供滑点相关的业务逻辑处理，包括：
    - 根据仓位类型和金额计算滑点比例
    - 根据滑点比例和开仓价格计算实际滑点调整值
    - 滑点配置的管理（增删改查）
    """

    def __init__(self):
        """初始化滑点服务"""
        pass

    @staticmethod
    async def get_slippage_ratio(
            db: AsyncSession,
            position_type: int,
            amount: Decimal,
            token_symbol: str = "TAKER",
            symbol: str = ""
    ) -> Decimal:
        """
        根据仓位类型和金额计算滑点比例
        
        Args:
            db: 数据库会话
            position_type: 仓位类型（0=普通仓位, 1=AI预测仓位）
            amount: 持仓金额
            token_symbol: 金额的代币符号，默认 TAKER
            symbol: 市场符号（如 BTC/TAKER、BTCUSDT），默认为空
        
        Returns:
            Decimal: 计算得到的滑点比例（例如 0.001 表示 1/1000）
            当没有匹配的滑点配置时，返回 0
        """
        logger.info(
            f"Calculating slippage ratio: position_type={position_type}, "
            f"amount={amount}, token_symbol={token_symbol}, symbol={symbol}"
        )

        # 查询该类型的所有滑点配置，按档位升序排列
        result = await db.execute(
            select(SlippageConfig).where(
                SlippageConfig.type == position_type,
                SlippageConfig.token_symbol == token_symbol
            ).order_by(SlippageConfig.level.asc())
        )
        all_configs = list(result.scalars().all())

        if not all_configs:
            logger.warning(
                f"No slippage config found for type={position_type}, "
                f"token_symbol={token_symbol}. Using 0 slippage."
            )
            return Decimal("0")

        # 使用正则表达式过滤匹配的配置
        matched_configs = []
        for config in all_configs:
            try:
                if re.match(config.symbol_pattern, symbol):
                    matched_configs.append(config)
            except re.error as e:
                logger.warning(
                    f"Invalid regex pattern in slippage config {config.id}: "
                    f"pattern={config.symbol_pattern}, error={e}"
                )

        if not matched_configs:
            logger.warning(
                f"No slippage config matches symbol={symbol}, "
                f"type={position_type}, token_symbol={token_symbol}. Using 0 slippage."
            )
            return Decimal("0")

        # 优先级选择：优先使用 symbol_pattern 不为默认值的配置
        specific_configs = [
            c for c in matched_configs
            if c.symbol_pattern != "[\s\S]*"
        ]

        # 如果存在具体配置，使用具体配置；否则使用所有匹配的配置
        configs = specific_configs if specific_configs else matched_configs

        logger.info(
            f"Matched {len(matched_configs)} config(s), "
            f"using {len(configs)} config(s) for calculation"
        )

        # 记录使用的配置信息
        for config in configs:
            logger.debug(
                f"Using slippage config: id={config.id}, level={config.level}, "
                f"pattern={config.symbol_pattern}, ratio={config.slippage_ratio}"
            )

        # 查找匹配的档位
        matched_config: Optional[SlippageConfig] = None
        for config in configs:
            if config.max_amount is None:
                # 无上限配置，直接匹配
                matched_config = config
                break

            if config.min_amount <= amount < config.max_amount:
                matched_config = config
                break

        if matched_config is None:
            # 没有找到直接匹配的配置，使用最高档位的配置和额外步进计算
            # 使用最大的档位配置
            matched_config = max(configs, key=lambda c: c.level)

            # 计算额外滑点
            if (matched_config.max_amount is not None and
                    matched_config.additional_step_amount is not None and
                    matched_config.additional_step_ratio is not None):

                # 计算超出最高档位的金额
                exceeded_amount = amount - matched_config.max_amount
                logger.info(
                    f"Exceeded amount calculation: amount={amount}, max_amount={matched_config.max_amount}, "
                    f"exceeded_amount={exceeded_amount}, additional_step_amount={matched_config.additional_step_amount}"
                )

                # 当超过或等于最高档位金额时，触发额外步进计算
                if exceeded_amount >= 0:
                    # 计算需要的额外步进数
                    # 实现左闭右开区间效果：
                    # [150, 250) → 步进数1 → 超出金额0-99
                    # [250, 350) → 步进数2 → 超出金额100-199
                    # [350, 450) → 步进数3 → 超出金额200-299
                    # 使用公式：步进数 = (超出金额 // 步进金额) + 1
                    # 例如：
                    # - 150 → 超出金额0 → 0//100=0 → 0+1=1 ✔️
                    # - 250 → 超出金额100 → 100//100=1 → 1+1=2 ✔️
                    # - 350 → 超出金额200 → 200//100=2 → 2+1=3 ✔️
                    step_count = (exceeded_amount // matched_config.additional_step_amount) + Decimal("1")

                    # 计算总滑点比例
                    additional_slippage = step_count * matched_config.additional_step_ratio
                    total_slippage_ratio = matched_config.slippage_ratio + additional_slippage

                    logger.info(
                        f"Calculated additional slippage: base_ratio={matched_config.slippage_ratio}, "
                        f"exceeded_amount={exceeded_amount}, step_count={step_count}, "
                        f"additional_ratio={additional_slippage}, total_ratio={total_slippage_ratio}, "
                        f"symbol_pattern={matched_config.symbol_pattern}"
                    )

                    return total_slippage_ratio

        # 如果没有额外滑点，直接返回匹配配置的滑点比例
        logger.info(
            f"Found matching slippage config: level={matched_config.level}, "
            f"ratio={matched_config.slippage_ratio}, symbol_pattern={matched_config.symbol_pattern}"
        )

        return matched_config.slippage_ratio

    def calculate_slippage(
            self,
            slippage_ratio: Decimal,
            open_price: Decimal,
            direction: str
    ) -> Decimal:
        """
        根据滑点比例和开仓价格计算实际滑点调整值
        
        Args:
            slippage_ratio: 滑点比例（例如 0.001 表示 1/1000）
            open_price: 原始开仓价格
            direction: 交易方向（LONG=看涨, SHORT=看跌）
        
        Returns:
            Decimal: 计算得到的实际开仓价格（已调整滑点）
        
        Note:
            - LONG方向：开仓价格 = 原始价格 * (1 + 滑点比例)
            - SHORT方向：开仓价格 = 原始价格 * (1 - 滑点比例)
        """
        logger.info(
            f"Calculating slippage adjustment: ratio={slippage_ratio}, "
            f"open_price={open_price}, direction={direction}"
        )

        if direction == "LONG":
            # 看涨方向，开仓价格上浮
            adjusted_price = open_price * (Decimal(1) + slippage_ratio)
        elif direction == "SHORT":
            # 看跌方向，开仓价格下浮
            adjusted_price = open_price * (Decimal(1) - slippage_ratio)
        else:
            # 无效方向，返回原始价格
            logger.warning(f"Invalid direction: {direction}, returning original price")
            return open_price

        logger.info(
            f"Slippage adjustment calculated: original={open_price}, "
            f"adjusted={adjusted_price}, difference={adjusted_price - open_price}"
        )

        return adjusted_price

    async def create_slippage_config(
            self,
            db: AsyncSession,
            request: CreateSlippageConfigRequest
    ) -> SlippageConfig:
        """
        创建滑点配置
        
        Args:
            db: 数据库会话
            request: 创建滑点配置请求
        
        Returns:
            SlippageConfig: 创建的滑点配置
        
        Raises:
            ValueError: 当配置无效时
        """
        logger.info(
            f"Creating slippage config: type={request.type}, level={request.level}, "
            f"min_amount={request.min_amount}, max_amount={request.max_amount}, "
            f"slippage_ratio={request.slippage_ratio}"
        )

        # 验证配置的有效性
        if request.max_amount is not None and request.min_amount >= request.max_amount:
            raise ValueError("min_amount must be less than max_amount")

        # 创建滑点配置
        slippage_config = SlippageConfig(
            type=request.type,
            level=request.level,
            min_amount=request.min_amount,
            max_amount=request.max_amount,
            slippage_ratio=request.slippage_ratio,
            additional_step_amount=request.additional_step_amount,
            additional_step_ratio=request.additional_step_ratio,
            token_symbol=request.token_symbol,
            symbol_pattern=request.symbol_pattern
        )

        # 添加到数据库
        db.add(slippage_config)
        await db.flush()
        await db.refresh(slippage_config)

        logger.info(f"Slippage config created successfully: id={slippage_config.id}")
        return slippage_config

    async def get_slippage_configs(
            self,
            db: AsyncSession,
            type: Optional[int] = None,
            token_symbol: Optional[str] = None,
            page: int = 1,
            limit: int = 20
    ) -> Tuple[List[SlippageConfig], int]:
        """
        获取滑点配置列表
        
        Args:
            db: 数据库会话
            type: 仓位类型（可选）
            token_symbol: 代币符号（可选）
            page: 页码（默认1）
            limit: 每页记录数（默认20）
        
        Returns:
            Tuple[List[SlippageConfig], int]: 滑点配置列表和总记录数
        """
        logger.info(
            f"Getting slippage configs: type={type}, token_symbol={token_symbol}, "
            f"page={page}, limit={limit}"
        )

        # 构建查询
        query = select(SlippageConfig)

        # 添加过滤条件
        if type is not None:
            query = query.where(SlippageConfig.type == type)

        if token_symbol is not None:
            query = query.where(SlippageConfig.token_symbol == token_symbol)

        # 计算总记录数
        # 直接从原始查询中获取总记录数，而不是使用子查询，避免笛卡尔积
        total_query = select(func.count(SlippageConfig.id))

        # 应用相同的过滤条件
        if type is not None:
            total_query = total_query.where(SlippageConfig.type == type)
        if token_symbol is not None:
            total_query = total_query.where(SlippageConfig.token_symbol == token_symbol)

        total_result = await db.execute(total_query)
        total = total_result.scalar_one()

        # 添加分页
        offset = (page - 1) * limit
        query = query.order_by(SlippageConfig.type.asc(), SlippageConfig.level.asc())
        query = query.offset(offset).limit(limit)

        # 执行查询
        result = await db.execute(query)
        slippage_configs = list(result.scalars().all())

        logger.info(f"Found {len(slippage_configs)} slippage configs out of {total} total")
        return slippage_configs, total

    async def get_slippage_config(
            self,
            db: AsyncSession,
            slippage_config_id: int
    ) -> SlippageConfig:
        """
        获取单个滑点配置
        
        Args:
            db: 数据库会话
            slippage_config_id: 滑点配置ID
        
        Returns:
            SlippageConfig: 滑点配置
        
        Raises:
            SlippageConfigNotFoundError: 当滑点配置不存在时
        """
        logger.info(f"Getting slippage config: id={slippage_config_id}")

        # 执行查询
        result = await db.execute(
            select(SlippageConfig).where(SlippageConfig.id == slippage_config_id)
        )
        slippage_config = result.scalar_one_or_none()

        if slippage_config is None:
            logger.warning(f"Slippage config not found: id={slippage_config_id}")
            raise SlippageConfigNotFoundError(f"Slippage config with id {slippage_config_id} not found")

        logger.info(f"Found slippage config: id={slippage_config.id}")
        return slippage_config

    async def update_slippage_config(
            self,
            db: AsyncSession,
            slippage_config_id: int,
            request: UpdateSlippageConfigRequest
    ) -> SlippageConfig:
        """
        更新滑点配置
        
        Args:
            db: 数据库会话
            slippage_config_id: 滑点配置ID
            request: 更新滑点配置请求
        
        Returns:
            SlippageConfig: 更新后的滑点配置
        
        Raises:
            SlippageConfigNotFoundError: 当滑点配置不存在时
            ValueError: 当配置无效时
        """
        logger.info(
            f"Updating slippage config: id={slippage_config_id}, type={request.type}, "
            f"level={request.level}, min_amount={request.min_amount}, "
            f"max_amount={request.max_amount}, slippage_ratio={request.slippage_ratio}"
        )

        # 获取滑点配置
        slippage_config = await self.get_slippage_config(db, slippage_config_id)

        # 验证配置的有效性
        if request.max_amount is not None and request.min_amount >= request.max_amount:
            raise ValueError("min_amount must be less than max_amount")

        # 更新配置
        slippage_config.type = request.type
        slippage_config.level = request.level
        slippage_config.min_amount = request.min_amount
        slippage_config.max_amount = request.max_amount
        slippage_config.slippage_ratio = request.slippage_ratio
        slippage_config.additional_step_amount = request.additional_step_amount
        slippage_config.additional_step_ratio = request.additional_step_ratio
        slippage_config.token_symbol = request.token_symbol
        slippage_config.symbol_pattern = request.symbol_pattern

        # 刷新和提交
        await db.flush()
        await db.refresh(slippage_config)

        logger.info(f"Slippage config updated successfully: id={slippage_config.id}")
        return slippage_config

    async def delete_slippage_config(
            self,
            db: AsyncSession,
            slippage_config_id: int
    ) -> SlippageConfig:
        """
        删除滑点配置
        
        Args:
            db: 数据库会话
            slippage_config_id: 滑点配置ID
        
        Returns:
            SlippageConfig: 删除的滑点配置
        
        Raises:
            SlippageConfigNotFoundError: 当滑点配置不存在时
        """
        logger.info(f"Deleting slippage config: id={slippage_config_id}")

        # 获取滑点配置
        slippage_config = await self.get_slippage_config(db, slippage_config_id)

        # 删除配置
        await db.delete(slippage_config)

        logger.info(f"Slippage config deleted successfully: id={slippage_config.id}")
        return slippage_config


# 创建全局服务实例
slippage_service = SlippageService()
