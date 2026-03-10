"""
币安服务属性测试模块

使用 Hypothesis 进行基于属性的测试
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from hypothesis import given, strategies as st, settings

from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError

# 配置 Hypothesis 设置
settings.register_profile("ci", max_examples=100)
settings.load_profile("ci")


# 定义策略：生成有效的交易对符号
valid_symbols_strategy = st.sampled_from([
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "ADAUSDT", "DOGEUSDT",
    "XRPUSDT", "DOTUSDT", "LINKUSDT", "SOLUSDT", "AVAXUSDT"
])


# 定义策略：生成有效的价格（正数，最多 8 位小数）
valid_price_strategy = st.decimals(
    min_value=Decimal("0.00000001"),
    max_value=Decimal("1000000.00"),
    places=8
)


class TestBinanceServiceProperties:
    """币安服务属性测试类"""
    
    @given(symbol=valid_symbols_strategy)
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_open_price_retrieval(self, symbol):
        """
        **Feature: instant-contract-trading, Property 2: 开仓价格获取**
        
        对于任意有效的创建持仓请求，系统应该从币安 API 获取当前市场价格作为开仓价格
        
        **验证需求: 1.6**
        
        属性：
        1. 对于任意有效的交易对符号，get_current_price 应该返回一个正数价格
        2. 返回的价格应该是 Decimal 类型
        3. 价格应该在合理范围内（大于 0）
        4. 多次调用应该返回价格（可能不同，但都是有效的）
        """
        import httpx
        from config import settings
        from services.binance_service import BinanceService
        
        service = BinanceService()
        # 强制创建新的 httpx client，避免使用已关闭的 client
        service.client = httpx.AsyncClient(
            base_url=settings.BINANCE_API_BASE_URL,
            timeout=30.0,
            headers={"Content-Type": "application/json"}
        )
        
        try:
            # 调用 get_current_price 获取价格
            price = await service.get_current_price(symbol)
            
            # 属性 1: 返回的价格应该是 Decimal 类型
            assert isinstance(price, Decimal), \
                f"Price should be Decimal, got {type(price)}"
            
            # 属性 2: 价格应该是正数
            assert price > 0, \
                f"Price should be positive, got {price}"
            
            # 属性 3: 价格应该在合理范围内
            # 加密货币价格通常在 0.00000001 到 1,000,000 之间
            assert Decimal("0.00000001") <= price <= Decimal("1000000"), \
                f"Price {price} is outside reasonable range"
            
            # 属性 4: 价格应该有有限的精度（不超过 8 位小数）
            # 币安 API 通常返回最多 8 位小数
            price_str = str(price)
            if '.' in price_str:
                decimal_places = len(price_str.split('.')[1])
                assert decimal_places <= 8, \
                    f"Price has too many decimal places: {decimal_places}"
            
        finally:
            await service.close()
    
    @given(
        symbol=valid_symbols_strategy,
        mock_price=valid_price_strategy
    )
    @settings(max_examples=50, deadline=None)
    @pytest.mark.asyncio
    async def test_property_price_consistency_with_mock(self, symbol, mock_price):
        """
        **Feature: instant-contract-trading, Property 2: 开仓价格获取（Mock 版本）**
        
        使用 Mock 测试价格获取的一致性
        
        属性：
        1. 当 API 返回有效价格时，服务应该正确解析并返回该价格
        2. 返回的价格应该与 API 响应中的价格完全一致
        """
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "symbol": symbol,
            "price": str(mock_price)
        }
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # 调用方法
                returned_price = await service.get_current_price(symbol)
                
                # 属性 1: 返回的价格应该与 mock 价格一致
                assert returned_price == mock_price, \
                    f"Expected {mock_price}, got {returned_price}"
                
                # 属性 2: 返回的价格应该是 Decimal 类型
                assert isinstance(returned_price, Decimal), \
                    f"Price should be Decimal, got {type(returned_price)}"
                
                # 属性 3: API 应该被调用一次
                mock_get.assert_called_once_with(
                    "/fapi/v1/ticker/price",
                    params={"symbol": symbol}
                )
        finally:
            await service.close()
    
    @pytest.mark.asyncio
    async def test_property_price_snapshot_creation(self, test_session):
        """
        **Feature: instant-contract-trading, Property 11: 开仓价格快照**
        
        对于任意创建的持仓，应该同时创建一条对应的开仓价格快照记录
        
        **验证需求: 3.3**
        
        属性：
        1. 创建价格快照应该成功
        2. 快照应该包含正确的交易对符号
        3. 快照应该包含有效的价格
        4. 快照应该有时间戳
        
        注意：由于 hypothesis 不支持函数作用域的 fixture，
        这个测试使用传统的参数化方式而不是 @given 装饰器
        
        该测试已被注释，因为 create_price_snapshot 方法已从 BinanceService 移动到 PriceService
        """
        # service = BinanceService()
        # 
        # # 测试多个交易对符号
        # test_symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
        # 
        # try:
        #     for symbol in test_symbols:
        #         # 生成一个有效的价格
        #         price = Decimal("45000.50")
        #         
        #         # 创建价格快照
        #         snapshot = await service.create_price_snapshot(
        #             db=test_session,
        #             symbol=symbol,
        #             price=price,
        #             source="SOURCE_TICKER",
        #             position_id=None
        #         )
        #         
        #         # 属性 1: 快照应该有 ID
        #         assert snapshot.id is not None, \
        #             "Snapshot should have an ID"
        #         
        #         # 属性 2: 快照应该包含正确的交易对符号
        #         assert snapshot.symbol == symbol, \
        #             f"Expected symbol {symbol}, got {snapshot.symbol}"
        #         
        #         # 属性 3: 快照应该包含正确的价格
        #         assert snapshot.price == price, \
        #             f"Expected price {price}, got {snapshot.price}"
        #         
        #         # 属性 4: 快照应该有时间戳
        #         assert snapshot.timestamp is not None, \
        #             "Snapshot should have a timestamp"
        #         
        #         # 属性 5: 时间戳应该是 UTC 时区
        #         assert snapshot.timestamp.tzinfo == timezone.utc, \
        #             "Snapshot timestamp should be in UTC"
        #         
        #         # 属性 6: 快照应该有正确的来源
        #         assert snapshot.source == "SOURCE_TICKER", \
        #             f"Expected source SOURCE_TICKER, got {snapshot.source}"
        #     
        # finally:
        #     await service.close()
    
    @given(
        display_symbol=st.text(
            alphabet=st.characters(whitelist_categories=("Lu",)),
            min_size=3,
            max_size=10
        ).map(lambda s: f"{s[:len(s)//2]}/{s[len(s)//2:]}")
    )
    @settings(max_examples=50, deadline=None)
    def test_property_symbol_format_conversion_roundtrip(self, display_symbol):
        """
        测试交易对符号格式转换
        
        属性：
        1. 平台格式 -> 币安格式应该不包含斜杠
        2. 币安格式应该是大写
        """
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 只测试 USDT 或 TAKER 交易对
        if not display_symbol.endswith("/USDT") and not display_symbol.endswith("/TAKER"):
            display_symbol = display_symbol.split("/")[0] + "/USDT"
        
        # 转换为币安格式
        binance_format = service.convert_symbol(display_symbol)
        
        # 属性 1: 币安格式应该不包含斜杠
        assert "/" not in binance_format, \
            f"Binance format should not contain '/', got {binance_format}"
        
        # 属性 2: 币安格式应该是大写
        assert binance_format.isupper(), \
            f"Binance format should be uppercase, got {binance_format}"
    
    @given(
        symbol=valid_symbols_strategy,
        error_count=st.integers(min_value=1, max_value=2)
    )
    @settings(max_examples=20, deadline=None)
    @pytest.mark.asyncio
    async def test_property_retry_mechanism_eventual_success(self, symbol, error_count):
        """
        测试重试机制的最终成功属性
        
        属性：
        1. 如果前 N 次调用失败，但第 N+1 次成功，方法应该返回成功结果
        2. 重试次数应该等于失败次数 + 1
        """
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        mock_success_response = MagicMock()
        mock_success_response.status_code = 200
        mock_success_response.json.return_value = {
            "symbol": symbol,
            "price": "45000.50"
        }
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # 前 error_count 次返回错误，最后一次成功
                mock_get.side_effect = [mock_error_response] * error_count + [mock_success_response]
                
                # 调用方法（应该重试并最终成功）
                price = await service.get_current_price(symbol)
                
                # 属性 1: 应该返回成功的价格
                assert price == Decimal("45000.50"), \
                    f"Expected price 45000.50, got {price}"
                
                # 属性 2: 调用次数应该等于失败次数 + 1
                assert mock_get.call_count == error_count + 1, \
                    f"Expected {error_count + 1} calls, got {mock_get.call_count}"
        finally:
            await service.close()
    
    @given(symbol=valid_symbols_strategy)
    @settings(max_examples=20, deadline=None)
    @pytest.mark.asyncio
    async def test_property_retry_mechanism_max_attempts(self, symbol):
        """
        测试重试机制的最大尝试次数属性
        
        属性：
        1. 如果所有尝试都失败，应该在第 3 次尝试后抛出异常
        2. 不应该超过最大重试次数（3 次）
        """
        from services.binance_service import BinanceService
        service = BinanceService()
        
        # 创建 mock 响应（始终返回错误）
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_error_response
                
                # 应该在 3 次重试后抛出异常
                with pytest.raises(DataSourceAPIError):
                    await service.get_current_price(symbol)
                
                # 属性 1: 调用次数应该正好是 3 次
                assert mock_get.call_count == 3, \
                    f"Expected exactly 3 calls, got {mock_get.call_count}"
        finally:
            await service.close()

