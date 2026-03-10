"""
Tests for TiingoSymbolMapper

测试 Tiingo 符号映射器的功能：
- 平台符号与 Tiingo 符号的双向转换
- 符号格式验证
- 基础货币提取
"""

import pytest
from hypothesis import given, strategies as st, settings

from symbol_mapper import TiingoSymbolMapper


class TestTiingoSymbolMapperConversion:
    """Tiingo 符号转换测试"""
    
    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TiingoSymbolMapper()
    
    def test_platform_to_tiingo_xau(self):
        """测试 XAU/TAKER -> xauusd"""
        result = self.mapper.to_data_source_symbol("XAU/TAKER")
        assert result == "xauusd"
    
    def test_platform_to_tiingo_xag(self):
        """测试 XAG/TAKER -> xagusd"""
        result = self.mapper.to_data_source_symbol("XAG/TAKER")
        assert result == "xagusd"
    
    def test_platform_to_tiingo_lowercase_input(self):
        """测试小写输入自动转换"""
        result = self.mapper.to_data_source_symbol("xau/taker")
        assert result == "xauusd"
    
    def test_platform_to_tiingo_empty_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            self.mapper.to_data_source_symbol("")
    
    def test_platform_to_tiingo_invalid_format_returns_original(self):
        """测试无效格式返回原始符号（数据源符号也作为平台符号）"""
        result = self.mapper.to_data_source_symbol("xauusd")
        assert result == "xauusd"
        
        result = self.mapper.to_data_source_symbol("XAUUSD")
        assert result == "xauusd"
    
    def test_tiingo_to_platform_xau(self):
        """测试 xauusd -> XAU/TAKER"""
        result = self.mapper.to_classic_platform_symbol("xauusd")
        assert result == "XAU/TAKER"
    
    def test_tiingo_to_platform_xag(self):
        """测试 xagusd -> XAG/TAKER"""
        result = self.mapper.to_classic_platform_symbol("xagusd")
        assert result == "XAG/TAKER"
    
    def test_tiingo_to_platform_uppercase_input(self):
        """测试大写输入"""
        result = self.mapper.to_classic_platform_symbol("XAUUSD")
        assert result == "XAU/TAKER"
    
    def test_tiingo_to_platform_empty_raises_error(self):
        """测试空字符串抛出异常"""
        with pytest.raises(ValueError, match="cannot be empty"):
            self.mapper.to_classic_platform_symbol("")
    
    def test_tiingo_to_platform_invalid_format_raises_error(self):
        """测试无效格式抛出异常"""
        with pytest.raises(ValueError, match="Invalid Tiingo symbol format"):
            self.mapper.to_classic_platform_symbol("XAU/TAKER")


class TestTiingoSymbolMapperValidation:
    """Tiingo 符号验证测试"""
    
    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TiingoSymbolMapper()
    
    def test_valid_platform_symbol(self):
        """测试有效平台符号验证"""
        assert self.mapper.is_valid_platform_symbol_format("XAU/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("XAG/TAKER") is True
        assert self.mapper.is_valid_platform_symbol_format("EUR/TAKER") is True
    
    def test_invalid_platform_symbol(self):
        """测试无效平台符号验证"""
        assert self.mapper.is_valid_platform_symbol_format("xauusd") is False
        assert self.mapper.is_valid_platform_symbol_format("XAU") is False
        assert self.mapper.is_valid_platform_symbol_format("") is False
        assert self.mapper.is_valid_platform_symbol_format("XAU/USD") is False
    
    def test_valid_tiingo_symbol(self):
        """测试有效 Tiingo 符号验证 - 通过转换为平台符号验证"""
        # 有效 Tiingo 符号可以成功转换为平台符号
        assert self.mapper.to_classic_platform_symbol("xauusd") == "XAU/TAKER"
        assert self.mapper.to_classic_platform_symbol("xagusd") == "XAG/TAKER"
        assert self.mapper.to_classic_platform_symbol("eurusd") == "EUR/TAKER"
    
    def test_invalid_tiingo_symbol(self):
        """测试无效 Tiingo 符号验证 - 通过转换为平台符号时抛出异常验证"""
        # 无效 Tiingo 符号在转换时会抛出 ValueError
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("XAU/TAKER")
        with pytest.raises(ValueError):
            self.mapper.to_classic_platform_symbol("")


class TestTiingoSymbolMapperBaseCurrency:
    """Tiingo 基础货币提取测试"""
    
    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TiingoSymbolMapper()
    
    def test_get_base_currency_from_platform_symbol(self):
        """测试从平台符号提取基础货币 - 使用正则表达式提取"""
        # 从平台符号中提取基础货币
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("XAU/TAKER")
        assert match.group(1) == "XAU"
        match = self.mapper.PLATFORM_SYMBOL_PATTERN.match("XAG/TAKER")
        assert match.group(1) == "XAG"
    
    def test_get_base_currency_from_tiingo_symbol(self):
        """测试从 Tiingo 符号提取基础货币 - 使用正则表达式提取"""
        # 从 Tiingo 符号中提取基础货币
        match = self.mapper.SOURCE_SYMBOL_PATTERN.match("xauusd")
        assert match.group(1).upper() == "XAU"
        match = self.mapper.SOURCE_SYMBOL_PATTERN.match("xagusd")
        assert match.group(1).upper() == "XAG"
    
    def test_get_base_currency_invalid_returns_none(self):
        """测试无效符号返回 None - 使用正则表达式验证"""
        # 无效符号不匹配正则表达式
        assert self.mapper.PLATFORM_SYMBOL_PATTERN.match("") is None
        # 现在后缀至少3位，XY(2位)和XYZ(3位)都无法匹配
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("XY") is None
        assert self.mapper.SOURCE_SYMBOL_PATTERN.match("XYZ") is None  # 3位无法拆分为 BASE(>=1) + QUOTE(>=3)


class TestTiingoSymbolMapperRoundTrip:
    """Tiingo 符号往返转换测试"""
    
    def setup_method(self):
        """每个测试方法前创建 mapper 实例"""
        self.mapper = TiingoSymbolMapper()
    
    def test_platform_to_tiingo_to_platform(self):
        """测试 平台 -> Tiingo -> 平台 往返转换"""
        original = "XAU/TAKER"
        tiingo = self.mapper.to_data_source_symbol(original)
        result = self.mapper.to_classic_platform_symbol(tiingo)
        assert result == original
    
    def test_tiingo_to_platform_to_tiingo(self):
        """测试 Tiingo -> 平台 -> Tiingo 往返转换"""
        original = "xauusd"
        platform = self.mapper.to_classic_platform_symbol(original)
        result = self.mapper.to_data_source_symbol(platform)
        assert result == original
    
    def test_multiple_symbols_round_trip(self):
        """测试多个符号的往返转换"""
        symbols = ["XAU/TAKER", "XAG/TAKER", "EUR/TAKER"]
        for symbol in symbols:
            tiingo = self.mapper.to_data_source_symbol(symbol)
            result = self.mapper.to_classic_platform_symbol(tiingo)
            assert result == symbol, f"Round trip failed for {symbol}"


# =============================================================================
# 属性测试
# =============================================================================

# 生成有效的基础货币符号（1-5个大写字母）
valid_base_currency = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    min_size=1,
    max_size=5,
).filter(lambda s: len(s) > 0 and not s.endswith("USD"))

# 生成有效的平台符号
valid_platform_symbol = valid_base_currency.map(lambda base: f"{base}/TAKER")

# 生成有效的 Tiingo 符号
valid_tiingo_symbol = valid_base_currency.map(lambda base: f"{base.lower()}usd")


class TestTiingoSymbolMapperProperties:
    """Tiingo 符号映射器属性测试"""
    
    @given(platform_symbol=valid_platform_symbol)
    @settings(max_examples=50)
    def test_platform_to_tiingo_round_trip(self, platform_symbol: str):
        """属性测试：平台符号往返一致性"""
        mapper = TiingoSymbolMapper()
        
        tiingo_symbol = mapper.to_data_source_symbol(platform_symbol)
        
        # 验证 Tiingo 符号格式
        assert tiingo_symbol.endswith("usd"), \
            f"Tiingo symbol should end with usd, got: {tiingo_symbol}"
        
        # 往返转换
        result = mapper.to_classic_platform_symbol(tiingo_symbol)
        assert result == platform_symbol, \
            f"Round trip failed: {platform_symbol} -> {tiingo_symbol} -> {result}"
    
    @given(base_currency=valid_base_currency)
    @settings(max_examples=50)
    def test_base_currency_preservation(self, base_currency: str):
        """属性测试：基础货币在转换过程中保持不变"""
        mapper = TiingoSymbolMapper()
        
        platform_symbol = f"{base_currency}/TAKER"
        tiingo_symbol = f"{base_currency.lower()}usd"
        
        # 从平台符号提取（使用正则表达式）
        platform_match = mapper.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        base_from_platform = platform_match.group(1) if platform_match else None
        
        # 从 Tiingo 符号提取（使用正则表达式）
        tiingo_match = mapper.SOURCE_SYMBOL_PATTERN.match(tiingo_symbol)
        base_from_tiingo = tiingo_match.group(1).upper() if tiingo_match else None
        
        assert base_from_platform == base_currency
        assert base_from_tiingo == base_currency
