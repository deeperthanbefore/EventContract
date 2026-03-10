"""
免费AI预测服务测试模块

测试免费AI预测服务的各种功能，包括配置管理和预测生产等
"""
import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from models.ai_prediction_config import AIPredictionConfig
from services.ai_prediction_service import AIPredictionService


@pytest.fixture
def ai_prediction_service():
    """
    创建AI预测服务实例
    
    Returns:
        AIPredictionService: AI预测服务实例
    """
    return AIPredictionService()


@pytest.mark.asyncio
async def test_get_free_prediction_configs_with_default_configs(ai_prediction_service, test_session):
    """
    测试获取免费AI预测配置（默认配置）
    
    验证当数据库中没有配置时，返回默认配置
    """
    # 确保数据库中没有相关配置
    result = await test_session.execute(
        AIPredictionConfig.__table__.select()
        .where(AIPredictionConfig.config_key.like("free_ai_prediction%"))
    )
    configs = result.fetchall()
    for config in configs:
        await test_session.delete(config)
    await test_session.commit()
    
    # 调用服务方法获取配置
    configs = await ai_prediction_service.get_free_prediction_configs(tz="Asia/Shanghai", session=test_session)
    
    # 验证返回的默认配置
    assert len(configs["free_ai_prediction_launch_time"]) == 2
    assert configs["free_ai_prediction_count_per_release"] == 15
    assert configs["free_ai_prediction_interval"] == 60
    # 验证时间格式正确
    for time_str in configs["free_ai_prediction_launch_time"]:
        assert "+" in time_str
        assert ":" in time_str.split("+")[-1]


@pytest.mark.asyncio
async def test_get_free_prediction_configs_with_custom_configs(ai_prediction_service, test_session):
    """
    测试获取免费AI预测配置（自定义配置）
    
    验证当数据库中有配置时，返回数据库中的配置
    """
    # 添加自定义配置到数据库
    custom_configs = [
        AIPredictionConfig(
            config_key="free_ai_prediction_launch_time",
            config_value=["10:00:00", "15:00:00"]
        ),
        AIPredictionConfig(
            config_key="free_ai_prediction_count_per_release",
            config_value=10
        ),
        AIPredictionConfig(
            config_key="free_ai_prediction_interval",
            config_value=30
        )
    ]
    
    for config in custom_configs:
        test_session.add(config)
    await test_session.commit()
    
    # 调用服务方法获取配置
    configs = await ai_prediction_service.get_free_prediction_configs(tz="Asia/Shanghai", session=test_session)
    
    # 验证返回的配置
    assert len(configs["free_ai_prediction_launch_time"]) == 2
    assert configs["free_ai_prediction_count_per_release"] == 10
    assert configs["free_ai_prediction_interval"] == 30
    # 验证时间格式正确
    for time_str in configs["free_ai_prediction_launch_time"]:
        assert "+" in time_str
        assert ":" in time_str.split("+")[-1]


@pytest.mark.asyncio
async def test_get_free_prediction_configs_with_different_timezone(ai_prediction_service, test_session):
    """
    测试使用不同时区获取免费AI预测配置
    
    验证返回的时间值会根据时区进行转换
    """
    # 添加自定义配置到数据库
    custom_config = AIPredictionConfig(
        config_key="free_ai_prediction_launch_time",
        config_value=["12:30:00"]
    )
    
    test_session.add(custom_config)
    await test_session.commit()
    
    # 使用纽约时区获取配置
    configs_ny = await ai_prediction_service.get_free_prediction_configs(tz="America/New_York", session=test_session)
    
    # 使用东京时区获取配置
    configs_tokyo = await ai_prediction_service.get_free_prediction_configs(tz="Asia/Tokyo", session=test_session)
    
    # 验证不同时区返回不同的时间格式
    assert configs_ny["free_ai_prediction_launch_time"] != configs_tokyo["free_ai_prediction_launch_time"]
    assert "+00:00" not in configs_ny["free_ai_prediction_launch_time"][0]
    assert "+00:00" not in configs_tokyo["free_ai_prediction_launch_time"][0]


@pytest.mark.asyncio
async def test_get_free_prediction_configs_with_invalid_timezone(ai_prediction_service, test_session):
    """
    测试使用无效时区获取免费AI预测配置
    
    验证当传入无效时区时，使用默认时区（东八区）
    """
    # 添加自定义配置到数据库
    custom_config = AIPredictionConfig(
        config_key="free_ai_prediction_launch_time",
        config_value=["12:30:00"]
    )
    
    test_session.add(custom_config)
    await test_session.commit()
    
    # 使用无效时区获取配置
    configs = await ai_prediction_service.get_free_prediction_configs(tz="Invalid/Timezone", session=test_session)
    
    # 验证返回的配置使用了默认时区（东八区）
    assert "+08:00" in configs["free_ai_prediction_launch_time"][0]
