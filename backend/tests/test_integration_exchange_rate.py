"""
汇率 API 集成测试

测试完整的汇率 API 流程：
1. 调用汇率 API → 验证响应格式
2. 验证缓存生效（第二次请求更快）
3. 模拟 CoinGecko API 失败 → 验证返回默认汇率

验证需求: 10.4
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, patch, MagicMock
import json
import time

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app


class TestExchangeRateIntegration:
    """汇率 API 集成测试"""
    
    @pytest.mark.asyncio
    async def test_exchange_rate_api_complete_flow(self, test_engine, test_redis_client):
        """
        测试汇率 API 的完整流程
        
        验证需求: 10.4
        
        流程：
        1. 首次请求 → 调用 CoinGecko API → 缓存结果
        2. 第二次请求 → 从缓存返回
        3. 验证响应格式和数据一致性
        """
        # 清空缓存
        cache_key = "exchange_rate:usdt_cny"
        await test_redis_client.delete(cache_key)
        
        # Mock CoinGecko API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"tether": {"cny": 7.25}}
        mock_response.raise_for_status = MagicMock()
        
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(return_value=mock_response)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 第一次请求（缓存未命中）
                start_time1 = time.time()
                response1 = await client.get("/api/v1/exchange-rate/usdt-cny")
                elapsed_time1 = time.time() - start_time1
                
                # 验证第一次请求成功
                assert response1.status_code == 200
                data1 = response1.json()
                assert data1["success"] is True
                assert data1["data"]["rate"] == "7.25"
                
                # 验证调用了 CoinGecko API
                assert mock_client.get.call_count == 1
                
                # 验证缓存已设置
                cached_value = await test_redis_client.get(cache_key)
                assert cached_value is not None
                cached_data = json.loads(cached_value)
                assert cached_data["rate"] == "7.25"
                
                # 第二次请求（缓存命中）
                start_time2 = time.time()
                response2 = await client.get("/api/v1/exchange-rate/usdt-cny")
                elapsed_time2 = time.time() - start_time2
                
                # 验证第二次请求成功
                assert response2.status_code == 200
                data2 = response2.json()
                assert data2["success"] is True
                assert data2["data"]["rate"] == "7.25"
                
                # 验证没有再次调用 CoinGecko API（缓存命中）
                assert mock_client.get.call_count == 1
                
                # 验证两次返回的数据一致
                assert data1["data"]["rate"] == data2["data"]["rate"]
                
                # 注意：由于缓存命中，第二次请求应该更快
                # 但在测试环境中，这个差异可能不明显，所以我们只验证功能正确性
    
    @pytest.mark.asyncio
    async def test_exchange_rate_api_failure_degradation(self, test_engine, test_redis_client):
        """
        测试 CoinGecko API 失败时的降级策略
        
        验证需求: 10.4
        
        流程：
        1. CoinGecko API 失败
        2. 返回默认汇率 7.2
        3. 验证响应格式正确
        """
        # 清空缓存
        cache_key = "exchange_rate:usdt_cny"
        await test_redis_client.delete(cache_key)
        
        # Mock CoinGecko API 失败
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(side_effect=Exception("API Error"))
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应成功（降级到默认汇率）
        assert response.status_code == 200
        
        # 验证响应格式
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        
        # 验证返回默认汇率
        assert data["data"]["rate"] == "7.2"
        assert "updated_at" in data["data"]
        
        # 验证默认汇率也被缓存
        cached_value = await test_redis_client.get(cache_key)
        assert cached_value is not None
        cached_data = json.loads(cached_value)
        assert cached_data["rate"] == "7.2"
    
    @pytest.mark.asyncio
    async def test_exchange_rate_api_response_format(self, test_engine):
        """
        测试汇率 API 响应格式的完整性
        
        验证需求: 10.4
        
        验证：
        1. 响应包含所有必需字段
        2. 字段类型正确
        3. 数据格式符合规范
        """
        # Mock CoinGecko API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"tether": {"cny": 7.28}}
        mock_response.raise_for_status = MagicMock()
        
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(return_value=mock_response)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应状态码
        assert response.status_code == 200
        
        # 验证响应是 JSON
        assert response.headers["content-type"].startswith("application/json")
        
        # 验证响应结构
        data = response.json()
        
        # 验证顶层字段
        assert "success" in data
        assert "data" in data
        
        # 验证 success 字段
        assert isinstance(data["success"], bool)
        assert data["success"] is True
        
        # 验证 data 字段
        assert isinstance(data["data"], dict)
        
        # 验证 data 内部字段
        rate_data = data["data"]
        assert "rate" in rate_data
        assert "updated_at" in rate_data
        
        # 验证字段类型
        assert isinstance(rate_data["rate"], str)
        assert isinstance(rate_data["updated_at"], str)
        
        # 验证汇率值可以转换为数字
        rate_value = float(rate_data["rate"])
        assert rate_value > 0
        assert rate_value == 7.28
        
        # 验证 updated_at 是 ISO 8601 格式
        assert "T" in rate_data["updated_at"]
        # 应该包含时区信息（Z 或 +/-）
        assert rate_data["updated_at"].endswith("Z") or "+" in rate_data["updated_at"] or "-" in rate_data["updated_at"]
    
    @pytest.mark.asyncio
    async def test_exchange_rate_cache_ttl_behavior(self, test_engine, test_redis_client):
        """
        测试汇率缓存的 TTL 行为
        
        验证需求: 10.4
        
        流程：
        1. 请求汇率 → 缓存设置
        2. 验证 TTL 约为 1 小时
        3. 验证缓存键格式正确
        """
        # 清空缓存
        cache_key = "exchange_rate:usdt_cny"
        await test_redis_client.delete(cache_key)
        
        # Mock CoinGecko API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"tether": {"cny": 7.26}}
        mock_response.raise_for_status = MagicMock()
        
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(return_value=mock_response)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应成功
        assert response.status_code == 200
        
        # 验证缓存已设置
        cached_value = await test_redis_client.get(cache_key)
        assert cached_value is not None
        
        # 验证 TTL 约为 1 小时（3600 秒）
        ttl = await test_redis_client._client.ttl(cache_key)
        assert 3500 < ttl <= 3600, f"Expected TTL around 3600, got {ttl}"
        
        # 验证缓存内容
        cached_data = json.loads(cached_value)
        assert cached_data["rate"] == "7.26"
        assert "updated_at" in cached_data
    
    @pytest.mark.asyncio
    async def test_exchange_rate_redis_unavailable_degradation(self, test_engine):
        """
        测试 Redis 不可用时的降级策略
        
        验证需求: 10.4
        
        流程：
        1. Redis 不可用
        2. 请求汇率 → 直接调用 CoinGecko API
        3. 验证系统正常运行
        """
        # Mock Redis 不可用
        with patch('api.v1.exchange_rate.get_redis_client') as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.is_connected = False
            mock_redis.get = AsyncMock(return_value=None)
            mock_redis.set = AsyncMock(return_value=False)
            mock_get_redis.return_value = mock_redis
            
            # Mock CoinGecko API
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"tether": {"cny": 7.27}}
            mock_response.raise_for_status = MagicMock()
            
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client.get = AsyncMock(return_value=mock_response)
            
            with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
                
                transport = ASGITransport(app=app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应成功（降级到直接调用 API）
        assert response.status_code == 200
        
        # 验证返回数据
        data = response.json()
        assert data["success"] is True
        assert data["data"]["rate"] == "7.27"
    
    @pytest.mark.asyncio
    async def test_exchange_rate_concurrent_requests(self, test_engine, test_redis_client):
        """
        测试并发请求汇率 API
        
        验证需求: 10.4
        
        流程：
        1. 同时发送多个请求
        2. 验证所有请求都成功
        3. 验证返回的汇率一致
        """
        # 清空缓存
        cache_key = "exchange_rate:usdt_cny"
        await test_redis_client.delete(cache_key)
        
        # Mock CoinGecko API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"tether": {"cny": 7.29}}
        mock_response.raise_for_status = MagicMock()
        
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(return_value=mock_response)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 并发发送 5 个请求
                import asyncio
                tasks = [
                    client.get("/api/v1/exchange-rate/usdt-cny")
                    for _ in range(5)
                ]
                responses = await asyncio.gather(*tasks)
        
        # 验证所有请求都成功
        for response in responses:
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["data"]["rate"] == "7.29"
        
        # 验证缓存已设置
        cached_value = await test_redis_client.get(cache_key)
        assert cached_value is not None
    
    @pytest.mark.asyncio
    async def test_exchange_rate_different_scenarios(self, test_engine, test_redis_client):
        """
        测试汇率 API 的不同场景
        
        验证需求: 10.4
        
        场景：
        1. 正常获取汇率
        2. API 失败返回默认汇率
        3. 缓存命中快速返回
        """
        cache_key = "exchange_rate:usdt_cny"
        
        # 场景 1: 正常获取汇率
        await test_redis_client.delete(cache_key)
        
        mock_response1 = MagicMock()
        mock_response1.status_code = 200
        mock_response1.json.return_value = {"tether": {"cny": 7.30}}
        mock_response1.raise_for_status = MagicMock()
        
        mock_client1 = AsyncMock()
        mock_client1.__aenter__.return_value = mock_client1
        mock_client1.__aexit__.return_value = None
        mock_client1.get = AsyncMock(return_value=mock_response1)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client1):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response1 = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        assert response1.status_code == 200
        assert response1.json()["data"]["rate"] == "7.3"
        
        # 场景 2: 缓存命中
        mock_response2 = MagicMock()
        mock_response2.status_code = 200
        mock_response2.json.return_value = {"tether": {"cny": 9.99}}
        mock_response2.raise_for_status = MagicMock()
        
        mock_client2 = AsyncMock()
        mock_client2.__aenter__.return_value = mock_client2
        mock_client2.__aexit__.return_value = None
        mock_client2.get = AsyncMock(return_value=mock_response2)
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client2):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response2 = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        assert response2.status_code == 200
        # 应该返回缓存的值，而不是 mock 的新值
        assert response2.json()["data"]["rate"] == "7.3"
        
        # 场景 3: 清空缓存，API 失败
        await test_redis_client.delete(cache_key)
        
        mock_client3 = AsyncMock()
        mock_client3.__aenter__.return_value = mock_client3
        mock_client3.__aexit__.return_value = None
        mock_client3.get = AsyncMock(side_effect=Exception("Network error"))
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client3):
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response3 = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        assert response3.status_code == 200
        # 应该返回默认汇率
        assert response3.json()["data"]["rate"] == "7.2"
