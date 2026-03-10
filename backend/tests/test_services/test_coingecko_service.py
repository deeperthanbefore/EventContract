"""
CoinGeckoService 服务层单元测试

测试 CoinGecko API 服务的功能
"""
import pytest
from unittest.mock import AsyncMock, patch
import httpx

import sys
sys.path.insert(0, '/app')

from services.coingecko_service import CoinGeckoService


class TestCoinGeckoService:
    """CoinGeckoService 测试类"""
    
    @pytest.fixture
    def coingecko_service(self):
        """创建 CoinGecko 服务实例"""
        return CoinGeckoService()
    
    @pytest.mark.asyncio
    async def test_get_top_coins_success(self, coingecko_service: CoinGeckoService):
        """
        测试获取热门币种（成功）
        
        验证需求: 5.2
        """
        # Mock API 响应
        mock_response_data = [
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
            mock_response.json = lambda: mock_response_data  # json() 是同步方法
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 调用服务
            result = await coingecko_service.get_top_coins(limit=2)
        
        # 验证结果
        assert len(result) == 2
        assert result[0]["symbol"] == "BTC"  # 映射后的符号
        assert result[0]["name"] == "Bitcoin"
        assert result[0]["current_price"] == 50000.0
        assert result[1]["symbol"] == "ETH"
        assert result[1]["name"] == "Ethereum"
    
    @pytest.mark.asyncio
    async def test_get_top_coins_timeout(self, coingecko_service: CoinGeckoService):
        """
        测试获取热门币种（超时）
        
        验证需求: 5.3
        """
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock 抛出超时异常
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(side_effect=httpx.TimeoutException("Request timeout"))
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 验证抛出超时异常
            with pytest.raises(httpx.TimeoutException):
                await coingecko_service.get_top_coins(limit=10)
    
    @pytest.mark.asyncio
    async def test_get_top_coins_http_error(self, coingecko_service: CoinGeckoService):
        """
        测试获取热门币种（HTTP 错误）
        
        验证需求: 5.3
        """
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock 抛出 HTTP 错误
            def raise_error():
                raise httpx.HTTPStatusError("API Error", request=AsyncMock(), response=AsyncMock())
            
            mock_response = AsyncMock()
            mock_response.raise_for_status = raise_error
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 验证抛出 HTTP 错误
            with pytest.raises(httpx.HTTPStatusError):
                await coingecko_service.get_top_coins(limit=10)
    
    def test_map_symbol_to_chain_taker(self, coingecko_service: CoinGeckoService):
        """
        测试币种符号映射（TAKER 平台币）
        
        验证需求: 5.2
        """
        chain_id, token_address = coingecko_service.map_symbol_to_chain("TAKER")
        
        assert chain_id == 0
        assert token_address is None
    
    def test_map_symbol_to_chain_eth(self, coingecko_service: CoinGeckoService):
        """
        测试币种符号映射（ETH）
        
        验证需求: 5.2
        """
        chain_id, token_address = coingecko_service.map_symbol_to_chain("ETH")
        
        assert chain_id == 1
        assert token_address == "0x0"
    
    def test_map_symbol_to_chain_usdt(self, coingecko_service: CoinGeckoService):
        """
        测试币种符号映射（USDT）
        
        验证需求: 5.2
        """
        chain_id, token_address = coingecko_service.map_symbol_to_chain("USDT")
        
        assert chain_id == 1
        assert token_address == "0xdac17f958d2ee523a2206206994597c13d831ec7"
    
    def test_map_symbol_to_chain_case_insensitive(self, coingecko_service: CoinGeckoService):
        """
        测试币种符号映射（不区分大小写）
        
        验证需求: 5.2
        """
        # 测试小写
        chain_id1, token_address1 = coingecko_service.map_symbol_to_chain("eth")
        assert chain_id1 == 1
        assert token_address1 == "0x0"
        
        # 测试混合大小写
        chain_id2, token_address2 = coingecko_service.map_symbol_to_chain("EtH")
        assert chain_id2 == 1
        assert token_address2 == "0x0"
    
    def test_map_symbol_to_chain_unknown(self, coingecko_service: CoinGeckoService):
        """
        测试币种符号映射（未知币种，默认 Ethereum）
        
        验证需求: 5.2
        """
        chain_id, token_address = coingecko_service.map_symbol_to_chain("UNKNOWN")
        
        # 默认返回 Ethereum 主网
        assert chain_id == 1
        assert token_address is None
    
    def test_get_taker_coin_data(self, coingecko_service: CoinGeckoService):
        """
        测试获取 TAKER 平台币数据
        
        验证需求: 5.2
        """
        taker_data = coingecko_service.get_taker_coin_data()
        
        # 验证 TAKER 数据结构
        assert taker_data["id"] == "taker"
        assert taker_data["symbol"] == "TAKER"
        assert taker_data["name"] == "TAKER Token"
        assert "image" in taker_data
        assert taker_data["current_price"] == 1.0
        assert taker_data["price_change_percentage_24h"] == 0.0
        assert taker_data["market_cap"] == 0
    
    @pytest.mark.asyncio
    async def test_get_top_coins_symbol_mapping(self, coingecko_service: CoinGeckoService):
        """
        测试获取热门币种时的符号映射
        
        验证需求: 5.2
        """
        # Mock API 响应，包含需要映射的币种
        mock_response_data = [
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
                "id": "unknown-coin",
                "symbol": "unk",
                "name": "Unknown Coin",
                "image": "https://example.com/unk.png",
                "current_price": 1.0,
                "price_change_percentage_24h": 0.0,
                "market_cap": 1000000
            }
        ]
        
        with patch('services.coingecko_service.httpx.AsyncClient') as mock_client:
            # 配置 mock
            mock_response = AsyncMock()
            mock_response.json = lambda: mock_response_data  # json() 是同步方法
            mock_response.raise_for_status = lambda: None
            
            mock_client_instance = AsyncMock()
            mock_client_instance.get = AsyncMock(return_value=mock_response)
            mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
            mock_client_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_client_instance
            
            # 调用服务
            result = await coingecko_service.get_top_coins(limit=2)
        
        # 验证符号映射
        assert result[0]["symbol"] == "BTC"  # bitcoin -> BTC
        assert result[1]["symbol"] == "UNK"  # 未知币种，使用原始符号的大写


class TestCoinGeckoServiceCache:
    """CoinGeckoService 缓存功能测试类"""
    
    @pytest.fixture
    def mock_redis_client(self):
        """创建 Mock Redis 客户端"""
        mock_redis = AsyncMock()
        mock_redis.is_connected = True
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.set = AsyncMock(return_value=True)
        mock_redis.delete = AsyncMock(return_value=True)
        return mock_redis
    
    @pytest.fixture
    def coingecko_service_with_cache(self, mock_redis_client):
        """创建带缓存的 CoinGecko 服务实例"""
        return CoinGeckoService(redis_client=mock_redis_client)
    
    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached_data(self, coingecko_service_with_cache: CoinGeckoService, mock_redis_client):
        """
        测试缓存命中场景
        
        **Property 2: 缓存命中返回**
        **Validates: Requirements 2.3**
        
        验证当缓存命中时，直接返回缓存数据，不调用 API
        """
        # 准备缓存数据
        cached_data = [
            {
                "id": "bitcoin",
                "symbol": "BTC",
                "name": "Bitcoin",
                "image": "https://example.com/btc.png",
                "current_price": 50000.0,
                "price_change_percentage_24h": 2.5,
                "market_cap": 1000000000000
            }
        ]
        
        # Mock Redis 返回缓存数据
        import json
        mock_redis_client.get = AsyncMock(return_value=json.dumps(cached_data))
        
        # 调用服务
        result = await coingecko_service_with_cache.get_top_coins(limit=10)
        
        # 验证返回缓存数据
        assert result == cached_data
        
        # 验证调用了 Redis get
        mock_redis_client.get.assert_called_once_with("coingecko:top_coins:10")
        
        # 验证没有调用 set（因为是缓存命中）
        mock_redis_client.set.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_cache_miss_calls_api_and_stores(self, coingecko_service_with_cache: CoinGeckoService, mock_redis_client):
        """
        测试缓存未命中场景
        
        **Property 3: 缓存未命中降级**
        **Validates: Requirements 2.4, 2.5**
        
        验证当缓存未命中时，调用 API 并存储到缓存
        """
        # Mock Redis 返回 None（缓存未命中）
        mock_redis_client.get = AsyncMock(return_value=None)
        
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
            
            # 调用服务
            result = await coingecko_service_with_cache.get_top_coins(limit=10)
        
        # 验证返回 API 数据
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC"
        
        # 验证调用了 Redis get
        mock_redis_client.get.assert_called_once_with("coingecko:top_coins:10")
        
        # 验证调用了 Redis set 存储数据
        mock_redis_client.set.assert_called_once()
        call_args = mock_redis_client.set.call_args
        assert call_args[0][0] == "coingecko:top_coins:10"  # key
        assert call_args[0][2] == 86400  # TTL
    
    @pytest.mark.asyncio
    async def test_force_refresh_bypasses_cache(self, coingecko_service_with_cache: CoinGeckoService, mock_redis_client):
        """
        测试强制刷新场景
        
        **Property 1: 缓存优先策略**
        **Validates: Requirements 2.2**
        
        验证 force_refresh=True 时跳过缓存，直接调用 API
        """
        # Mock API 响应
        mock_api_data = [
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
            
            # 调用服务（强制刷新）
            result = await coingecko_service_with_cache.get_top_coins(limit=10, force_refresh=True)
        
        # 验证返回 API 数据
        assert len(result) == 1
        assert result[0]["symbol"] == "ETH"
        
        # 验证没有调用 Redis get（跳过缓存）
        mock_redis_client.get.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_redis_unavailable_degrades_to_api(self):
        """
        测试 Redis 不可用时的降级
        
        **Property 3: 缓存未命中降级**
        **Validates: Requirements 2.4, 2.5**
        
        验证当 Redis 不可用时，系统降级到直接调用 API
        """
        # 创建没有 Redis 客户端的服务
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
            
            # 调用服务
            result = await service.get_top_coins(limit=10)
        
        # 验证返回 API 数据
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC"
    
    @pytest.mark.asyncio
    async def test_serialization_failure_skips_cache(self, coingecko_service_with_cache: CoinGeckoService, mock_redis_client):
        """
        测试序列化失败的处理
        
        验证当序列化失败时，跳过缓存存储但仍返回数据
        """
        # Mock Redis 返回 None（缓存未命中）
        mock_redis_client.get = AsyncMock(return_value=None)
        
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
            
            # Mock 序列化函数抛出异常
            with patch('services.coingecko_service._json_dumps', side_effect=TypeError("Cannot serialize")):
                # 调用服务
                result = await coingecko_service_with_cache.get_top_coins(limit=10)
        
        # 验证仍然返回 API 数据
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC"
    
    @pytest.mark.asyncio
    async def test_deserialization_failure_deletes_cache(self, coingecko_service_with_cache: CoinGeckoService, mock_redis_client):
        """
        测试反序列化失败的处理
        
        验证当反序列化失败时，删除损坏的缓存并调用 API
        """
        # Mock Redis 返回损坏的数据
        mock_redis_client.get = AsyncMock(return_value="invalid json data")
        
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
            
            # 调用服务
            result = await coingecko_service_with_cache.get_top_coins(limit=10)
        
        # 验证返回 API 数据
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC"
        
        # 验证调用了 delete 删除损坏的缓存
        mock_redis_client.delete.assert_called_once_with("coingecko:top_coins:10")
