"""Price Engine configuration management."""

from pydantic_settings import BaseSettings
from typing import Optional, Set


class Settings(BaseSettings):
    """Price Engine settings loaded from environment variables."""

    # Database configuration
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@postgres:5432/instantcontract"
    DB_POOL_SIZE: int = 1
    DB_MAX_OVERFLOW: int = 0

    # Redis configuration
    REDIS_URL: str = "redis://redis:6379/2"
    REDIS_CONNECTION_TIMEOUT: int = 5  # 连接超时（秒）
    REDIS_OPERATION_TIMEOUT: int = 2  # 操作超时（秒）
    REDIS_MAX_CONNECTIONS: int = 20  # Redis 连接池上限
    REDIS_HEALTH_CHECK_INTERVAL: int = 30  # Redis 连接健康检查间隔（秒）
    REDIS_RETRY_ON_TIMEOUT: bool = True  # Redis 操作超时时是否重试
    REDIS_CIRCUIT_BREAKER_THRESHOLD: int = 10  # 熔断阈值：连续失败次数
    REDIS_CIRCUIT_BREAKER_COOLDOWN: int = 5  # 熔断冷却时间（秒）
    REDIS_ERROR_LOG_WINDOW_SECONDS: int = 5  # 同类 Redis 错误日志限频窗口（秒）
    REDIS_WARN_LOG_WINDOW_SECONDS: int = 5  # 同类 Redis 警告日志限频窗口（秒）

    # Binance WebSocket configuration
    BINANCE_WS_URL: str = "wss://fstream.binance.com/stream"  # U本位永续合约WebSocket
    BINANCE_API_URL: str = "https://fapi.binance.com"  # U本位永续合约API
    BINANCE_WS_RECONNECT_DELAY: int = 5  # 初始重连延迟（秒）
    BINANCE_WS_MAX_RECONNECT_DELAY: int = 80  # 最大重连延迟（秒）
    BINANCE_WS_MAX_RETRIES: int = 5  # 最大重试次数

    # Tiingo WebSocket configuration
    TIINGO_API_TOKEN: str = "your_token"  # Tiingo API Token
    # Tiingo WebSocket 端点配置（支持多路连接）
    TIINGO_WS_ENDPOINTS: dict = {
        'fx': 'wss://api.tiingo.com/fx',  # 外汇/大宗商品
        'iex': 'wss://api.tiingo.com/iex'  # 股票 # todo 暂缺对应的HTTP接口。但是鉴于TradingView的实现，这个应该也不是太紧急
    }
    # Tiingo thresholdLevel配置（每个端点不同）
    TIINGO_THRESHOLD_LEVELS: dict = {
        'fx': 5,  # 外汇/大宗商品
        'iex': 6  # 股票
    }
    # tiingo_symbols
    TIINGO_SYMBOLS: Set[str] = {
        "xauusd",  # 黄金兑美元
        "xagusd",  # 白银兑美元
        "copperusd",  # 铜兑美元
        "oilusd",  # 原油兑美元
        "eurusd",  # 欧元兑美元
        "gbpusd",  # 英镑兑美元
        "audusd",  # 澳元兑美元
        "nzdusd",  # 纽元兑美元
        'usdjpy',
        'usdcad'
    }

    # TradingView WebSocket configuration
    TRADINGVIEW_BRIDGE_PATH: Optional[str] = None  # Node.js bridge 脚本路径，None 则使用默认路径
    # TradingView 支持的市场符号配置 # todo 自动获取
    TRADINGVIEW_SYMBOLS: Set[str] = {
        "NKY",  # 日经225指数
        "HSI",  # 恒生指数
    }

    # Data source configuration 顺序很重要 最后一个兜底
    DATA_SOURCE_TYPES: list = ['binance', 'tiingo', 'tradingview']

    # Manual market datasource mapping (highest priority)
    MANUAL_MARKET_DATASOURCE_MAPPING: dict = {
        'XAU/TAKER': 'tiingo',
        'XAG/TAKER': 'tiingo'
    }

    # Price Engine configuration
    HEALTH_CHECK_PORT: int = 8001
    LOG_LEVEL: str = "INFO"
    LOG_LOKI_ENABLED: bool = False
    LOG_LOKI_URL_ROOT: str = "https://loki-test.up.railway.app"
    LOG_LOKI_APP: str = "instantcontract-price-engine"
    LOG_LOKI_ENV: str = "development"
    LOG_LOKI_TIMEOUT_SECONDS: int = 5
    LOG_LOKI_USERNAME: Optional[str] = None
    LOG_LOKI_PASSWORD: Optional[str] = None

    # Price calculation configuration
    OFFSET_RECOVERY_RATE: float = 0.1  # 偏移比例恢复速率，指一小时恢复的偏移比例
    DEFAULT_PRICE_PRECISION: int = 8  # 默认价格精度

    # Cache configuration
    PRICE_CACHE_TTL: int = 10  # Redis 价格缓存 TTL（秒）
    EXCHANGE_INFO_CACHE_TTL: int = 86400  # 交易对信息缓存 TTL（24小时）
    PRICE_RECORD_CACHE_TTL: int = 3600  # 价格记录缓存 TTL（1小时）

    # Price history configuration (Requirements 1.4, 3.3)
    PRICE_HISTORY_TTL: int = 120  # 价格历史有效期（秒）
    PRICE_HISTORY_CLEANUP_INTERVAL: int = 30  # 清理任务执行间隔（秒）

    # Subscription management
    UNSUBSCRIBE_COUNTDOWN: int = 60  # 取消订阅倒计时（秒）
    CLEANUP_INTERVAL: int = 60  # 过期目标清理间隔（秒）

    # Database storage
    DB_INSERT_MAX_RETRIES: int = 3  # 数据库插入最大重试次数
    DB_INSERT_RETRY_DELAY: int = 1  # 数据库插入重试延迟（秒）

    # Heartbeat configuration
    SSE_HEARTBEAT_INTERVAL: int = 30  # SSE 心跳间隔（秒）

    # Environment
    ENVIRONMENT: str = "development"
    TZ: str = "UTC"

    class Config:
        env_file = ".env"
        case_sensitive = True


# Global settings instance
settings = Settings()
