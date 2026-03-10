"""
测试滑点计算的边界情况
验证不同金额下的滑点比例计算结果
"""

import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession

from models.slippage_config import SlippageConfig
from services.slippage_service import SlippageService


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
async def test_slippage_boundary_cases(slippage_service, db_session):
    """
    测试滑点计算的边界情况
    
    验证不同金额下的滑点比例计算结果是否符合预期：
    - 直接匹配不同档位的情况
    - 刚好达到阈值的情况
    - 接近阈值上限的情况
    - 超过最高档位后的额外步进计算
    """
    # 模拟查询结果返回配置列表
    # type=0, level=0: [0, 50) -> 0.001
    # type=0, level=1: [50, 100) -> 0.002
    # type=0, level=2: [100, 150) -> 0.004, additional_step_amount=100, additional_step_ratio=0.001
    mock_config_0 = MagicMock(spec=SlippageConfig)
    mock_config_0.type = 0
    mock_config_0.level = 0
    mock_config_0.min_amount = Decimal(0)
    mock_config_0.max_amount = Decimal(50)
    mock_config_0.slippage_ratio = Decimal("0.001")
    mock_config_0.additional_step_amount = None
    mock_config_0.additional_step_ratio = None
    mock_config_0.token_symbol = "TAKER"
    mock_config_0.symbol_pattern = "[\s\S]*"
    
    mock_config_1 = MagicMock(spec=SlippageConfig)
    mock_config_1.type = 0
    mock_config_1.level = 1
    mock_config_1.min_amount = Decimal(50)
    mock_config_1.max_amount = Decimal(100)
    mock_config_1.slippage_ratio = Decimal("0.002")
    mock_config_1.additional_step_amount = None
    mock_config_1.additional_step_ratio = None
    mock_config_1.token_symbol = "TAKER"
    mock_config_1.symbol_pattern = "[\s\S]*"
    
    mock_config_2 = MagicMock(spec=SlippageConfig)
    mock_config_2.type = 0
    mock_config_2.level = 2
    mock_config_2.min_amount = Decimal(100)
    mock_config_2.max_amount = Decimal(150)
    mock_config_2.slippage_ratio = Decimal("0.004")
    mock_config_2.additional_step_amount = Decimal(100)
    mock_config_2.additional_step_ratio = Decimal("0.001")
    mock_config_2.token_symbol = "TAKER"
    mock_config_2.symbol_pattern = "[\s\S]*"
    
    # 正确模拟 result.scalars().all()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_config_0, mock_config_1, mock_config_2]
    
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    db_session.execute.return_value = mock_result
    
    # 测试用例：(金额, 预期滑点比例, 说明)
    test_cases = [
        (10, Decimal("0.001"), "直接匹配 level 0"),
        (50, Decimal("0.002"), "刚好达到 level 1 阈值"),
        (99, Decimal("0.002"), "接近 level 1 上限"),
        (100, Decimal("0.004"), "刚好达到 level 2 阈值"),
        (149, Decimal("0.004"), "接近 level 2 上限"),
        (150, Decimal("0.005"), "刚好超出 level 2 上限，步进数1"),
        (151, Decimal("0.005"), "超出 level 2 上限，步进数1"),
        (249, Decimal("0.005"), "接近步进1 上限"),
        (250, Decimal("0.006"), "刚好达到步进2 阈值"),
        (251, Decimal("0.006"), "超出步进1 上限，步进数2"),
        (349, Decimal("0.006"), "接近步进2 上限"),
        (350, Decimal("0.007"), "刚好达到步进3 阈值"),
    ]
    
    for amount, expected_ratio, description in test_cases:
        slippage_ratio = await slippage_service.get_slippage_ratio(
            db=db_session,
            position_type=0,
            amount=Decimal(str(amount)),
            token_symbol="TAKER"
        )
        
        # 断言滑点比例符合预期
        assert slippage_ratio == expected_ratio, \
            f"金额 {amount} 的滑点比例计算错误：预期 {expected_ratio}，实际 {slippage_ratio} ({description})"
        
        # 断言数据库查询被调用
        db_session.execute.assert_called()
