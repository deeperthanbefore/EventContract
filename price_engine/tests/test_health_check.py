"""
Tests for health check endpoint

验证健康检查端点的功能：
- 返回正确的连接状态
- 响应时间 < 2 秒
- 正确的 HTTP 状态码
"""

import pytest
import time
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from main import app


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


def _create_mock_stats(
    data_sources: list = None,
    connected_data_sources: list = None,
    redis_connected: bool = False,
    postgres_connected: bool = False,
    subscribed_symbols: list = None
) -> dict:
    """创建模拟的 price_engine.get_stats() 返回值。"""
    if data_sources is None:
        data_sources = ["binance"]
    if connected_data_sources is None:
        connected_data_sources = []
    if subscribed_symbols is None:
        subscribed_symbols = []
    
    return {
        "running": True,
        "components": {
            "data_source_manager": {
                "data_sources": data_sources,
                "connected_data_sources": connected_data_sources
            },
            "storage": {
                "redis_connected": redis_connected,
                "postgres_connected": postgres_connected
            },
            "subscription_manager": {
                "subscribed_symbols": subscribed_symbols
            }
        }
    }


def test_health_check_all_disconnected(client):
    """
    测试所有服务断开连接时的健康检查响应
    
    需求：14.1, 14.2, 14.4
    """
    mock_engine = MagicMock()
    mock_engine.is_running = True
    mock_engine.get_stats.return_value = _create_mock_stats(
        data_sources=["binance"],
        connected_data_sources=[],
        redis_connected=False,
        postgres_connected=False,
        subscribed_symbols=[]
    )
    
    with patch("main.price_engine", mock_engine):
        # 记录开始时间
        start_time = time.time()
        
        # 发送健康检查请求
        response = client.get("/health")
        
        # 记录响应时间
        response_time = time.time() - start_time
        
        # 验证响应时间 < 2 秒（需求 14.5）
        assert response_time < 2.0, f"响应时间 {response_time:.2f}s 超过 2 秒"
        
        # 验证状态码为 503（不健康）
        assert response.status_code == 503
        
        # 验证响应数据
        data = response.json()
        assert data["status"] == "unhealthy"
        assert "timestamp" in data
        assert data["connections"]["data_sources"]["binance"] == "disconnected"
        assert data["connections"]["redis"] == "disconnected"
        assert data["connections"]["postgres"] == "disconnected"
        assert data["subscriptions"]["active_symbols"] == []
        assert data["subscriptions"]["total_count"] == 0


def test_health_check_all_connected(client):
    """
    测试所有服务连接正常时的健康检查响应
    
    需求：14.1, 14.2, 14.3
    """
    mock_engine = MagicMock()
    mock_engine.is_running = True
    mock_engine.get_stats.return_value = _create_mock_stats(
        data_sources=["binance"],
        connected_data_sources=["binance"],
        redis_connected=True,
        postgres_connected=True,
        subscribed_symbols=["BTC/TAKER", "ETH/TAKER"]
    )
    
    with patch("main.price_engine", mock_engine):
        # 记录开始时间
        start_time = time.time()
        
        # 发送健康检查请求
        response = client.get("/health")
        
        # 记录响应时间
        response_time = time.time() - start_time
        
        # 验证响应时间 < 2 秒（需求 14.5）
        assert response_time < 2.0, f"响应时间 {response_time:.2f}s 超过 2 秒"
        
        # 验证状态码为 200（健康）
        assert response.status_code == 200
        
        # 验证响应数据
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert data["connections"]["data_sources"]["binance"] == "connected"
        assert data["connections"]["redis"] == "connected"
        assert data["connections"]["postgres"] == "connected"
        assert set(data["subscriptions"]["active_symbols"]) == {"BTC/TAKER", "ETH/TAKER"}
        assert data["subscriptions"]["total_count"] == 2


def test_health_check_partial_connected(client):
    """
    测试部分服务连接时的健康检查响应
    
    需求：14.1, 14.2, 14.4
    """
    mock_engine = MagicMock()
    mock_engine.is_running = True
    mock_engine.get_stats.return_value = _create_mock_stats(
        data_sources=["binance"],
        connected_data_sources=["binance"],
        redis_connected=False,
        postgres_connected=True,
        subscribed_symbols=["BTC/TAKER"]
    )
    
    with patch("main.price_engine", mock_engine):
        # 记录开始时间
        start_time = time.time()
        
        # 发送健康检查请求
        response = client.get("/health")
        
        # 记录响应时间
        response_time = time.time() - start_time
        
        # 验证响应时间 < 2 秒（需求 14.5）
        assert response_time < 2.0, f"响应时间 {response_time:.2f}s 超过 2 秒"
        
        # 验证状态码为 503（不健康，因为 Redis 断开）
        assert response.status_code == 503
        
        # 验证响应数据
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["connections"]["data_sources"]["binance"] == "connected"
        assert data["connections"]["redis"] == "disconnected"
        assert data["connections"]["postgres"] == "connected"
        assert data["subscriptions"]["active_symbols"] == ["BTC/TAKER"]
        assert data["subscriptions"]["total_count"] == 1


def test_health_check_response_format(client):
    """
    测试健康检查响应格式的正确性
    
    需求：14.2
    """
    mock_engine = MagicMock()
    mock_engine.is_running = True
    mock_engine.get_stats.return_value = _create_mock_stats(
        data_sources=["binance"],
        connected_data_sources=["binance"],
        redis_connected=True,
        postgres_connected=True,
        subscribed_symbols=[]
    )
    
    with patch("main.price_engine", mock_engine):
        # 发送健康检查请求
        response = client.get("/health")
        
        # 验证响应格式
        data = response.json()
        
        # 验证必需字段存在
        assert "status" in data
        assert "timestamp" in data
        assert "connections" in data
        assert "subscriptions" in data
        
        # 验证 connections 字段
        assert "data_sources" in data["connections"]
        assert "redis" in data["connections"]
        assert "postgres" in data["connections"]
        
        # 验证 subscriptions 字段
        assert "active_symbols" in data["subscriptions"]
        assert "total_count" in data["subscriptions"]
        assert isinstance(data["subscriptions"]["active_symbols"], list)
        assert isinstance(data["subscriptions"]["total_count"], int)


def test_health_check_timestamp_format(client):
    """
    测试健康检查返回的时间戳格式
    
    需求：14.2
    """
    mock_engine = MagicMock()
    mock_engine.is_running = True
    mock_engine.get_stats.return_value = _create_mock_stats(
        data_sources=["binance"],
        connected_data_sources=["binance"],
        redis_connected=True,
        postgres_connected=True
    )
    
    with patch("main.price_engine", mock_engine):
        # 发送健康检查请求
        response = client.get("/health")
        data = response.json()
        
        # 验证时间戳格式（ISO 8601）
        timestamp = data["timestamp"]
        assert "T" in timestamp
        assert timestamp.endswith("Z") or "+" in timestamp or timestamp.count(":") >= 2


def test_health_check_engine_not_running(client):
    """
    测试价格引擎未运行时的健康检查响应
    
    需求：14.4
    """
    mock_engine = MagicMock()
    mock_engine.is_running = False
    
    with patch("main.price_engine", mock_engine):
        # 发送健康检查请求
        response = client.get("/health")
        
        # 验证状态码为 503（不健康）
        assert response.status_code == 503
        
        # 验证响应数据
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["connections"]["redis"] == "disconnected"
        assert data["connections"]["postgres"] == "disconnected"
        assert data["subscriptions"]["active_symbols"] == []
        assert data["subscriptions"]["total_count"] == 0


def test_health_check_engine_none(client):
    """
    测试价格引擎为 None 时的健康检查响应
    
    需求：14.4
    """
    with patch("main.price_engine", None):
        # 发送健康检查请求
        response = client.get("/health")
        
        # 验证状态码为 503（不健康）
        assert response.status_code == 503
        
        # 验证响应数据
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["connections"]["redis"] == "disconnected"
        assert data["connections"]["postgres"] == "disconnected"
