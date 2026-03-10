"""
端到端缓存流程集成测试

测试完整的缓存流程：
1. 首次请求 → 缓存未命中 → 调用 API → 存储缓存
2. 第二次请求 → 缓存命中 → 返回缓存数据
3. 缓存过期后 → 缓存未命中 → 重新调用 API

验证需求: 10.1, 10.2, 10.3
"""
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
import json
import asyncio

import sys
sys.path.insert(0, '/app')

from services.coingecko_service import CoinGeckoService
from redis_client import RedisClient


class TestCacheFlowIntegration:
    """端到端缓存流程集成测试"""
    
    @pytest_asyncio.fixture
    async def redis_client_for_test(self):
        """创建测试用 Redis 客户端"""
        client = RedisClient()
        await client.connect()
        
        # 清理测试数据
        await client.delete_pattern("test:*")
        
        yield client
        
        # 清理
        await client.delete_pattern("test:*")
        await client.close()
    
    @pytest.mark.asyncio
    async def test_complete_cache_flow(self, redis_client_for_test):
        """
        测试完整的缓存流程
        
        验证需求: 10.1, 10.2
        
        流程：
        1. 首次请求 → 缓存未命中 → 调用 API → 存储缓存
        2. 第二次请求 → 缓存命中 → 返回缓存数据
        3. 验证两次返回的数据一致
        """
        # 创建带缓存的服务
        service = CoinGeckoService(redis_client=redis_client_for_test)
        
        # Mock API 响应
        mock_api_data = [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "image": "https://example.com/btc.png",
                "current_price": 50000.0,
                "price_change_percentage_24h": 2.5,
                "market_cap": 1000000000000
            },
            {
                "id": "ethereum",
                "symbol": "eth",
                "name": "Ethereum",
                "image": "https://example.com/eth.png",
                "current_price": 3000.0,
                "price_change_percentage_24h": -1.2,
                "market_cap": 500000000000
            }
        ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_response = AsyncMock()
            mock_response.json = lambda: mock_api_data
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 第一次请求（缓存未命中）
            result1 = await service.get_top_coins(limit=10)
            
            # 验证调用了 API
            assert mock_client_instance.get.call_count == 1
            
            # 验证返回数据
            assert len(result1) == 2
            assert result1[0]["symbol"] == "BTC"
            assert result1[1]["symbol"] == "ETH"
            
            # 验证数据已缓存
            cache_key = "coingecko:top_coins:10"
            cached_value = await redis_client_for_test.get(cache_key)
            assert cached_value is not None
            
            # 第二次请求（缓存命中）
            result2 = await service.get_top_coins(limit=10)
            
            # 验证没有再次调用 API
            assert mock_client_instance.get.call_count == 1  # 仍然是 1 次
            
            # 验证返回的数据与第一次一致
            assert result2 == result1
    
    @pytest.mark.asyncio
    async def test_cache_expiration_flow(self, redis_client_for_test):
        """
        测试缓存过期流程
        
        验证需求: 10.2
        
        流程：
        1. 首次请求 → 存储缓存（TTL 很短）
        2. 等待缓存过期
        3. 再次请求 → 缓存未命中 → 重新调用 API
        """
        # 创建带缓存的服务
        service = CoinGeckoService(redis_client=redis_client_for_test)
        
        # 临时修改 TTL 为 2 秒（用于测试）
        original_ttl = service.CACHE_TTL
        service.CACHE_TTL = 2
        
        try:
            # Mock API 响应
            mock_api_data = [
                {
                    "id": "bitcoin",
                    "symbol": "btc",
                    "name": "Bitcoin",
                    "image": "https://example.com/btc.png",
                    "current_price": 50000.0,
                    "price_change_percentage_24h": 2.5,
                    "market_cap": 1000000000000
                }
            ]
            
            with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
                # 配置 mock
                mock_response = AsyncMock()
                mock_response.json = lambda: mock_api_data
                mock_response.raise_for_status = lambda: None
                
                mock_client_instance = AsyncMock()
                mock_client_instance.get = AsyncMock(return_value=mock_response)
                mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
                mock_client_instance.__aexit__ = AsyncMock(return_value=None)
                mock_client.return_value = mock_client_instance
                
                # 第一次请求
                result1 = await service.get_top_coins(limit=5)
                assert mock_client_instance.get.call_count == 1
                
                # 验证缓存存在
                cache_key = "coingecko:top_coins:5"
                cached_value = await redis_client_for_test.get(cache_key)
                assert cached_value is not None
                
                # 等待缓存过期（3 秒，确保过期）
                await asyncio.sleep(3)
                
                # 验证缓存已过期
                cached_value_after = await redis_client_for_test.get(cache_key)
                assert cached_value_after is None
                
                # 第二次请求（缓存已过期）
                result2 = await service.get_top_coins(limit=5)
                
                # 验证再次调用了 API
                assert mock_client_instance.get.call_count == 2
                
                # 验证返回数据
                assert len(result2) == 1
                assert result2[0]["symbol"] == "BTC"
        
        finally:
            # 恢复原始 TTL
            service.CACHE_TTL = original_ttl
    
    @pytest.mark.asyncio
    async def test_different_limits_different_caches(self, redis_client_for_test):
        """
        测试不同 limit 参数使用不同的缓存
        
        验证需求: 10.1
        
        流程：
        1. 请求 limit=5 → 缓存到 key1
        2. 请求 limit=10 → 缓存到 key2
        3. 验证两个缓存键不同且都存在
        """
        # 创建带缓存的服务
        service = CoinGeckoService(redis_client=redis_client_for_test)
        
        # Mock API 响应
        def mock_api_response(limit):
            return [
                {
                    "id": f"coin{i}",
                    "symbol": f"coin{i}",
                    "name": f"Coin {i}",
                    "image": f"https://example.com/coin{i}.png",
                    "current_price": 100.0 * i,
                    "price_change_percentage_24h": 1.0,
                    "market_cap": 1000000 * i
                }
                for i in range(1, limit + 1)
            ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_client_instance = AsyncMock()
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 请求 limit=5
            mock_response1 = AsyncMock()
            mock_response1.json = lambda: mock_api_response(5)
            mock_response1.raise_for_status = lambda: None
            mock_client_instance.get = AsyncMock(return_value=mock_response1)
            
            result1 = await service.get_top_coins(limit=5)
            assert len(result1) == 5
            
            # 请求 limit=10
            mock_response2 = AsyncMock()
            mock_response2.json = lambda: mock_api_response(10)
            mock_response2.raise_for_status = lambda: None
            mock_client_instance.get = AsyncMock(return_value=mock_response2)
            
            result2 = await service.get_top_coins(limit=10)
            assert len(result2) == 10
            
            # 验证两个缓存键都存在
            cache_key1 = "coingecko:top_coins:5"
            cache_key2 = "coingecko:top_coins:10"
            
            cached_value1 = await redis_client_for_test.get(cache_key1)
            cached_value2 = await redis_client_for_test.get(cache_key2)
            
            assert cached_value1 is not None
            assert cached_value2 is not None
            
            # 验证缓存内容不同
            data1 = json.loads(cached_value1)
            data2 = json.loads(cached_value2)
            
            assert len(data1) == 5
            assert len(data2) == 10
    
    @pytest.mark.asyncio
    async def test_force_refresh_bypasses_cache(self, redis_client_for_test):
        """
        测试强制刷新绕过缓存
        
        验证需求: 10.2
        
        流程：
        1. 首次请求 → 存储缓存
        2. 强制刷新请求 → 跳过缓存，调用 API
        3. 验证 API 被调用两次
        """
        # 创建带缓存的服务
        service = CoinGeckoService(redis_client=redis_client_for_test)
        
        # Mock API 响应
        mock_api_data = [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "image": "https://example.com/btc.png",
                "current_price": 50000.0,
                "price_change_percentage_24h": 2.5,
                "market_cap": 1000000000000
            }
        ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_response = AsyncMock()
            mock_response.json = lambda: mock_api_data
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 第一次请求
            result1 = await service.get_top_coins(limit=10)
            assert mock_client_instance.get.call_count == 1
            
            # 验证缓存存在
            cache_key = "coingecko:top_coins:10"
            cached_value = await redis_client_for_test.get(cache_key)
            assert cached_value is not None
            
            # 强制刷新请求
            result2 = await service.get_top_coins(limit=10, force_refresh=True)
            
            # 验证再次调用了 API
            assert mock_client_instance.get.call_count == 2
            
            # 验证返回数据
            assert result2 == result1
    
    @pytest.mark.asyncio
    async def test_redis_failure_degrades_gracefully(self):
        """
        测试 Redis 不可用时的优雅降级
        
        验证需求: 10.3
        
        流程：
        1. Redis 不可用
        2. 请求数据 → 直接调用 API
        3. 验证系统正常运行
        """
        # 创建没有 Redis 的服务
        service = CoinGeckoService(redis_client=None)
        
        # Mock API 响应
        mock_api_data = [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "image": "https://example.com/btc.png",
                "current_price": 50000.0,
                "price_change_percentage_24h": 2.5,
                "market_cap": 1000000000000
            }
        ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_response = AsyncMock()
            mock_response.json = lambda: mock_api_data
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 请求数据
            result = await service.get_top_coins(limit=10)
            
            # 验证调用了 API
            assert mock_client_instance.get.call_count == 1
            
            # 验证返回数据
            assert len(result) == 1
            assert result[0]["symbol"] == "BTC"
            
            # 再次请求（没有缓存，应该再次调用 API）
            result2 = await service.get_top_coins(limit=10)
            
            # 验证再次调用了 API
            assert mock_client_instance.get.call_count == 2
    
    @pytest.mark.asyncio
    async def test_cache_serialization_round_trip(self, redis_client_for_test):
        """
        测试缓存序列化和反序列化的完整性
        
        验证需求: 10.1
        
        流程：
        1. 请求数据 → 序列化存储到缓存
        2. 再次请求 → 从缓存反序列化
        3. 验证数据完整性
        """
        # 创建带缓存的服务
        service = CoinGeckoService(redis_client=redis_client_for_test)
        
        # Mock API 响应（包含各种数据类型）
        mock_api_data = [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "image": "https://example.com/btc.png",
                "current_price": 50000.123,  # 浮点数
                "price_change_percentage_24h": -2.567,  # 负数
                "market_cap": 1000000000000  # 大整数
            },
            {
                "id": "ethereum",
                "symbol": "eth",
                "name": "Ethereum (测试中文)",  # 包含中文
                "image": "https://example.com/eth.png?param=value&other=123",  # 包含特殊字符
                "current_price": 0.0001,  # 小数
                "price_change_percentage_24h": 0.0,  # 零
                "market_cap": 0  # 零
            }
        ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_response = AsyncMock()
            mock_response.json = lambda: mock_api_data
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 第一次请求（存储到缓存）
            result1 = await service.get_top_coins(limit=10)
            
            # 第二次请求（从缓存读取）
            result2 = await service.get_top_coins(limit=10)
            
            # 验证数据完整性
            assert len(result2) == 2
            
            # 验证第一个币种
            assert result2[0]["id"] == "bitcoin"
            assert result2[0]["symbol"] == "BTC"
            assert result2[0]["name"] == "Bitcoin"
            assert result2[0]["current_price"] == 50000.123
            assert result2[0]["price_change_percentage_24h"] == -2.567
            assert result2[0]["market_cap"] == 1000000000000
            
            # 验证第二个币种（包含特殊字符和中文）
            assert result2[1]["id"] == "ethereum"
            assert result2[1]["symbol"] == "ETH"
            assert "测试中文" in result2[1]["name"]
            assert "param=value" in result2[1]["image"]
            assert result2[1]["current_price"] == 0.0001
            assert result2[1]["price_change_percentage_24h"] == 0.0
            assert result2[1]["market_cap"] == 0
