from abc import ABC, abstractmethod
from typing import Optional
import re


class SymbolMapper(ABC):
    """符号映射器抽象基类
    
    提供平台符号与数据源符号之间的双向转换功能。
    """
    # 单例模式支持
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @abstractmethod
    def to_data_source_symbol(self, platform_symbol: str) -> str:
        """将平台符号转换为数据源符号
        
        Args:
            platform_symbol: 平台市场符号（如 XAU/TAKER、XAUUSD）
            
        Returns:
            数据源市场符号
            
        Raises:
            ValueError: 如果平台符号格式无效
        """
        pass

    @abstractmethod
    def to_classic_platform_symbol(self, data_source_symbol: str) -> str:
        """将数据源符号转换为经典平台符号
        
        Args:
            data_source_symbol: 数据源市场符号
            
        Returns:
            经典平台市场符号（如 BTC/TAKER）。但是现在版本还需要如BTCUSDT、XAUUSD。所以这个方法仅做历史兼容，不宜再用。
            
        Raises:
            ValueError: 如果数据源符号格式无效
        """
        pass

    @abstractmethod
    def is_valid_platform_symbol_format(self, symbol: str) -> bool:
        """检查是否为有效的平台符号
        
        Args:
            symbol: 待检查的符号
            
        Returns:
            如果是有效的平台符号返回 True，否则返回 False
        """
        pass

class BinanceSymbolMapper(SymbolMapper):
    """
    币安符号映射器类

    提供平台符号与币安符号之间的双向转换功能。
    """

    # 经典平台符号后缀
    PLATFORM_SUFFIX = "/TAKER"

    # 币安符号后缀
    SOURCE_SUFFIX = "USDT"

    # 经典平台符号正则表达式：{BASE}/TAKER。现在数据源的符号也作为平台符号
    PLATFORM_SYMBOL_PATTERN = re.compile(r"^([A-Z0-9]+)/TAKER$")

    # 币安符号正则表达式：{BASE}USDT
    SOURCE_SYMBOL_PATTERN = re.compile(r"^([A-Z0-9\u4e00-\u9fa5]+)USDT$")

    def to_data_source_symbol(self, platform_symbol: str) -> str:
        """
        将平台符号转换为币安符号。

        Args:
            platform_symbol: 平台市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD）也支持直接用数据源符号

        Returns:
            币安市场符号（如 BTCUSDT）

        Raises:
            ValueError: 如果平台符号格式无效

        Examples:
            >>> BinanceSymbolMapper().to_data_source_symbol("BTC/TAKER")
            'BTCUSDT'
            >>> BinanceSymbolMapper().to_data_source_symbol("ETH/TAKER")
            'ETHUSDT'
        """
        if not platform_symbol:
            raise ValueError("Platform symbol cannot be empty")

        # 转换为大写以确保一致性
        platform_symbol = platform_symbol.upper()

        # 验证格式
        match = self.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        if not match:
            return platform_symbol
        # 提取基础货币并添加 USDT 后缀
        base_currency = match.group(1)
        return f"{base_currency}{self.SOURCE_SUFFIX}"

    # 兼容旧方法名
    @staticmethod
    def to_binance_symbol(platform_symbol: str) -> str:
        """
        兼容旧方法名，将平台符号转换为币安符号。
        """
        return BinanceSymbolMapper().to_data_source_symbol(platform_symbol)

    def to_classic_platform_symbol(self, data_source_symbol: str) -> str:
        """
        将币安符号转换为平台符号。

        Args:
            data_source_symbol: 币安市场符号（如 BTCUSDT）

        Returns:
            平台市场符号（如 BTC/TAKER）

        Raises:
            ValueError: 如果币安符号格式无效

        Examples:
            >>> BinanceSymbolMapper().to_classic_platform_symbol("BTCUSDT")
            'BTC/TAKER'
            >>> BinanceSymbolMapper().to_classic_platform_symbol("ETHUSDT")
            'ETH/TAKER'
        """
        if not data_source_symbol:
            raise ValueError("Binance symbol cannot be empty")

        # 转换为大写以确保一致性
        data_source_symbol = data_source_symbol.upper()

        # 验证格式
        match = self.SOURCE_SYMBOL_PATTERN.match(data_source_symbol)
        if not match:
            raise ValueError(
                f"Invalid Binance symbol format: {data_source_symbol}. "
                f"Expected format: {{BASE}}USDT (e.g., BTCUSDT)"
            )

        # 提取基础货币并添加 /TAKER 后缀
        base_currency = match.group(1)
        return f"{base_currency}{self.PLATFORM_SUFFIX}"

    def is_valid_platform_symbol_format(self, symbol: str) -> bool:
        """
        检查是否为有效的平台符号格式。

        Args:
            symbol: 待检查的符号

        Returns:
            如果是有效的平台符号返回 True，否则返回 False
        """
        if not symbol:
            return False
        return bool(self.PLATFORM_SYMBOL_PATTERN.match(symbol.upper()))

    @staticmethod
    def to_binance_stream_symbol(platform_symbol: str) -> str:
        """
        将平台符号转换为币安 WebSocket 流符号（小写）。

        Args:
            platform_symbol: 平台市场符号（如 BTC/TAKER）

        Returns:
            币安 WebSocket 流符号（如 btcusdt）

        Examples:
            >>> BinanceSymbolMapper.to_binance_stream_symbol("BTC/TAKER")
            'btcusdt'
        """
        binance_symbol = BinanceSymbolMapper.to_binance_symbol(platform_symbol)
        return binance_symbol.lower()


class TiingoSymbolMapper(SymbolMapper):
    """
    Tiingo符号映射器类

    提供平台符号与Tiingo符号之间的双向转换功能。
    
    转换规则：
    - 平台符号：XAG/TAKER → Tiingo符号：xagusd
    - Tiingo符号：xauusd → 平台符号：XAU/TAKER
    """

    # 经典平台符号后缀，现在数据源符号也作为平台符号
    PLATFORM_SUFFIX = "/TAKER"

    # Tiingo符号后缀
    SOURCE_SUFFIX = "usd"

    # 平台符号正则表达式：{BASE}/TAKER
    PLATFORM_SYMBOL_PATTERN = re.compile(r"^([A-Z0-9]+)/TAKER$")

    # Tiingo符号正则表达式：{BASE}{QUOTE} (不区分大小写，后缀至少3位，覆盖常见货币代码)
    SOURCE_SYMBOL_PATTERN = re.compile(r"^([a-zA-Z0-9]+)([a-zA-Z]{3,})$", re.IGNORECASE)

    def to_data_source_symbol(self, platform_symbol: str) -> str:
        """
        将平台符号转换为Tiingo符号。

        Args:
            platform_symbol: 平台市场符号（如 XAU/TAKER、XAUUSD、UERUSDT）

        Returns:
            Tiingo市场符号（如 xauusd）

        Raises:
            ValueError: 如果平台符号格式无效

        Examples:
            >>> TiingoSymbolMapper().to_data_source_symbol("XAU/TAKER")
            'xauusd'
            >>> TiingoSymbolMapper().to_data_source_symbol("XAG/TAKER")
            'xagusd'
        """
        if not platform_symbol:
            raise ValueError("Platform symbol cannot be empty")

        # 转换为大写以确保一致性
        platform_symbol = platform_symbol.upper()

        # 验证格式
        match = self.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        if not match:
            # USDT转USD
            if platform_symbol.startswith("USDT") or platform_symbol.endswith("USDT"):
                return platform_symbol.replace("USDT", "USD").lower()
            # 其他情况直接返回小写
            return platform_symbol.lower()
        # 提取基础货币并添加 usd 后缀（小写）
        base_currency = match.group(1)
        return f"{base_currency.lower()}{self.SOURCE_SUFFIX}"

    def to_classic_platform_symbol(self, data_source_symbol: str) -> str:
        """
        将Tiingo符号转换为经典平台符号。

        Args:
            data_source_symbol: Tiingo市场符号（如 xauusd, usdjpy）

        Returns:
            平台经典市场符号（如 XAU/TAKER）

        Raises:
            ValueError: 如果Tiingo符号格式无效

        Examples:
            >>> TiingoSymbolMapper().to_classic_platform_symbol("xauusd")
            'XAU/TAKER'
            >>> TiingoSymbolMapper().to_classic_platform_symbol("XAGUSD")
            'XAG/TAKER'
            >>> TiingoSymbolMapper().to_classic_platform_symbol("usdjpy")
            'USD/TAKER'
        """
        if not data_source_symbol:
            raise ValueError("Tiingo symbol cannot be empty")

        # 转换为小写以确保一致性
        data_source_symbol = data_source_symbol.lower()

        # 验证格式
        match = self.SOURCE_SYMBOL_PATTERN.match(data_source_symbol)
        if not match:
            raise ValueError(
                f"Invalid Tiingo symbol format: {data_source_symbol}. "
                f"Expected format: {{BASE}}{{QUOTE}} (e.g., xauusd, usdjpy)"
            )

        # 提取基础货币并添加 /TAKER 后缀（大写）
        base_currency = match.group(1)
        return f"{base_currency.upper()}{self.PLATFORM_SUFFIX}"

    def is_valid_platform_symbol_format(self, symbol: str) -> bool:
        """
        检查是否为有效的平台符号。

        Args:
            symbol: 待检查的符号

        Returns:
            如果是有效的平台符号返回 True，否则返回 False
        """
        if not symbol:
            return False
        return bool(self.PLATFORM_SYMBOL_PATTERN.match(symbol.upper()))

class TradingViewSymbolMapper(SymbolMapper):
    """
    TradingView 符号映射器类

    提供平台符号与 TradingView 符号之间的双向转换功能。

    TradingView 符号格式: {EXCHANGE}:{SYMBOL} (如 BINANCE:BTCUSDT, INDEX:NKY)
    平台符号格式: {BASE}/TAKER (如 BTC/TAKER) 或直接的数据源符号
    """

    # 经典平台符号后缀
    PLATFORM_SUFFIX = "/TAKER"

    # TradingView 符号严格的正则表达式: {EXCHANGE}:{SYMBOL}
    SOURCE_SYMBOL_PATTERN = re.compile(r'^([A-Za-z0-9_]*:?)([A-Za-z0-9._-]+)$')

    # 经典平台符号正则表达式: {BASE}/TAKER
    PLATFORM_SYMBOL_PATTERN = re.compile(r'^([A-Z0-9]+)/TAKER$')

    # 默认交易所映射（用于从平台符号推断 TradingView 符号）
    DEFAULT_EXCHANGES = {
        'BTC': 'BINANCE',
        'ETH': 'BINANCE',
        'SOL': 'BINANCE',
        'ADA': 'BINANCE',
        'XRP': 'BINANCE',
        'NKY': 'INDEX',  # 日经225
        'HSI': 'HSI',  # 恒生指数
        'SPX': 'INDEX',  # 标普500
        'DJI': 'INDEX',  # 道琼斯
        'NDX': 'INDEX',  # 纳斯达克100
        'AAPL': 'NASDAQ',
        'MSFT': 'NASDAQ',
        'GOOGL': 'NASDAQ',
        'AMZN': 'NASDAQ',
        'TSLA': 'NASDAQ',
        'IBM': 'NYSE',
    }

    def to_data_source_symbol(self, platform_symbol: str) -> str:
        """
        将平台符号转换为 TradingView 符号。

        Args:
            platform_symbol: 平台市场符号（如 BTC/TAKER、BINANCE:BTCUSDT）

        Returns:
            TradingView 市场符号（如 BINANCE:BTCUSDT）

        Raises:
            ValueError: 如果平台符号格式无效

        Examples:
            >>> TradingViewSymbolMapper().to_data_source_symbol("BTC/TAKER")
            'BINANCE:BTCUSDT'
            >>> TradingViewSymbolMapper().to_data_source_symbol("NKY/TAKER")
            'INDEX:NKY'
        """
        if not platform_symbol:
            raise ValueError("Platform symbol cannot be empty")

        # 转换为大写以确保一致性
        platform_symbol = platform_symbol.upper()

        # 检查是否已经是 TradingView 格式。现在基本平台符号和源符号都一样。
        if self.SOURCE_SYMBOL_PATTERN.match(platform_symbol):
            return platform_symbol

        # 验证并解析经典平台符号，基本不使用经典平台符号了现在
        match = self.PLATFORM_SYMBOL_PATTERN.match(platform_symbol)
        if not match:
            # 尝试直接作为基础货币处理
            base_currency = platform_symbol.replace('USDT', '').replace('USD', '')
            if base_currency in self.DEFAULT_EXCHANGES:
                exchange = self.DEFAULT_EXCHANGES[base_currency]
                suffix = 'USDT' if exchange == 'BINANCE' else ''
                return f"{exchange}:{base_currency}{suffix}"
            else:  # 不严格的也能用
                return platform_symbol

        # 提取基础货币
        base_currency = match.group(1)

        # 查找默认交易所
        exchange = self.DEFAULT_EXCHANGES.get(base_currency, 'BINANCE')

        # 根据交易所类型添加适当的后缀
        if exchange == 'BINANCE':
            return f"{exchange}:{base_currency}USDT"
        else:
            return f"{exchange}:{base_currency}"

    def to_classic_platform_symbol(self, data_source_symbol: str) -> str:
        """
        将 TradingView 符号转换为经典平台符号。

        Args:
            data_source_symbol: TradingView 市场符号（如 BINANCE:BTCUSDT）

        Returns:
            经典平台市场符号（如 BTC/TAKER）

        Raises:
            ValueError: 如果 TradingView 符号格式无效

        Examples:
            >>> TradingViewSymbolMapper().to_classic_platform_symbol("BINANCE:BTCUSDT")
            'BTC/TAKER'
            >>> TradingViewSymbolMapper().to_classic_platform_symbol("INDEX:NKY")
            'NKY/TAKER'
        """
        if not data_source_symbol:
            raise ValueError("TradingView symbol cannot be empty")

        # 转换为大写以确保一致性
        data_source_symbol = data_source_symbol.upper()

        # 验证格式
        match = self.SOURCE_SYMBOL_PATTERN.match(data_source_symbol)
        if not match:
            raise ValueError(
                f"Invalid TradingView symbol format: {data_source_symbol}. "
                f"Expected format: {{EXCHANGE}}:{{SYMBOL}} (e.g., BINANCE:BTCUSDT)"
            )

        # 提取 symbol 部分（去掉交易所前缀）
        symbol_part = match.group(2)

        # 去掉常见后缀（USDT, USD）获取基础货币
        base_currency = symbol_part.replace('USDT', '').replace('USD', '')

        return f"{base_currency}{self.PLATFORM_SUFFIX}"

    def is_valid_platform_symbol_format(self, symbol: str) -> bool:
        """
        检查是否为有效的平台符号格式。

        Args:
            symbol: 待检查的符号

        Returns:
            如果是有效的平台符号返回 True，否则返回 False
        """
        return bool(symbol)
