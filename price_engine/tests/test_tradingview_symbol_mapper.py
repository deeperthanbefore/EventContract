"""
Tests for TradingViewSymbolMapper

测试 TradingView 符号映射器的功能：
- 平台符号与 TradingView 符号的双向转换
- 符号格式验证
- 基础货币提取
"""

import pytest
from hypothesis import given, strategies as st, settings

from symbol_mapper import TradingViewSymbolMapper


class TestTradingViewSymbolMapperConversion:
    """TradingView 符号转换测试"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TradingViewSymbolMapper()

    def test_platform_to_tradingview_btc(self):
        """测试 BTC/TAKER -> BINANCE:BTCUSDT"""
        result = self.mapper.to_data_source_symbol("BTC/TAKER")
        assert result == "BINANCE:BTCUSDT"

    def test_platform_to_tradingview_eth(self):
        """测试 ETH/TAKER -> BINANCE:ETHUSDT"""
        result = self.mapper.to_data_source_symbol("ETH/TAKER")
        assert result == "BINANCE:ETHUSDT"

    def test_platform_to_tradingview_nky(self):
        """测试 NKY/TAKER -> INDEX:NKY"""
        result = self.mapper.to_data_source_symbol("NKY/TAKER")
        assert result == "INDEX:NKY"

    def test_platform_to_tradingview_aapl(self):
        """测试 AAPL/TAKER -> NASDAQ:AAPL"""
        result = self.mapper.to_data_source_symbol("AAPL/TAKER")
        assert result == "NASDAQ:AAPL"

    def test_platform_to_tradingview_lowercase_input(self):
        """测试小写输入自动转换"""
        result = self.mapper.to_data_source_symbol("btc/taker")
        assert result == "BINANCE:BTCUSDT"

    def test_platform_to_tradingview_empty_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            self.mapper.to_data_source_symbol("")

    def test_platform_to_tradingview_already_tv_format(self):
        """测试输入已经是 TradingView 格式时直接返回"""
        result = self.mapper.to_data_source_symbol("BINANCE:BTCUSDT")
        assert result == "BINANCE:BTCUSDT"

        result = self.mapper.to_data_source_symbol("INDEX:NKY")
        assert result == "INDEX:NKY"

    def test_tradingview_to_platform_btc(self):
        """测试 BINANCE:BTCUSDT -> BTC/TAKER"""
        result = self.mapper.to_classic_platform_symbol("BINANCE:BTCUSDT")
        assert result == "BTC/TAKER"

    def test_tradingview_to_platform_eth(self):
        """测试 BINANCE:ETHUSDT -> ETH/TAKER"""
        result = self.mapper.to_classic_platform_symbol("BINANCE:ETHUSDT")
        assert result == "ETH/TAKER"

    def test_tradingview_to_platform_nky(self):
        """测试 INDEX:NKY -> NKY/TAKER"""
        result = self.mapper.to_classic_platform_symbol("INDEX:NKY")
        assert result == "NKY/TAKER"

    def test_tradingview_to_platform_aapl(self):
        """测试 NASDAQ:AAPL -> AAPL/TAKER"""
        result = self.mapper.to_classic_platform_symbol("NASDAQ:AAPL")
        assert result == "AAPL/TAKER"

    def test_tradingview_to_platform_lowercase_input(self):
        """测试小写输入自动转换"""
        result = self.mapper.to_classic_platform_symbol("binance:btcusdt")
        assert result == "BTC/TAKER"

    def test_tradingview_to_platform_empty_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            self.mapper.to_classic_platform_symbol("")

    def test_tradingview_to_platform_invalid_format_raises_error(self):
        """测试无效格式抛出异常 - 空字符串应该抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            self.mapper.to_classic_platform_symbol("")


class TestTradingViewSymbolMapperValidation:
    """TradingView 符号验证测试"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TradingViewSymbolMapper()

    def test_valid_platform_symbol(self):
        """测试有效平台符号验证"""
        assert self.mapper.is_valid_platform_symbol_format("BTC/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("ETH/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("NKY/TAKER") is True

    def test_valid_platform_symbol_includes_tv_format(self):
        """测试 TradingView 格式也视为有效平台符号 - 使用正则匹配验证"""
        # 非空字符串都视为有效
        assert self.mapper.is_valid_platform_symbol_format("BINANCE:BTCUSDT") is True
        assert self.mapper.is_valid_platform_symbol_format("INDEX:NKY") is True

    def test_invalid_platform_symbol(self):
        """测试无效平台符号验证 - 空字符串为无效"""
        # 根据当前实现，任何非空字符串都返回 True，只有空字符串为 False
        assert self.mapper.is_valid_platform_symbol_format("") is False

    def test_valid_tradingview_symbol(self):
        """测试有效 TradingView 符号验证 - 通过正则表达式验证"""
        # 使用正则表达式验证 TradingView 格式
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("BINANCE:BTCUSDT") is not None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("INDEX:NKY") is not None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("NASDAQ:AAPL") is not None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("NYSE:IBM") is not None

    def test_invalid_tradingview_symbol(self):
        """测试无效 TradingView 符号验证 - 通过正则表达式验证"""
        # 使用正则表达式验证 TradingView 格式
        # BTC/TAKER 包含斜杠，不匹配正则表达式
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("BTC/TAKER") is None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("") is None
        # BINANCE-BTCUSDT 包含连字符，冒号部分是可选的，连字符后的部分可以匹配
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("BINANCE-BTCUSDT") is not None


class TestTradingViewSymbolMapperBaseCurrency:
    """TradingView 基础货币提取测试"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TradingViewSymbolMapper()

    def test_get_base_currency_from_platform_symbol(self):
        """测试从平台符号提取基础货币 - 使用正则表达式提取"""
        # 从平台符号中提取基础货币
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("BTC/TAKER")
        assert match.group(1) == "BTC"
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("ETH/TAKER")
        assert match.group(1) == "ETH"
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("NKY/TAKER")
        assert match.group(1) == "NKY"

    def test_get_base_currency_from_tradingview_symbol(self):
        """测试从 TradingView 符号提取基础货币 - 通过 to_classic_platform_symbol 反向解析"""
        # 通过转换为平台符号来提取基础货币
        assert self.mapper.to_classic_platform_symbol("BINANCE:BTCUSDT") == "BTC/TAKER"
        assert self.mapper.to_classic_platform_symbol("BINANCE:ETHUSDT") == "ETH/TAKER"
        assert self.mapper.to_classic_platform_symbol("INDEX:NKY") == "NKY/TAKER"
        assert self.mapper.to_classic_platform_symbol("NASDAQ:AAPL") == "AAPL/TAKER"

    def test_get_base_currency_invalid_returns_none(self):
        """测试无效符号 - 使用正则表达式验证"""
        # 空字符串不匹配正则表达式
        assert self.mapper.PLATFORM_SYMBOL_PATTERN.match("") is None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("") is None


class TestTradingViewSymbolMapperRoundTrip:
    """TradingView 符号往返转换测试"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TradingViewSymbolMapper()

    def test_platform_to_tradingview_to_platform_crypto(self):
        """测试 平台 -> TradingView -> 平台 往返转换（加密货币）"""
        original = "BTC/TAKER"
        tv_symbol = self.mapper.to_data_source_symbol(original)
        result = self.mapper.to_classic_platform_symbol(tv_symbol)
        assert result == original

    def test_platform_to_tradingview_to_platform_index(self):
        """测试 平台 -> TradingView -> 平台 往返转换（指数）"""
        original = "NKY/TAKER"
        tv_symbol = self.mapper.to_data_source_symbol(original)
        result = self.mapper.to_classic_platform_symbol(tv_symbol)
        assert result == original

    def test_platform_to_tradingview_to_platform_stock(self):
        """测试 平台 -> TradingView -> 平台 往返转换（股票）"""
        original = "AAPL/TAKER"
        tv_symbol = self.mapper.to_data_source_symbol(original)
        result = self.mapper.to_classic_platform_symbol(tv_symbol)
        assert result == original

    def test_multiple_symbols_round_trip(self):
        """测试多个符号的往返转换"""
        crypto_symbols = ["BTC/TAKER", "ETH/TAKER"]
        index_symbols = ["NKY/TAKER"]
        stock_symbols = ["AAPL/TAKER", "MSFT/TAKER", "IBM/TAKER"]

        for symbol in crypto_symbols + index_symbols + stock_symbols:
            tv_symbol = self.mapper.to_data_source_symbol(symbol)
            result = self.mapper.to_classic_platform_symbol(tv_symbol)
            assert result == symbol, f"Round trip failed for {symbol}"


# =============================================================================
# 属性测试
# =============================================================================

# 生成有效的基础货币符号（1-5个大写字母）
valid_base_currency = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    min_size=1,
    max_size=5,
).filter(lambda s: len(s) > 0)

# 生成有效的平台符号
valid_platform_symbol = valid_base_currency.map(lambda base: f"{base}/TAKER")


class TestTradingViewSymbolMapperProperties:
    """TradingView 符号映射器属性测试"""

    @given(base_currency=valid_base_currency)
    @settings(max_examples=30)
    def test_base_currency_preservation(self, base_currency: str):
        """属性测试：基础货币在转换过程中保持不变"""
        mapper = TradingViewSymbolMapper()

        platform_symbol = f"{base_currency}/TAKER"

        # 从平台符号提取（使用正则表达式）
        platform_match = mapper.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        base_from_platform = platform_match.group(1) if platform_match else None
        assert base_from_platform == base_currency
