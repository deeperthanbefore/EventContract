import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from models.slippage_config import SlippageConfig
from schemas.slippage_config import CreateSlippageConfigRequest, UpdateSlippageConfigRequest
from services.slippage_service import SlippageService, SlippageConfigNotFoundError


def test_create_slippage_config():
    """测试创建滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的数据库会话
    mock_db = AsyncMock()
    
    # 创建测试请求
    request = CreateSlippageConfigRequest(
        type=0,
        level=0,
        min_amount=Decimal(0),
        max_amount=Decimal(50),
        slippage_ratio=Decimal("0.001"),
        additional_step_amount=None,
        additional_step_ratio=None,
        token_symbol="TAKER"
    )
    
    # 定义测试协程
    async def test_coroutine():
        # 调用创建滑点配置方法
        slippage_config = await slippage_service.create_slippage_config(
            db=mock_db,
            request=request
        )
        
        # 验证结果
        assert slippage_config.type == request.type
        assert slippage_config.level == request.level
        assert slippage_config.min_amount == request.min_amount
        assert slippage_config.max_amount == request.max_amount
        assert slippage_config.slippage_ratio == request.slippage_ratio
        assert slippage_config.token_symbol == request.token_symbol
        
        # 验证数据库操作
        mock_db.add.assert_called_once()
        mock_db.flush.assert_called_once()
        mock_db.refresh.assert_called_once()
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())


def test_create_slippage_config_invalid():
    """测试创建无效的滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的数据库会话
    mock_db = AsyncMock()
    
    # 创建无效的测试请求（min_amount >= max_amount）
    request = CreateSlippageConfigRequest(
        type=0,
        level=0,
        min_amount=Decimal(50),
        max_amount=Decimal(50),
        slippage_ratio=Decimal("0.001"),
        additional_step_amount=None,
        additional_step_ratio=None,
        token_symbol="TAKER"
    )
    
    # 定义测试协程
    async def test_coroutine():
        # 验证创建无效配置会引发 ValueError
        with pytest.raises(ValueError, match="min_amount must be less than max_amount"):
            await slippage_service.create_slippage_config(
                db=mock_db,
                request=request
            )
        
        # 验证数据库操作未被调用
        mock_db.add.assert_not_called()
        mock_db.flush.assert_not_called()
        mock_db.refresh.assert_not_called()
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())


def test_get_slippage_config():
    """测试获取单个滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的滑点配置
    mock_slippage_config = SlippageConfig(
        id=1,
        type=0,
        level=0,
        min_amount=Decimal(0),
        max_amount=Decimal(50),
        slippage_ratio=Decimal("0.001"),
        additional_step_amount=None,
        additional_step_ratio=None,
        token_symbol="TAKER"
    )
    
    # 创建模拟的数据库会话和查询结果
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_slippage_config
    mock_db.execute.return_value = mock_result
    
    # 定义测试协程
    async def test_coroutine():
        # 调用获取滑点配置方法
        slippage_config = await slippage_service.get_slippage_config(
            db=mock_db,
            slippage_config_id=1
        )
        
        # 验证结果
        assert slippage_config.id == mock_slippage_config.id
        assert slippage_config.type == mock_slippage_config.type
        assert slippage_config.level == mock_slippage_config.level
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())


def test_get_slippage_config_not_found():
    """测试获取不存在的滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的数据库会话和查询结果（返回 None）
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result
    
    # 定义测试协程
    async def test_coroutine():
        # 验证获取不存在的配置会引发 SlippageConfigNotFoundError
        with pytest.raises(SlippageConfigNotFoundError):
            await slippage_service.get_slippage_config(
                db=mock_db,
                slippage_config_id=999
            )
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())


def test_update_slippage_config():
    """测试更新滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的滑点配置
    mock_slippage_config = SlippageConfig(
        id=1,
        type=0,
        level=0,
        min_amount=Decimal(0),
        max_amount=Decimal(50),
        slippage_ratio=Decimal("0.001"),
        additional_step_amount=None,
        additional_step_ratio=None,
        token_symbol="TAKER"
    )
    
    # 模拟 get_slippage_config 方法返回 mock_slippage_config
    original_get_slippage_config = slippage_service.get_slippage_config
    slippage_service.get_slippage_config = AsyncMock(return_value=mock_slippage_config)
    
    # 创建模拟的数据库会话
    mock_db = AsyncMock()
    
    # 创建测试请求
    request = UpdateSlippageConfigRequest(
        type=0,
        level=0,
        min_amount=Decimal(0),
        max_amount=Decimal(100),  # 更新 max_amount
        slippage_ratio=Decimal("0.002"),  # 更新 slippage_ratio
        additional_step_amount=Decimal(50),  # 更新 additional_step_amount
        additional_step_ratio=Decimal("0.001"),  # 更新 additional_step_ratio
        token_symbol="TAKER"
    )
    
    # 定义测试协程
    async def test_coroutine():
        # 调用更新滑点配置方法
        updated_config = await slippage_service.update_slippage_config(
            db=mock_db,
            slippage_config_id=1,
            request=request
        )
        
        # 验证结果
        assert updated_config.max_amount == request.max_amount
        assert updated_config.slippage_ratio == request.slippage_ratio
        assert updated_config.additional_step_amount == request.additional_step_amount
        assert updated_config.additional_step_ratio == request.additional_step_ratio
        
        # 验证数据库操作
        mock_db.flush.assert_called_once()
        mock_db.refresh.assert_called_once()
        
        # 恢复原始方法
        slippage_service.get_slippage_config = original_get_slippage_config
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())


def test_delete_slippage_config():
    """测试删除滑点配置"""
    # 创建滑点服务实例
    slippage_service = SlippageService()
    
    # 创建模拟的滑点配置
    mock_slippage_config = SlippageConfig(
        id=1,
        type=0,
        level=0,
        min_amount=Decimal(0),
        max_amount=Decimal(50),
        slippage_ratio=Decimal("0.001"),
        additional_step_amount=None,
        additional_step_ratio=None,
        token_symbol="TAKER"
    )
    
    # 模拟 get_slippage_config 方法返回 mock_slippage_config
    original_get_slippage_config = slippage_service.get_slippage_config
    slippage_service.get_slippage_config = AsyncMock(return_value=mock_slippage_config)
    
    # 创建模拟的数据库会话
    mock_db = AsyncMock()
    
    # 定义测试协程
    async def test_coroutine():
        # 调用删除滑点配置方法
        deleted_config = await slippage_service.delete_slippage_config(
            db=mock_db,
            slippage_config_id=1
        )
        
        # 验证结果
        assert deleted_config == mock_slippage_config
        
        # 验证数据库操作
        mock_db.delete.assert_called_once_with(mock_slippage_config)
        
        # 恢复原始方法
        slippage_service.get_slippage_config = original_get_slippage_config
    
    # 运行测试协程
    import asyncio
    asyncio.run(test_coroutine())
