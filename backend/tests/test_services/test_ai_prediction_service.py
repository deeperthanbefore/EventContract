"""
AI预测服务测试模块

测试AI预测服务的各种功能，包括配置管理和特权购买等
"""
import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.ai_prediction_config import AIPredictionConfig
from models.ai_prediction_privilege_purchase import AIPredictionPrivilegePurchase
from models.user import User
from services.ai_prediction_service import AIPredictionService
from services.balance_service import BalanceService


@pytest.fixture
def ai_prediction_service():
    """
    创建AI预测服务实例
    
    Returns:
        AIPredictionService: AI预测服务实例
    """
    return AIPredictionService()


@pytest.fixture
async def mock_balance_service():
    """
    创建模拟的余额服务实例
    
    Returns:
        MagicMock: 模拟的余额服务实例
    """
    mock = MagicMock(spec=BalanceService)
    mock.deduct_user_balance.return_value = {"success": True, "message": "余额扣除成功"}
    return mock





@pytest.mark.asyncio
async def test_get_config(ai_prediction_service, test_session):
    """
    测试获取AI预测配置功能
    
    验证是否能正确获取配置值
    """
    # 创建测试配置
    test_config = AIPredictionConfig(
        config_key="test_config",
        config_value={"test_key": "test_value"}
    )
    test_session.add(test_config)
    await test_session.commit()
    
    # 测试获取配置
    result = await ai_prediction_service.get_config("test_config", test_session)
    
    # 验证结果
    assert result is not None
    assert result == {"test_key": "test_value"}
    
    # 测试获取不存在的配置
    result = await ai_prediction_service.get_config("non_existent_config", test_session)
    assert result is None


@pytest.mark.asyncio
async def test_get_all_configs(ai_prediction_service, test_session):
    """
    测试获取所有AI预测配置功能
    
    验证是否能正确获取所有配置
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="config1",
            config_value={"key1": "value1"}
        ),
        AIPredictionConfig(
            config_key="config2",
            config_value={"key2": "value2"}
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 测试获取所有配置
    result = await ai_prediction_service.get_all_configs(test_session)
    
    # 验证结果
    assert isinstance(result, dict)
    assert len(result) >= 2
    assert result["config1"] == {"key1": "value1"}
    assert result["config2"] == {"key2": "value2"}


@pytest.mark.asyncio
async def test_check_daily_limit(ai_prediction_service, test_session):
    """
    测试检查每日购买上限功能
    
    验证是否能正确检查用户每日购买次数是否超过上限
    """
    # 创建测试配置
    limit_config = AIPredictionConfig(
        config_key="daily_purchase_limit",
        config_value=1
    )
    test_session.add(limit_config)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 测试用户没有购买记录，应允许购买
    result = await ai_prediction_service.check_daily_limit(user.id, "Asia/Shanghai", test_session)
    assert result is True
    
    # 创建一条购买记录
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 测试用户购买次数已达上限，应拒绝购买
    result = await ai_prediction_service.check_daily_limit(user.id, "Asia/Shanghai", test_session)
    assert result is False


@pytest.mark.asyncio
async def test_purchase_privilege(ai_prediction_service, test_session):
    """
    测试购买AI预测特权功能
    
    验证是否能正确处理购买逻辑
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_price",
            config_value={"amount": 18, "token_symbol": "TAKER"}
        ),
        AIPredictionConfig(
            config_key="daily_purchase_limit",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 模拟余额服务扣除余额成功
    with patch.object(ai_prediction_service.balance_service, 'deduct_user_balance') as mock_deduct:
        mock_deduct.return_value = {"success": True, "message": "余额扣除成功"}
        
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 测试购买特权
        result = await ai_prediction_service.purchase_privilege(user.id, "Asia/Shanghai", test_session)
        
        # 验证结果
        assert result["success"] is True
        assert result["message"] == "Purchase successful"
        
        # 验证余额扣除方法被调用
        mock_deduct.assert_called_once()
        
        # 验证购买记录被创建
        result = await test_session.execute(
            select(AIPredictionPrivilegePurchase).where(AIPredictionPrivilegePurchase.user_id == user.id)
        )
        purchase_record = result.scalar_one_or_none()
        assert purchase_record is not None
        assert purchase_record.amount == Decimal("18")
        assert purchase_record.token_symbol == "TAKER"
        assert purchase_record.timezone == "Asia/Shanghai"


@pytest.mark.asyncio
async def test_purchase_privilege_insufficient_balance(ai_prediction_service, test_session):
    """
    测试购买AI预测特权时余额不足的情况
    
    验证余额不足时是否能正确处理
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_price",
            config_value={"amount": 18, "token_symbol": "TAKER"}
        ),
        AIPredictionConfig(
            config_key="daily_purchase_limit",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 模拟余额服务扣除余额失败（余额不足）
    with patch.object(ai_prediction_service.balance_service, 'deduct_user_balance') as mock_deduct:
        mock_deduct.side_effect = ValueError("余额不足")

        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)

        # 测试购买特权
        result = await ai_prediction_service.purchase_privilege(user.id, "Asia/Shanghai", test_session)

        # 验证结果
        assert result["success"] is False
        assert "余额不足" in result["message"]

        # 验证余额扣除方法被调用
        mock_deduct.assert_called_once()

        # 验证没有创建购买记录
        result = await test_session.execute(
            select(AIPredictionPrivilegePurchase).where(AIPredictionPrivilegePurchase.user_id == user.id)
        )
        purchase_record = result.scalar_one_or_none()
        assert purchase_record is None


@pytest.mark.asyncio
async def test_purchase_privilege_daily_limit_exceeded(ai_prediction_service, test_session):
    """
    测试购买AI预测特权时超过每日购买上限的情况
    
    验证超过上限时是否能正确处理
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_price",
            config_value={"amount": 18, "token_symbol": "TAKER"}
        ),
        AIPredictionConfig(
            config_key="daily_purchase_limit",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 创建一条购买记录
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 模拟余额服务
    with patch.object(ai_prediction_service.balance_service, 'deduct_user_balance') as mock_deduct:
        # 测试购买特权
        result = await ai_prediction_service.purchase_privilege(user.id, "Asia/Shanghai", test_session)
        
        # 验证结果
        assert result["success"] is False
        assert result["message"] == "Daily purchase limit reached"
        
        # 验证余额扣除方法没有被调用
        mock_deduct.assert_not_called()


@pytest.mark.asyncio
async def test_get_daily_available_predictions(ai_prediction_service, test_session):
    """
    测试计算用户当天可用预测次数功能
    
    验证是否能正确计算用户当天的可用预测次数
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_prediction_count",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 测试用户没有购买记录，返回10（免费预测次数）
    result = await ai_prediction_service.get_daily_available_predictions(user.id, "Asia/Shanghai", test_session)
    assert result == 10
    
    # 创建一条购买记录
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 测试用户有购买记录但没有调用记录，返回购买次数×特权包含的预测次数 + 免费次数
    result = await ai_prediction_service.get_daily_available_predictions(user.id, "Asia/Shanghai", test_session)
    assert result == 11  # 1次购买 × 1次特权 + 10免费次数
    
    # 创建一条调用记录
    from models.ai_prediction_api_call import AIPredictionAPICall
    api_call = AIPredictionAPICall(
        user_id=user.id,
        symbol="BTC/TAKER",
        kline_data=[],
        api_response={"choices": [{"message": {"content": "bullish"}}]},
        prediction_result="bullish",
        bullish_probability=Decimal("0.7"),
        bearish_probability=Decimal("0.3"),
        success=True
    )
    test_session.add(api_call)
    await test_session.commit()
    
    # 测试用户有购买记录和调用记录，返回 (购买次数×特权包含的预测次数 + 免费次数) - 已调用次数
    result = await ai_prediction_service.get_daily_available_predictions(user.id, "Asia/Shanghai", test_session)
    assert result == 10  # (1次购买 × 1次特权 + 10免费次数) - 1次调用


@pytest.mark.asyncio
async def test_start_prediction(ai_prediction_service, test_session):
    """
    测试启动AI预测功能
    
    验证是否能正确生成随机预测结果
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_prediction_count",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 创建一条购买记录
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 测试启动AI预测（不再需要模拟外部服务）
    result = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "Asia/Shanghai", test_session)

    # 验证结果
    assert result["success"] is True
    assert result["message"] == "Prediction successful"
    assert "data" in result
    assert "symbol" in result["data"]
    assert result["data"]["symbol"] == "BTC/TAKER"
    assert "prediction_result" in result["data"]
    assert result["data"]["prediction_result"] in ["bullish", "bearish"]
    assert "bullish" in result["data"]
    assert "bearish" in result["data"]
    
    # 验证概率值之和为1.0，且其中一个在0.6-1.0之间
    bullish_prob = float(result["data"]["bullish"])
    bearish_prob = float(result["data"]["bearish"])
    assert abs(bullish_prob + bearish_prob - 1.0) < 0.0001
    assert (0.6 <= bullish_prob <= 1.0 and 0.0 <= bearish_prob <= 0.4) or (0.0 <= bullish_prob <= 0.4 and 0.6 <= bearish_prob <= 1.0)


@pytest.mark.asyncio
async def test_start_prediction_no_available_predictions(ai_prediction_service, test_session):
    """
    测试启动AI预测时可用预测次数不足的情况
    
    验证可用预测次数不足时是否能正确处理
    """
    from models.ai_prediction_api_call import AIPredictionAPICall
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 模拟用户已用完所有预测次数（10次免费次数）
    for _ in range(10):
        api_call = AIPredictionAPICall(
            user_id=user.id,
            symbol="BTC/TAKER",
            kline_data=[],
            api_response={"choices": [{"message": {"content": "bullish"}}]},
            prediction_result="bullish",
            bullish_probability=Decimal("0.7"),
            bearish_probability=Decimal("0.3"),
            success=True
        )
        test_session.add(api_call)
    await test_session.commit()
    
    # 测试用户可用预测次数为0
    result = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "Asia/Shanghai", test_session)
    
    # 验证结果
    assert result["success"] is False
    assert result["message"] == "No available predictions remaining for today"


@pytest.mark.asyncio
async def test_start_prediction_system_user(ai_prediction_service, test_session):
    """
    测试系统用户（user_id=0）启动AI预测
    
    验证系统用户调用预测时不受可用次数限制
    """
    # 测试系统用户（user_id=0）启动AI预测（不再需要模拟外部服务）
    result = await ai_prediction_service.start_prediction(0, "BTC/TAKER", "UTC", test_session)

    # 验证结果
    assert result["success"] is True
    assert result["message"] == "Prediction successful"
    assert "data" in result


@pytest.mark.asyncio
async def test_start_prediction_with_free_prediction_flag(ai_prediction_service, test_session):
    """
    测试使用is_free_prediction=True启动AI预测
    
    验证设置is_free_prediction=True时不受可用次数限制
    """
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 测试使用is_free_prediction=True启动AI预测（不再需要模拟外部服务）
    result = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "Asia/Shanghai", test_session,
                                                          is_free_prediction=True)

    # 验证结果
    assert result["success"] is True
    assert result["message"] == "Prediction successful"
    assert "data" in result


@pytest.mark.asyncio
async def test_start_prediction_free_prediction_no_record(ai_prediction_service, test_session):
    """
    测试免费预测创建API调用记录

    验证免费预测会创建API调用记录，user_id为None
    """
    from models.ai_prediction_api_call import AIPredictionAPICall

    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    # 测试使用is_free_prediction=True启动AI预测（不再需要模拟外部服务）
    result = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "Asia/Shanghai", test_session,
                                                          is_free_prediction=True)

    # 验证结果
    assert result["success"] is True

    # 验证创建了API调用记录，且user_id为None（免费预测）
    result = await test_session.execute(
        select(AIPredictionAPICall).where(AIPredictionAPICall.user_id == None)
    )
    api_call = result.scalar_one_or_none()
    assert api_call is not None
    assert api_call.symbol == "BTC/TAKER"
    assert api_call.success is True
    assert api_call.prediction_result in ["bullish", "bearish"]


@pytest.mark.asyncio
async def test_start_prediction_free_prediction_logging(ai_prediction_service, test_session, caplog):
    """
    测试免费预测的日志记录
    
    验证免费预测有特殊的日志记录格式
    """
    import logging
    caplog.set_level(logging.INFO)
    
    # 测试系统用户（user_id=0）启动AI预测（不再需要模拟外部服务）
    await ai_prediction_service.start_prediction(0, "BTC/TAKER", "UTC", test_session)

    # 验证日志中包含免费AI预测成功的记录
    assert any("免费AI预测成功" in record.message for record in caplog.records)
    assert any("BTC/TAKER" in record.message for record in caplog.records)


@pytest.mark.asyncio
async def test_get_daily_available_predictions_with_different_timezones(ai_prediction_service, test_session):
    """
    测试不同时区下计算用户当天可用预测次数功能
    
    验证是否能正确处理不同的时区字符串
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_prediction_count",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 创建一条购买记录
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 测试不同时区下的可用预测次数计算
    # 1. 测试标准时区（Asia/Shanghai）
    result_asia = await ai_prediction_service.get_daily_available_predictions(user.id, "Asia/Shanghai", test_session)
    assert result_asia == 11, f"Asia/Shanghai时区计算错误，预期11，实际{result_asia}"
    
    # 2. 测试另一个时区（America/New_York）
    result_ny = await ai_prediction_service.get_daily_available_predictions(user.id, "America/New_York", test_session)
    assert result_ny == 11, f"America/New_York时区计算错误，预期11，实际{result_ny}"
    
    # 3. 测试无效时区（应默认使用Asia/Shanghai）
    result_invalid = await ai_prediction_service.get_daily_available_predictions(user.id, "Invalid/Timezone",
                                                                                 test_session)
    assert result_invalid == 11, f"无效时区计算错误，预期11，实际{result_invalid}"
    
    # 4. 测试空时区（应默认使用Asia/Shanghai）
    result_empty = await ai_prediction_service.get_daily_available_predictions(user.id, "", test_session)
    assert result_empty == 11, f"空时区计算错误，预期11，实际{result_empty}"
    
    # 5. 测试None时区（应默认使用Asia/Shanghai）
    result_none = await ai_prediction_service.get_daily_available_predictions(user.id, None, test_session)
    assert result_none == 11, f"None时区计算错误，预期11，实际{result_none}"


@pytest.mark.asyncio
async def test_start_prediction_with_different_timezones(ai_prediction_service, test_session):
    """
    测试不同时区下启动AI预测功能
    
    验证是否能正确处理不同的时区字符串，不会出现datetime.timezone对象没有upper属性的错误
    """
    # 创建测试配置，设置privilege_prediction_count为3，让用户有足够的可用预测次数
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_prediction_count",
            config_value=3
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 创建一条购买记录，这样用户就有3次可用预测次数
    purchase_record = AIPredictionPrivilegePurchase(
        user_id=user.id,
        amount=Decimal("18"),
        token_symbol="TAKER",
        purchase_time=datetime.utcnow(),
        timezone="Asia/Shanghai"
    )
    test_session.add(purchase_record)
    await test_session.commit()
    
    # 测试不同时区下的预测功能（不再需要模拟外部服务）
    # 1. 测试标准时区（Asia/Shanghai）
    result_asia = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "Asia/Shanghai", test_session)
    assert result_asia["success"] is True, f"Asia/Shanghai时区预测失败，{result_asia.get('message')}"
    
    # 2. 测试另一个时区（America/New_York）
    result_ny = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "America/New_York", test_session)
    assert result_ny["success"] is True, f"America/New_York时区预测失败，{result_ny.get('message')}"
    
    # 3. 测试UTC时区
    result_utc = await ai_prediction_service.start_prediction(user.id, "BTC/TAKER", "UTC", test_session)
    assert result_utc["success"] is True, f"UTC时区预测失败，{result_utc.get('message')}"


@pytest.mark.asyncio
async def test_get_daily_available_predictions_with_invalid_timezone_type(ai_prediction_service, test_session):
    """
    测试使用无效时区类型（datetime.timezone对象）计算用户当天可用预测次数功能
    
    验证系统能正确处理时区参数类型错误，不会崩溃
    """
    # 创建测试配置
    test_configs = [
        AIPredictionConfig(
            config_key="privilege_prediction_count",
            config_value=1
        )
    ]
    test_session.add_all(test_configs)
    await test_session.commit()
    
    # 创建测试用户
    user = User(
        wallet_address="0x1234567890123456789012345678901234567890",
        user_level=0
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    
    # 测试使用datetime.timezone对象作为时区参数（这是错误的使用方式）
    from datetime import timezone as dt_timezone
    result = await ai_prediction_service.get_daily_available_predictions(user.id, dt_timezone.utc, test_session)
    
    # 验证系统没有崩溃，返回默认值0
    assert result == 0, f"使用datetime.timezone对象作为时区参数时，系统应该返回0，实际返回{result}"
