"""
Pytest 配置文件

提供测试数据库配置和共享 fixtures
"""
import asyncio
import os
from typing import AsyncGenerator
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from freezegun import freeze_time

import sys
sys.path.insert(0, '/app')

from database import Base
from models.user import User
from redis_client import RedisClient
from config import settings


# 测试数据库 URL（使用独立的 PostgreSQL 测试数据库）
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:orje13cr3nc7cqnaq0sk9no2s2dsqb6u@postgres:5432/instantcontract_test"
)


@pytest.fixture(scope="session")
def event_loop():
    """
    创建事件循环 fixture
    
    为整个测试会话提供一个事件循环
    """
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def test_engine() -> AsyncGenerator[AsyncEngine, None]:
    """
    创建测试数据库引擎
    
    每个测试函数使用独立的数据库引擎
    """
    from sqlalchemy import text
    
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        pool_pre_ping=True,
    )
    
    # 先清理再创建，使用 CASCADE 确保完全清理
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO postgres"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO public"))
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # 清理：使用 CASCADE 删除 schema
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO postgres"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO public"))
    
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def test_session(test_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """
    创建测试数据库会话
    
    每个测试函数使用独立的数据库会话
    """
    async_session_maker = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            # 确保在任何情况下都回滚事务
            try:
                await session.rollback()
            except Exception:
                pass  # 忽略回滚错误


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """
    设置测试环境

    预留统一测试环境初始化入口
    """
    yield


@pytest.fixture(scope="function", autouse=True)
def enable_open_position_api_for_tests():
    """
    测试期间默认开启开仓接口，避免配置开关导致集成测试误失败
    """
    original_value = settings.OPEN_POSITION_API_ENABLED
    settings.OPEN_POSITION_API_ENABLED = True
    try:
        yield
    finally:
        settings.OPEN_POSITION_API_ENABLED = original_value


@pytest_asyncio.fixture(scope="function")
async def test_redis_client() -> AsyncGenerator[RedisClient, None]:
    """
    创建测试 Redis 客户端
    
    每个测试函数使用独立的 Redis 客户端
    """
    from config import settings
    
    # 保存原始配置
    original_redis_url = settings.REDIS_CACHE_URL
    
    # 在测试环境中使用正确的 Redis URL
    settings.REDIS_CACHE_URL = "redis://redis:6379/1"
    
    client = RedisClient()
    await client.connect()
    
    yield client
    
    # 清理：删除所有测试数据
    if client.is_connected and client._client:
        await client._client.flushdb()
    
    # 恢复原始配置
    settings.REDIS_CACHE_URL = original_redis_url
    
    await client.close()


@pytest_asyncio.fixture(scope="function", autouse=True)
async def override_get_db(test_session: AsyncSession, test_redis_client: RedisClient):
    """
    覆盖 FastAPI 的数据库依赖和 Redis 客户端依赖，使用测试实例
    
    autouse=True 表示自动应用到所有测试
    """
    from tests.test_app import test_app
    from api.deps import get_db, get_redis_client
    
    async def _override_get_db():
        yield test_session
    
    async def _override_get_redis_client():
        return test_redis_client
    
    test_app.dependency_overrides[get_db] = _override_get_db
    test_app.dependency_overrides[get_redis_client] = _override_get_redis_client
    yield
    test_app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def freezer():
    """
    创建时间冻结 fixture
    
    使用 freezegun 冻结时间，用于测试时间相关的功能
    """
    # 默认冻结到当前时间
    with freeze_time() as frozen_time:
        yield frozen_time
