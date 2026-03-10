"""
汇率 API 端点测试

测试 /api/v1/exchange-rate/usdt-cny 端点
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response
from unittest.mock import AsyncMock, patch, PropertyMock, MagicMock
import json

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app


class TestExchangeRateAPI:
    """汇率 API 测试类"""
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_success(self, test_engine):
        """
        测试成功获取汇率
        
        **Property 12: 汇率 API 响应格式**
        **Validates: Requirements 8.3**
        
        验证需求: 8.1, 8.2, 8.3
        """
        # Mock CoinGecko API 返回汇率
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"tether": {"cny": 7.25}}
        mock_response.raise_for_status = MagicMock()
        
        # Mock httpx.AsyncClient 的上下文管理器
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
        
        # 验证响应格式
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        
        # 验证响应数据包含必需字段
        rate_data = data["data"]
        assert "rate" in rate_data
        assert "updated_at" in rate_data
        
        # 验证汇率值
        assert rate_data["rate"] == "7.25"
        
        # 验证 updated_at 是 ISO 8601 格式
        assert "T" in rate_data["updated_at"]
        assert rate_data["updated_at"].endswith("Z") or "+" in rate_data["updated_at"]
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_api_failure(self, test_engine):
        """
        测试 CoinGecko API 失败时返回默认汇率
        
        **Property 13: 汇率 API 失败降级**
        **Validates: Requirements 8.4**
        
        验证需求: 8.4
        """
        # Mock CoinGecko API 失败
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock(side_effect=Exception("API Error"))
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应状态码（应该成功，返回默认汇率）
        assert response.status_code == 200
        
        # 验证响应格式
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        
        # 验证返回默认汇率 7.2
        rate_data = data["data"]
        assert rate_data["rate"] == "7.2"
        assert "updated_at" in rate_data
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_price_unavailable(self, test_engine):
        """
        测试价格数据不可用时返回默认汇率
        
        验证需求: 8.4
        """
        # Mock CoinGecko API 返回错误格式
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}  # 空数据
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
        
        # 验证返回默认汇率
        data = response.json()
        assert data["data"]["rate"] == "7.2"
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_cache_hit(self, test_engine, test_redis_client):
        """
        测试汇率缓存功能（缓存命中）
        
        验证需求: 8.5
        """
        # 预先设置缓存
        cache_key = "exchange_rate:usdt_cny"
        cached_data = {
            "rate": "7.30",
            "updated_at": "2024-01-15T10:00:00Z"
        }
        await test_redis_client.set(cache_key, json.dumps(cached_data), 3600)
        
        # Mock httpx.AsyncClient，验证不会调用
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get = AsyncMock()
        
        with patch('api.v1.exchange_rate.httpx.AsyncClient', return_value=mock_client):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
            
            # 验证没有调用 CoinGecko API（缓存命中）
            mock_client.get.assert_not_called()
        
        # 验证返回缓存数据
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["rate"] == "7.30"
        assert data["data"]["updated_at"] == "2024-01-15T10:00:00Z"
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_cache_miss(self, test_engine, test_redis_client):
        """
        测试汇率缓存功能（缓存未命中）
        
        验证需求: 8.5
        """
        # 确保缓存为空
        cache_key = "exchange_rate:usdt_cny"
        await test_redis_client.delete(cache_key)
        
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
        
        # 验证调用了 CoinGecko API
        mock_client.get.assert_called_once()
        
        # 验证响应
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["rate"] == "7.28"
        
        # 验证数据已缓存
        cached_value = await test_redis_client.get(cache_key)
        assert cached_value is not None
        cached_data = json.loads(cached_value)
        assert cached_data["rate"] == "7.28"
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_redis_unavailable(self, test_engine):
        """
        测试 Redis 不可用时的降级策略
        
        验证需求: 8.5
        """
        # Mock Redis 客户端不可用
        with patch('api.v1.exchange_rate.RedisClient.is_connected', new_callable=PropertyMock) as mock_is_connected:
            mock_is_connected.return_value = False
            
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
        
        # 验证响应成功（降级到直接调用 API）
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["rate"] == "7.26"
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_response_format(self, test_engine):
        """
        测试响应格式符合规范
        
        验证需求: 8.3
        """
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
        
        # 验证响应格式
        assert response.status_code == 200
        data = response.json()
        
        # 验证顶层结构
        assert "success" in data
        assert "data" in data
        assert data["success"] is True
        
        # 验证数据结构
        rate_data = data["data"]
        assert isinstance(rate_data, dict)
        
        # 验证必需字段
        required_fields = ["rate", "updated_at"]
        for field in required_fields:
            assert field in rate_data, f"Missing field: {field}"
        
        # 验证字段类型
        assert isinstance(rate_data["rate"], str)
        assert isinstance(rate_data["updated_at"], str)
        
        # 验证汇率值可以转换为数字
        rate_value = float(rate_data["rate"])
        assert rate_value > 0
    
    @pytest.mark.asyncio
    async def test_get_usdt_cny_rate_cache_ttl(self, test_engine, test_redis_client):
        """
        测试缓存 TTL 设置正确（1 小时）
        
        验证需求: 8.5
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
                response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应成功
        assert response.status_code == 200
        
        # 验证缓存已设置且 TTL 约为 1 小时（3600 秒）
        # 注意：由于执行时间，TTL 可能略小于 3600
        ttl = await test_redis_client._client.ttl(cache_key)
        assert 3500 < ttl <= 3600, f"Expected TTL around 3600, got {ttl}"



class TestExchangeRateIntegration:
    """汇率 API 集成测试（真实 API 调用）"""
    
    @pytest.mark.asyncio
    async def test_coingecko_api_real_call(self):
        """
        测试 CoinGecko API 真实调用
        
        验证 CoinGecko API 是否真的支持获取 USDT 的 CNY 价格
        """
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.coingecko.com/api/v3/simple/price",
                    params={
                        "ids": "tether",
                        "vs_currencies": "cny"
                    }
                )
                response.raise_for_status()
                
                data = response.json()
                
                # 验证响应格式
                assert "tether" in data, "CoinGecko API 未返回 tether 数据"
                assert "cny" in data["tether"], "CoinGecko API 未返回 CNY 价格"
                
                # 验证汇率值合理
                rate = data["tether"]["cny"]
                assert isinstance(rate, (int, float)), f"汇率值类型错误: {type(rate)}"
                assert 5.0 < rate < 10.0, f"汇率值不合理: {rate}（预期 5-10 之间）"
                
                print(f"✅ CoinGecko API 测试通过，当前 USDT/CNY 汇率: {rate}")
                
        except Exception as e:
            pytest.fail(f"❌ CoinGecko API 调用失败: {e}")
    
    @pytest.mark.asyncio
    async def test_exchange_rate_endpoint_real_call(self, test_engine):
        """
        测试汇率端点真实调用（不使用 mock）
        
        验证端点能够真正从 CoinGecko 获取数据
        """
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/exchange-rate/usdt-cny")
        
        # 验证响应成功
        assert response.status_code == 200
        
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        
        rate_data = data["data"]
        assert "rate" in rate_data
        assert "updated_at" in rate_data
        
        # 验证汇率值合理
        rate = float(rate_data["rate"])
        assert 5.0 < rate < 10.0, f"汇率值不合理: {rate}（预期 5-10 之间）"
        
        print(f"✅ 汇率端点测试通过，当前 USDT/CNY 汇率: {rate}")


class TestBinanceAPIValidation:
    """币安 API 验证测试（用于验证交易对是否存在）"""
    
    @pytest.mark.asyncio
    async def test_binance_usdtcny_not_supported(self):
        """
        验证币安 API 不支持 USDTCNY 交易对
        
        这个测试用于记录为什么我们不使用币安 API 获取汇率
        """
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.binance.com/api/v3/ticker/price",
                    params={"symbol": "USDTCNY"}
                )
                
                # 如果返回 400，说明交易对不存在
                if response.status_code == 400:
                    error_data = response.json()
                    assert error_data.get("code") == -1121, "错误码不是 -1121"
                    assert "Invalid symbol" in error_data.get("msg", ""), "错误信息不包含 Invalid symbol"
                    print("✅ 确认币安 API 不支持 USDTCNY 交易对")
                else:
                    # 如果成功了，说明币安现在支持了这个交易对
                    pytest.fail(
                        f"⚠️ 币安 API 现在支持 USDTCNY 了！"
                        f"状态码: {response.status_code}, 响应: {response.text}"
                    )
                    
        except httpx.HTTPError as e:
            # 网络错误等，跳过测试
            pytest.skip(f"无法连接币安 API: {e}")
    
    @pytest.mark.asyncio
    async def test_binance_supported_pairs(self):
        """
        测试币安支持的 USDT 相关交易对
        
        验证币安支持哪些 USDT 相关的交易对
        """
        import httpx
        
        test_pairs = [
            "BTCUSDT",   # BTC/USDT - 应该支持
            "ETHUSDT",   # ETH/USDT - 应该支持
            "USDTCNY",   # USDT/CNY - 不支持
            "BUSDUSDT",  # BUSD/USDT - 可能支持
        ]
        
        results = {}
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                for pair in test_pairs:
                    try:
                        response = await client.get(
                            "https://api.binance.com/api/v3/ticker/price",
                            params={"symbol": pair}
                        )
                        
                        if response.status_code == 200:
                            data = response.json()
                            results[pair] = f"✅ 支持（价格: {data.get('price')}）"
                        else:
                            results[pair] = f"❌ 不支持（状态码: {response.status_code}）"
                            
                    except Exception as e:
                        results[pair] = f"❌ 错误: {e}"
                
                # 打印结果
                print("\n币安 API 交易对支持情况：")
                for pair, status in results.items():
                    print(f"  {pair}: {status}")
                
                # 验证 USDTCNY 不支持
                assert "❌" in results.get("USDTCNY", ""), "USDTCNY 应该不被支持"
                
        except httpx.HTTPError as e:
            pytest.skip(f"无法连接币安 API: {e}")
