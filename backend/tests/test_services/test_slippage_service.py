"""
滑点服务测试模块

测试滑点服务的各种功能和场景
"""
import asyncio
import logging
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.slippage_service import (
    SlippageService,
    SlippageConfigNotFoundError
)
from models.slippage_config import SlippageConfig

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@pytest.fixture
def db_session():
    """
    创建模拟的数据库会话
    """
    session = AsyncMock(spec=AsyncSession)
    yield session


@pytest.fixture
def slippage_service():
    """
    创建滑点服务实例
    """
    return SlippageService()


@pytest.mark.asyncio
async def test_get_slippage_ratio_level_0(slippage_service, db_session):
    """
    测试金额在 0-50 之间，应该返回 0.001 的滑点比例
    """
    # 模拟数据库查询结果
    mock_config = MagicMock(spec=SlippageConfig)
    mock_config.type = 0
    mock_config.level = 0
    mock_config.min_amount = Decimal(0)
    mock_config.max_amount = Decimal(50)
    mock_config.slippage_ratio = Decimal("0.001")
    mock_config.additional_step_amount = None
    mock_config.additional_step_ratio = None
    mock_config.token_symbol = "TAKER"
    mock_config.symbol_pattern = "[\s\S]*"
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_config]
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试金额在 0-50 之间
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(25),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.001")
    db_session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_slippage_ratio_level_1(slippage_service, db_session):
    """
    测试金额在 50-100 之间，应该返回 0.003 的滑点比例
    """
    # 模拟数据库查询结果
    mock_configs = [
        MagicMock(spec=SlippageConfig),
        MagicMock(spec=SlippageConfig)
    ]
    
    # level 0
    mock_configs[0].type = 0
    mock_configs[0].level = 0
    mock_configs[0].min_amount = Decimal(0)
    mock_configs[0].max_amount = Decimal(50)
    mock_configs[0].slippage_ratio = Decimal("0.001")
    mock_configs[0].additional_step_amount = None
    mock_configs[0].additional_step_ratio = None
    mock_configs[0].token_symbol = "TAKER"
    mock_configs[0].symbol_pattern = "[\s\S]*"
    
    # level 1
    mock_configs[1].type = 0
    mock_configs[1].level = 1
    mock_configs[1].min_amount = Decimal(50)
    mock_configs[1].max_amount = Decimal(100)
    mock_configs[1].slippage_ratio = Decimal("0.003")
    mock_configs[1].additional_step_amount = Decimal(100)
    mock_configs[1].additional_step_ratio = Decimal("0.001")
    mock_configs[1].token_symbol = "TAKER"
    mock_configs[1].symbol_pattern = "[\s\S]*"
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = mock_configs
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试金额在 50-100 之间
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(75),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.003")
    db_session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_slippage_ratio_additional_step(slippage_service, db_session):
    """
    测试金额超过 100，应该根据额外步进计算滑点比例
    """
    # 模拟数据库查询结果
    mock_configs = [
        MagicMock(spec=SlippageConfig),
        MagicMock(spec=SlippageConfig)
    ]
    
    # level 0
    mock_configs[0].type = 0
    mock_configs[0].level = 0
    mock_configs[0].min_amount = Decimal(0)
    mock_configs[0].max_amount = Decimal(50)
    mock_configs[0].slippage_ratio = Decimal("0.001")
    mock_configs[0].additional_step_amount = None
    mock_configs[0].additional_step_ratio = None
    mock_configs[0].token_symbol = "TAKER"
    mock_configs[0].symbol_pattern = "[\s\S]*"
    
    # level 1
    mock_configs[1].type = 0
    mock_configs[1].level = 1
    mock_configs[1].min_amount = Decimal(50)
    mock_configs[1].max_amount = Decimal(100)
    mock_configs[1].slippage_ratio = Decimal("0.003")
    mock_configs[1].additional_step_amount = Decimal(100)
    mock_configs[1].additional_step_ratio = Decimal("0.001")
    mock_configs[1].token_symbol = "TAKER"
    mock_configs[1].symbol_pattern = "[\s\S]*"
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = mock_configs
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试金额在 100-200 之间，应该返回 0.003 + 0.001 = 0.004
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(150),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.004")
    
    # 测试金额在 200-300 之间，应该返回 0.003 + 0.001*2 = 0.005
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(250),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.005")
    
    db_session.execute.assert_called()


@pytest.mark.asyncio
async def test_get_slippage_ratio_config_not_found(slippage_service, db_session):
    """
    测试未找到匹配的滑点配置，应该返回0滑点
    """
    # 模拟数据库查询结果为空
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试应该返回0滑点
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=999,
        amount=Decimal(50),
        token_symbol="TAKER"
    )
    
    # 验证返回0滑点
    assert slippage_ratio == Decimal("0")
    
    db_session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_calculate_slippage_long(slippage_service):
    """
    测试 LONG 方向的滑点调整
    """
    # 原始价格 10000，滑点比例 0.001，LONG 方向
    # 调整后价格应该是 10000 * (1 + 0.001) = 10010
    adjusted_price = slippage_service.calculate_slippage(
        slippage_ratio=Decimal("0.001"),
        open_price=Decimal(10000),
        direction="LONG"
    )
    
    assert adjusted_price == Decimal(10010)


@pytest.mark.asyncio
async def test_calculate_slippage_short(slippage_service):
    """
    测试 SHORT 方向的滑点调整
    """
    # 原始价格 10000，滑点比例 0.001，SHORT 方向
    # 调整后价格应该是 10000 * (1 - 0.001) = 9990
    adjusted_price = slippage_service.calculate_slippage(
        slippage_ratio=Decimal("0.001"),
        open_price=Decimal(10000),
        direction="SHORT"
    )
    
    assert adjusted_price == Decimal(9990)


@pytest.mark.asyncio
async def test_calculate_slippage_different_ratio(slippage_service):
    """
    测试不同的滑点比例
    """
    # 原始价格 10000，滑点比例 0.003，LONG 方向
    # 调整后价格应该是 10000 * (1 + 0.003) = 10030
    adjusted_price = slippage_service.calculate_slippage(
        slippage_ratio=Decimal("0.003"),
        open_price=Decimal(10000),
        direction="LONG"
    )
    
    assert adjusted_price == Decimal(10030)
    
    # 原始价格 10000，滑点比例 0.005，SHORT 方向
    # 调整后价格应该是 10000 * (1 - 0.005) = 9950
    adjusted_price = slippage_service.calculate_slippage(
        slippage_ratio=Decimal("0.005"),
        open_price=Decimal(10000),
        direction="SHORT"
    )
    
    assert adjusted_price == Decimal(9950)


@pytest.mark.asyncio
async def test_calculate_slippage_invalid_direction(slippage_service):
    """
    测试无效的交易方向，应该返回原始价格
    """
    # 原始价格 10000，滑点比例 0.001，无效方向
    # 应该返回原始价格 10000
    adjusted_price = slippage_service.calculate_slippage(
        slippage_ratio=Decimal("0.001"),
        open_price=Decimal(10000),
        direction="INVALID"
    )
    
    assert adjusted_price == Decimal(10000)


@pytest.mark.asyncio
async def test_get_slippage_ratio_with_no_max_amount(slippage_service, db_session):
    """
    测试无上限配置，直接匹配
    """
    # 模拟数据库查询结果，无上限配置
    mock_config = MagicMock(spec=SlippageConfig)
    mock_config.type = 0
    mock_config.level = 0
    mock_config.min_amount = Decimal(0)
    mock_config.max_amount = None
    mock_config.slippage_ratio = Decimal("0.002")
    mock_config.additional_step_amount = None
    mock_config.additional_step_ratio = None
    mock_config.token_symbol = "TAKER"
    mock_config.symbol_pattern = "[\s\S]*"
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_config]
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试金额超过 100，应该返回 0.002
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(200),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.002")
    db_session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_slippage_ratio_additional_step_with_real_object(slippage_service, db_session):
    """
    测试金额超过 max_amount，使用真实的 SlippageConfig 对象而非 MagicMock
    这个测试专门用于捕获属性名不匹配的错误
    """
    # 使用真实的 SlippageConfig 对象而不是 MagicMock
    # 这样可以确保属性名不匹配时会抛出 AttributeError
    mock_configs = [
        SlippageConfig(
            id=1,
            type=0,
            level=0,
            min_amount=Decimal(0),
            max_amount=Decimal(50),
            slippage_ratio=Decimal("0.001"),
            additional_step_amount=None,
            additional_step_ratio=None,
            token_symbol="TAKER",
            symbol_pattern="[\s\S]*"
        ),
        SlippageConfig(
            id=2,
            type=0,
            level=1,
            min_amount=Decimal(50),
            max_amount=Decimal(100),
            slippage_ratio=Decimal("0.003"),
            additional_step_amount=Decimal(100),
            additional_step_ratio=Decimal("0.001"),
            token_symbol="TAKER",
            symbol_pattern="[\s\S]*"
        )
    ]
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = mock_configs
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试金额在 100-200 之间，应该返回 0.003 + 0.001 = 0.004
    # 使用真实对象时，如果代码错误地使用了 matched_config.ratio 而非 matched_config.slippage_ratio
    # 会抛出 AttributeError 异常
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(150),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.004")
    db_session.execute.assert_called()
    
    # 测试金额在 200-300 之间，应该返回 0.003 + 0.001*2 = 0.005
    slippage_ratio = await slippage_service.get_slippage_ratio(
        db=db_session,
        position_type=0,
        amount=Decimal(250),
        token_symbol="TAKER"
    )
    
    assert slippage_ratio == Decimal("0.005")
