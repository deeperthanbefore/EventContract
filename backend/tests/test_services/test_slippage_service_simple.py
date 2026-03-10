import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from models.slippage_config import SlippageConfig
from services.slippage_service import SlippageService


def test_slippage_calculation():
    """测试滑点服务的核心计算逻辑"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建测试配置
    configs = [
        # type=0, level=0: 金额范围[0,50), 滑点比例 0.001
        SlippageConfig(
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
        # type=0, level=1: 金额范围[50,100), 滑点比例 0.002
        SlippageConfig(
            type=0,
            level=1,
            min_amount=Decimal(50),
            max_amount=Decimal(100),
            slippage_ratio=Decimal("0.002"),
            additional_step_amount=None,
            additional_step_ratio=None,
            token_symbol="TAKER",
            symbol_pattern="[\s\S]*"
        ),
        # type=0, level=2: 金额范围[100,150), 滑点比例 0.004, 额外步进100, 比例0.001
        SlippageConfig(
            type=0,
            level=2,
            min_amount=Decimal(100),
            max_amount=Decimal(150),
            slippage_ratio=Decimal("0.004"),
            additional_step_amount=Decimal(100),
            additional_step_ratio=Decimal("0.001"),
            token_symbol="TAKER",
            symbol_pattern="[\s\S]*"
        )
    ]
    
    # 创建模拟的数据库会话
    mock_db = AsyncMock()
    
    # 模拟查询结果
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = configs
    mock_db.execute.return_value = mock_result
    
    # 定义测试协程
    async def test_coroutine():
        # 测试数据：(amount, expected_ratio)
        test_cases = [
            # 测试普通档位
            (Decimal(49), Decimal("0.001")),  # 属于[0,50)范围
            (Decimal(50), Decimal("0.002")),  # 属于[50,100)范围
            (Decimal(99), Decimal("0.002")),  # 属于[50,100)范围
            (Decimal(100), Decimal("0.004")),  # 属于[100,150)范围
            (Decimal(149), Decimal("0.004")),  # 属于[100,150)范围
            
            # 测试额外步进
            (Decimal(150), Decimal("0.005")),  # 属于[150,250)范围 → 0.004 + 1*0.001
            (Decimal(249), Decimal("0.005")),  # 属于[150,250)范围 → 0.004 + 1*0.001
            (Decimal(250), Decimal("0.006")),  # 属于[250,350)范围 → 0.004 + 2*0.001
            (Decimal(349), Decimal("0.006")),  # 属于[250,350)范围 → 0.004 + 2*0.001
            (Decimal(350), Decimal("0.007")),  # 属于[350,450)范围 → 0.004 + 3*0.001
            (Decimal(449), Decimal("0.007")),  # 属于[350,450)范围 → 0.004 + 3*0.001
            (Decimal(450), Decimal("0.008")),  # 属于[450,550)范围 → 0.004 + 4*0.001
        ]
        
        # 运行测试用例
        for amount, expected_ratio in test_cases:
            ratio = await slippage_service.get_slippage_ratio(
                db=mock_db,
                position_type=0,
                amount=amount,
                token_symbol="TAKER"
            )
            print(f"Amount: {amount}, Expected Ratio: {expected_ratio}, Actual Ratio: {ratio}")
            assert ratio == expected_ratio, f"Amount {amount}: Expected ratio {expected_ratio}, got {ratio}"
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())
