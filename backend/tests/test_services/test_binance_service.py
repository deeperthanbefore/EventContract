"""
币安服务测试模块

测试币安 API 集成功能
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from config import settings
from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError


class TestBinanceService:
    """币安服务测试类"""
    
    def test_convert_symbol(self):
        """测试将平台格式转换为币安格式"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 测试 BTC/USDT
        result = service.convert_symbol("BTC/USDT")
        assert result == "BTCUSDT"
        
        # 测试 ETH/USDT
        result = service.convert_symbol("ETH/USDT")
        assert result == "ETHUSDT"
        
        # 测试小写输入（会被转为大写）
        result = service.convert_symbol("btc/usdt")
        assert result == "BTCUSDT"
        
        # 测试平台 TAKER 报价币种转换为 Binance USDT
        result = service.convert_symbol("BTC/TAKER")
        assert result == "BTCUSDT"
        
        result = service.convert_symbol("ETH/TAKER")
        assert result == "ETHUSDT"
        
        # 测试小写 TAKER 输入
        result = service.convert_symbol("bnb/taker")
        assert result == "BNBUSDT"
    
    @pytest.mark.asyncio
    async def test_get_current_price_success(self):
        """测试获取当前价格（成功场景）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        try:
            # 测试获取 BTC/USDT 价格
            price = await service.get_current_price("BTCUSDT")
            
            # 验证返回的是 Decimal 类型
            assert isinstance(price, Decimal)
            
            # 验证价格是正数
            assert price > 0
            
            # BTC 价格应该在合理范围内（假设 1000-200000 USD）
            assert Decimal("1000") < price < Decimal("200000")
            
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_current_price_invalid_symbol(self):
        """测试获取当前价格（无效交易对）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        try:
            # 测试无效的交易对
            with pytest.raises((DataSourceAPIError, Exception)):
                await service.get_current_price("INVALIDPAIR")
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_kline_close_price_success(self):
        """测试获取 K 线收盘价（成功场景）"""
        from services.binance_service import BinanceService
        # 创建新的 BinanceService 实例，确保有新的 httpx client
        service = BinanceService()
        # 强制创建新的 client
        service.client = httpx.AsyncClient(
            base_url=settings.BINANCE_API_BASE_URL,
            timeout=30.0,
            headers={"Content-Type": "application/json"}
        )
        
        try:
            # 使用一个过去的时间点（使用更近的时间以确保有数据）
            end_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
            
            # 测试获取 1 小时 K 线收盘价
            price = await service.get_prev_kline_close_price(source_symbol="BTCUSDT", interval="1h", end_time=end_time)
            
            # 验证返回的是 Decimal 类型
            assert isinstance(price, Decimal)
            
            # 验证价格是正数
            assert price > 0
            
        finally:
            await service.close()
    
    # 这些测试已移至 test_price_service.py，因为 create_price_snapshot 方法已从 BinanceService 移动到 PriceService
    # @pytest.mark.asyncio
    # async def test_create_price_snapshot(self, test_session):
    #     """测试创建价格快照"""
    #     service = BinanceService()
    #     
    #     try:
    #         # 创建价格快照
    #         snapshot = await service.create_price_snapshot(
    #             db=test_session,
    #             symbol="BTCUSDT",
    #             price=Decimal("45000.50"),
    #             source="SOURCE_TICKER",
    #             position_id=None
    #         )
    #         
    #         # 验证快照创建成功
    #         assert snapshot.id is not None
    #         assert snapshot.symbol == "BTCUSDT"
    #         assert snapshot.price == Decimal("45000.50")
    #         assert snapshot.source == "SOURCE_TICKER"
    #         assert snapshot.position_id is None
    #         assert snapshot.timestamp is not None
    #         
    #     finally:
    #         await service.close()
    # 
    # @pytest.mark.asyncio
    # async def test_create_price_snapshot_invalid_source(self, test_session):
    #     """测试创建价格快照（无效来源）"""
    #     service = BinanceService()
    #     
    #     try:
    #         # 测试无效的价格来源
    #         with pytest.raises(ValueError, match="Invalid source"):
    #             await service.create_price_snapshot(
    #                 db=test_session,
    #                 symbol="BTCUSDT",
    #                 price=Decimal("45000.50"),
    #                 source="INVALID_SOURCE",
    #                 position_id=None
    #             )
    #     finally:
    #         await service.close()
    # 
    # @pytest.mark.asyncio
    # async def test_create_price_snapshot_invalid_price(self, test_session):
    #     """测试创建价格快照（无效价格）"""
    #     service = BinanceService()
    #     
    #     try:
    #         # 测试负数价格
    #         with pytest.raises(ValueError, match="Price must be positive"):
    #             await service.create_price_snapshot(
    #                 db=test_session,
    #                 symbol="BTCUSDT",
    #                 price=Decimal("-100.00"),
    #                 source="SOURCE_TICKER",
    #                 position_id=None
    #             )
    #         
    #         # 测试零价格
    #         with pytest.raises(ValueError, match="Price must be positive"):
    #             await service.create_price_snapshot(
    #                 db=test_session,
    #                 symbol="BTCUSDT",
    #                 price=Decimal("0"),
    #                 source="SOURCE_TICKER",
    #                 position_id=None
    #             )
    #     finally:
    #         await service.close()


class TestBinanceServiceWithMock:
    """使用 Mock 的币安服务测试类"""
    
    @pytest.mark.asyncio
    async def test_get_current_price_with_mock_success(self):
        """测试获取当前价格（使用 mock，成功场景）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"symbol": "BTCUSDT", "price": "45000.50"}
        
        try:
            # Mock HTTP 客户端的 get 方法
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # 调用方法
                price = await service.get_current_price("BTCUSDT")
                
                # 验证结果
                assert price == Decimal("45000.50")
                
                # 验证 API 调用参数
                mock_get.assert_called_once_with(
                    "/fapi/v1/ticker/price",
                    params={"symbol": "BTCUSDT"}
                )
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_current_price_with_mock_api_error(self):
        """测试获取当前价格（使用 mock，API 错误）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应（返回错误状态码）
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Invalid symbol"
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # 应该抛出 DataSourceAPIError
                with pytest.raises(DataSourceAPIError, match="Binance API returned status 400"):
                    await service.get_current_price("INVALID")
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_current_price_with_mock_missing_price(self):
        """测试获取当前价格（使用 mock，响应缺少价格字段）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应（缺少 price 字段）
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"symbol": "BTCUSDT"}
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # 应该抛出 PriceDataUnavailableError
                with pytest.raises(PriceDataUnavailableError, match="Price not found"):
                    await service.get_current_price("BTCUSDT")
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_current_price_with_mock_http_error(self):
        """测试获取当前价格（使用 mock，HTTP 错误）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # Mock HTTP 错误
                mock_get.side_effect = httpx.ConnectError("Connection failed")
                
                # 应该抛出 DataSourceAPIError
                with pytest.raises(DataSourceAPIError, match="HTTP error"):
                    await service.get_current_price("BTCUSDT")
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_kline_close_price_with_mock_success(self):
        """测试获取 K 线收盘价（使用 mock，成功场景）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应
        # K 线数据格式：[开盘时间, 开盘价, 最高价, 最低价, 收盘价, 成交量, ...]
        mock_kline_data = [
            [1704110400000, "44000.00", "45000.00", "43500.00", "44800.50", "100.5"],
            [1704114000000, "44800.50", "45500.00", "44500.00", "45200.75", "120.3"]
        ]
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_kline_data
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                end_time = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
                
                # 调用方法
                price = await service.get_prev_kline_close_price(source_symbol="BTCUSDT", interval="1h",
                                                                 end_time=end_time)
                
                # 验证结果（应该返回最后一根 K 线的收盘价）
                assert price == Decimal("45200.75")
                
                # 验证 API 调用参数
                expected_timestamp = int(end_time.timestamp() * 1000)
                mock_get.assert_called_once_with(
                    "/fapi/v1/klines",
                    params={
                        "symbol": "BTCUSDT",
                        "interval": "1h",
                        "endTime": expected_timestamp,
                        "limit": 2
                    }
                )
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_get_kline_close_price_with_mock_no_data(self):
        """测试获取 K 线收盘价（使用 mock，无数据）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应（空数据）
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = []
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                end_time = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
                
                # 应该抛出 PriceDataUnavailableError
                with pytest.raises(PriceDataUnavailableError, match="No kline data found"):
                    await service.get_prev_kline_close_price(source_symbol="BTCUSDT", interval="1h", end_time=end_time)
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_retry_mechanism_success_after_failure(self):
        """测试重试机制（第一次失败，第二次成功）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        mock_success_response = MagicMock()
        mock_success_response.status_code = 200
        mock_success_response.json.return_value = {"symbol": "BTCUSDT", "price": "45000.50"}
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # 第一次调用返回错误，第二次调用成功
                mock_get.side_effect = [
                    mock_error_response,
                    mock_success_response
                ]
                
                # 调用方法（应该重试并成功）
                price = await service.get_current_price("BTCUSDT")
                
                # 验证结果
                assert price == Decimal("45000.50")
                
                # 验证调用了 2 次（第一次失败，第二次成功）
                assert mock_get.call_count == 2
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_retry_mechanism_all_attempts_fail(self):
        """测试重试机制（所有尝试都失败）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应（始终返回错误）
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # 所有调用都返回错误
                mock_get.return_value = mock_error_response
                
                # 应该在 3 次重试后抛出异常
                with pytest.raises(DataSourceAPIError):
                    await service.get_current_price("BTCUSDT")
                
                # 验证调用了 3 次（最多重试 3 次）
                assert mock_get.call_count == 3
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_retry_mechanism_http_error(self):
        """测试重试机制（HTTP 连接错误）"""
        from services.binance_service import BinanceService
        service = BinanceService()
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # 模拟 HTTP 连接错误
                mock_get.side_effect = httpx.ConnectError("Connection failed")
                
                # 应该在 3 次重试后抛出异常
                with pytest.raises(DataSourceAPIError):
                    await service.get_current_price("BTCUSDT")
                
                # 验证调用了 3 次（最多重试 3 次）
                assert mock_get.call_count == 3
        finally:
            await service.close()
