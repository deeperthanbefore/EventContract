"""
Tests for Symbol Mapper Module

测试平台符号与币安符号的双向转换功能。
"""

import pytest
from hypothesis import given, strategies as st, settings
from symbol_mapper import BinanceSymbolMapper


def to_binance_symbol(platform_symbol: str) -> str:
    """便捷函数：将平台符号转换为币安符号"""
    return BinanceSymbolMapper().to_data_source_symbol(platform_symbol)


def to_platform_symbol(binance_symbol: str) -> str:
    """便捷函数：将币安符号转换为平台符号"""
    return BinanceSymbolMapper().to_classic_platform_symbol(binance_symbol)


# =============================================================================
# 属性测试策略（Strategies）
# =============================================================================

# 生成有效的基础货币符号（1-10个大写字母或数字）
valid_base_currency = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    min_size=1,
    max_size=10,
).filter(lambda s: len(s) > 0 and not s.endswith("USDT"))

# 生成有效的平台符号（{BASE}/TAKER）
valid_platform_symbol = valid_base_currency.map(lambda base: f"{base}/TAKER")

# 生成有效的币安符号（{BASE}USDT）
valid_binance_symbol = valid_base_currency.map(lambda base: f"{base}USDT")


# =============================================================================
# 属性测试：符号映射往返一致性
# Feature: managed-market-price-engine, Property 4: 符号映射往返一致性
# =============================================================================

class TestSymbolMapperProperties:
    """
    属性测试：符号映射往返一致性

    **Feature: managed-market-price-engine, Property 4: 符号映射往返一致性**
    **Validates: Requirements 18.2, 18.3**

    对于任意平台符号，转换为币安符号后再转换回平台符号，应得到原始符号；反之亦然。
    """

    @given(platform_symbol=valid_platform_symbol)
    @settings(max_examples=100)
    def test_platform_to_binance_round_trip(self, platform_symbol: str):
        """
        属性测试：平台符号 -> 币安符号 -> 平台符号 往返一致性

        **Feature: managed-market-price-engine, Property 4: 符号映射往返一致性**
        **Validates: Requirements 18.2, 18.3**

        对于任意有效的平台符号，执行以下转换后应得到原始符号：
        1. 平台符号 -> 币安符号（to_binance_symbol）
        2. 币安符号 -> 平台符号（to_platform_symbol）
        """
        # 转换为币安符号
        binance_symbol = to_binance_symbol(platform_symbol)

        # 验证币安符号格式正确
        assert binance_symbol.endswith("USDT"), \
            f"Binance symbol should end with USDT, got: {binance_symbol}"

        # 转换回平台符号
        result = to_platform_symbol(binance_symbol)

        # 验证往返一致性
        assert result == platform_symbol, \
            f"Round trip failed: {platform_symbol} -> {binance_symbol} -> {result}"

    @given(binance_symbol=valid_binance_symbol)
    @settings(max_examples=100)
    def test_binance_to_platform_round_trip(self, binance_symbol: str):
        """
        属性测试：币安符号 -> 平台符号 -> 币安符号 往返一致性

        **Feature: managed-market-price-engine, Property 4: 符号映射往返一致性**
        **Validates: Requirements 18.2, 18.3**

        对于任意有效的币安符号，执行以下转换后应得到原始符号：
        1. 币安符号 -> 平台符号（to_platform_symbol）
        2. 平台符号 -> 币安符号（to_binance_symbol）
        """
        # 转换为平台符号
        platform_symbol = to_platform_symbol(binance_symbol)

        # 验证平台符号格式正确
        assert platform_symbol.endswith("/TAKER"), \
            f"Platform symbol should end with /TAKER, got: {platform_symbol}"

        # 转换回币安符号
        result = to_binance_symbol(platform_symbol)

        # 验证往返一致性
        assert result == binance_symbol, \
            f"Round trip failed: {binance_symbol} -> {platform_symbol} -> {result}"

    @given(base_currency=valid_base_currency)
    @settings(max_examples=100)
    def test_base_currency_preservation(self, base_currency: str):
        """
        属性测试：基础货币在转换过程中保持不变

        **Feature: managed-market-price-engine, Property 4: 符号映射往返一致性**
        **Validates: Requirements 18.2, 18.3**

        对于任意基础货币，无论从哪种符号格式开始转换，
        提取的基础货币应始终相同。
        """
        platform_symbol = f"{base_currency}/TAKER"
        binance_symbol = f"{base_currency}USDT"

        mapper = BinanceSymbolMapper()
        
        # 从平台符号提取基础货币（使用正则表达式）
        platform_match = mapper.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        base_from_platform = platform_match.group(1) if platform_match else None

        # 从币安符号提取基础货币（使用正则表达式）
        binance_match = mapper.SOURCE_SYMBOL_PATTERN.match(binance_symbol)
        base_from_binance = binance_match.group(1) if binance_match else None

        # 验证基础货币一致
        assert base_from_platform == base_currency, \
            f"Base currency extraction failed for platform symbol: {platform_symbol}"
        assert base_from_binance == base_currency, \
            f"Base currency extraction failed for binance symbol: {binance_symbol}"
        assert base_from_platform == base_from_binance, \
            f"Base currency mismatch: {base_from_platform} != {base_from_binance}"


class TestToBinanceSymbol:
    """测试 to_binance_symbol 函数"""

    def test_btc_conversion(self):
        """测试 BTC/TAKER -> BTCUSDT"""
        assert to_binance_symbol("BTC/TAKER") == "BTCUSDT"

    def test_eth_conversion(self):
        """测试 ETH/TAKER -> ETHUSDT"""
        assert to_binance_symbol("ETH/TAKER") == "ETHUSDT"

    def test_lowercase_input(self):
        """测试小写输入自动转换为大写"""
        assert to_binance_symbol("btc/taker") == "BTCUSDT"

    def test_mixed_case_input(self):
        """测试混合大小写输入"""
        assert to_binance_symbol("Btc/Taker") == "BTCUSDT"

    def test_empty_string_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            to_binance_symbol("")

    def test_invalid_format_returns_original(self):
        """测试无效格式返回原始符号（数据源符号也作为平台符号）"""
        assert to_binance_symbol("BTCUSDT") == "BTCUSDT"

    def test_missing_suffix_returns_original(self):
        """测试缺少 /TAKER 后缀返回原始符号"""
        assert to_binance_symbol("BTC") == "BTC"

    def test_wrong_suffix_returns_original(self):
        """测试错误后缀返回原始符号"""
        assert to_binance_symbol("BTC/USDT") == "BTC/USDT"


class TestToPlatformSymbol:
    """测试 to_platform_symbol 函数"""

    def test_btc_conversion(self):
        """测试 BTCUSDT -> BTC/TAKER"""
        assert to_platform_symbol("BTCUSDT") == "BTC/TAKER"

    def test_eth_conversion(self):
        """测试 ETHUSDT -> ETH/TAKER"""
        assert to_platform_symbol("ETHUSDT") == "ETH/TAKER"

    def test_lowercase_input(self):
        """测试小写输入自动转换为大写"""
        assert to_platform_symbol("btcusdt") == "BTC/TAKER"

    def test_mixed_case_input(self):
        """测试混合大小写输入"""
        assert to_platform_symbol("BtcUsdt") == "BTC/TAKER"

    def test_empty_string_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            to_platform_symbol("")

    def test_invalid_format_raises_error(self):
        """测试无效格式抛出异常"""
        with pytest.raises(ValueError, match="Invalid Binance symbol format"):
            to_platform_symbol("BTC/TAKER")

    def test_missing_suffix_raises_error(self):
        """测试缺少 USDT 后缀抛出异常"""
        with pytest.raises(ValueError, match="Invalid Binance symbol format"):
            to_platform_symbol("BTC")

    def test_wrong_suffix_raises_error(self):
        """测试错误后缀抛出异常"""
        with pytest.raises(ValueError, match="Invalid Binance symbol format"):
            to_platform_symbol("BTCBUSD")


class TestSymbolMapperValidation:
    """测试符号验证功能"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = BinanceSymbolMapper()

    def test_valid_platform_symbol(self):
        """测试有效平台符号验证"""
        assert self.mapper.is_valid_platform_symbol_format("BTC/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("ETH/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("DOGE/TAKER") is True

    def test_invalid_platform_symbol(self):
        """测试无效平台符号验证"""
        assert self.mapper.is_valid_platform_symbol_format("BTCUSDT") is False
        assert self.mapper.is_valid_platform_symbol_format("BTC") is False
        assert self.mapper.is_valid_platform_symbol_format("") is False
        assert self.mapper.is_valid_platform_symbol_format("BTC/USDT") is False

    def test_valid_binance_symbol(self):
        """测试有效币安符号验证 - 通过转换为平台符号验证"""
        # 有效币安符号可以成功转换为平台符号
        assert self.mapper.to_classic_platform_symbol("BTCUSDT") == "BTC/TAKER"
        assert self.mapper.to_classic_platform_symbol("ETHUSDT") == "ETH/TAKER"
        assert self.mapper.to_classic_platform_symbol("DOGEUSDT") == "DOGE/TAKER"

    def test_invalid_binance_symbol(self):
        """测试无效币安符号验证 - 通过转换为平台符号时抛出异常验证"""
        # 无效币安符号在转换时会抛出 ValueError
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("BTC/TAKER")
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("BTC")
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("")
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("BTCBUSD")


class TestGetBaseCurrency:
    """测试基础货币提取功能"""

    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = BinanceSymbolMapper()

    def test_from_platform_symbol(self):
        """测试从平台符号提取基础货币 - 使用正则表达式提取"""
        # 从平台符号中提取基础货币
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("BTC/TAKER")
        assert match.group(1) == "BTC"
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("ETH/TAKER")
        assert match.group(1) == "ETH"

    def test_from_binance_symbol(self):
        """测试从币安符号提取基础货币 - 使用正则表达式提取"""
        # 从币安符号中提取基础货币
        match = self.mapper.SOURCE_SYMBOL_PATTERN.match("BTCUSDT")
        assert match.group(1) == "BTC"
        match = self.mapper.SOURCE_SYMBOL_PATTERN.match("ETHUSDT")
        assert match.group(1) == "ETH"

    def test_invalid_symbol_returns_none(self):
        """测试无效符号返回 None - 使用正则表达式验证"""
        # 无效符号不匹配正则表达式
        assert self.mapper.PLATFORM_SYMBOL_PATTERN.match("INVALID") is None
        assert self.mapper.PLATFORM_SYMBOL_PATTERN.match("") is None


class TestToBinanceStreamSymbol:
    """测试币安 WebSocket 流符号转换"""

    def test_btc_stream_symbol(self):
        """测试 BTC/TAKER -> btcusdt"""
        assert BinanceSymbolMapper.to_binance_stream_symbol("BTC/TAKER") == "btcusdt"

    def test_eth_stream_symbol(self):
        """测试 ETH/TAKER -> ethusdt"""
        assert BinanceSymbolMapper.to_binance_stream_symbol("ETH/TAKER") == "ethusdt"


class TestRoundTripConversion:
    """测试往返转换一致性"""

    def test_platform_to_binance_to_platform(self):
        """测试 平台 -> 币安 -> 平台 往返转换"""
        original = "BTC/TAKER"
        binance = to_binance_symbol(original)
        result = to_platform_symbol(binance)
        assert result == original

    def test_binance_to_platform_to_binance(self):
        """测试 币安 -> 平台 -> 币安 往返转换"""
        original = "ETHUSDT"
        platform = to_platform_symbol(original)
        result = to_binance_symbol(platform)
        assert result == original

    def test_multiple_symbols_round_trip(self):
        """测试多个符号的往返转换"""
        symbols = ["BTC/TAKER", "ETH/TAKER", "DOGE/TAKER", "SOL/TAKER", "XRP/TAKER"]
        for symbol in symbols:
            binance = to_binance_symbol(symbol)
            result = to_platform_symbol(binance)
            assert result == symbol, f"Round trip failed for {symbol}"
