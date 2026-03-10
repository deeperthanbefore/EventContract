"""Application configuration management."""

from pydantic_settings import BaseSettings
from typing import List, Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database configuration
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/instantcontract"
    SQL_ECHO: bool = True
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    # JWT configuration
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_HOURS: int = 24
    JWT_REFRESH_WINDOW_HOURS: int = 24
    USER_LOGIN_NONCE_EXPIRE_SECONDS: int = 300

    # Application configuration
    APP_NAME: str = "instantContract API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    OPEN_POSITION_API_ENABLED: bool = False  # 临时开关：是否允许创建开仓订单
    LOG_LOKI_ENABLED: bool = False
    LOG_LOKI_URL_ROOT: str = "https://loki-test.up.railway.app"
    LOG_LOKI_APP: str = "instantcontract-backend"
    LOG_LOKI_ENV: str = "development"
    LOG_LOKI_TIMEOUT_SECONDS: int = 5
    LOG_LOKI_USERNAME: Optional[str] = None
    LOG_LOKI_PASSWORD: Optional[str] = None

    # CORS configuration
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # Frontend URL
    FRONTEND_URL: str = "http://localhost:3000"

    # Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 60
    REGISTRATION_IP_LIMIT: int = 10
    REGISTRATION_IP_BLOCK_SECONDS: int = 86400

    # Celery configuration
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/0"
    REDBEAT_REDIS_URL: Optional[str] = None

    # Redis 缓存配置
    REDIS_CACHE_URL: str = "redis://redis:6379/1"
    REDIS_CACHE_TTL: int = 86400  # 24 小时（CoinGecko 数据缓存）
    REDIS_EXCHANGE_RATE_TTL: int = 3600  # 1 小时（汇率缓存）

    # Redis 连接池配置（优化并发场景）
    REDIS_CONNECTION_TIMEOUT: int = 5  # 连接超时（秒）
    REDIS_OPERATION_TIMEOUT: int = 5  # 操作超时（秒），增加以避免并发阻塞
    REDIS_MAX_CONNECTIONS: int = 50  # 连接池最大连接数（支持高并发）
    REDIS_HEALTH_CHECK_INTERVAL: int = 30  # 健康检查间隔（秒）

    # 价格引擎 Redis 配置（与价格引擎使用相同的数据库）
    PRICE_ENGINE_REDIS_URL: str = "redis://redis:6379/2"

    # 价格缓存配置（需求：2.3）
    PRICE_CACHE_MAX_AGE: float = 2.0  # 缓存价格最大有效期（秒）

    # Environment
    ENVIRONMENT: str = "development"

    # Chain service
    CHAIN_SERVICE_URL: str = "https://bsc-collection-production.up.railway.app/api/chain"

    # 币安 API 配置
    BINANCE_API_BASE_URL: str = "https://fapi.binance.com"  # U本位永续合约API

    # BSC 节点配置
    # main
    #BSC_NODE_URL: str = "https://bsc-mainnet.nodereal.io/v1/00f8f6cbab934a03886964a79c7c6bce"
    # test
    BSC_NODE_URL: str = "https://bsc-testnet.blockpi.network/v1/rpc/b8443c276603040fb6eee8e459c1c454de8912ce"

    # 项目合约地址
    # test
    PROJECT_CONTRACT_ADDRESS: str = "0xF421255cd40f62e3f1Ce78c891245522D1967A56"
    # main
    # PROJECT_CONTRACT_ADDRESS: str = "0x1989a87ff22062234e1d61a77Dd86ff4aC3975f4"

    # Tiingo API 配置
    TIINGO_API_TOKEN: str = "your_token"  # Tiingo API Token
    TIINGO_SYMBOLS: set = {
        "xauusd",  # 黄金兑美元
        "xagusd",  # 白银兑美元
        "copperusd",  # 铜兑美元
        "oilusd",  # 原油兑美元
        "eurusd",  # 欧元兑美元
        "gbpusd",  # 英镑兑美元
        "audusd",  # 澳元兑美元
        "nzdusd",  # 纽元兑美元
        "usdjpy",  # 美元兑日元
        "usdcad",  # 美元兑加元
    }

    # TradingView API 配置
    TRADINGVIEW_SYMBOLS: set = {
        "NKY",  # 日经225指数
        "HSI",  # 恒生指数
    }
    # 数据源配置（顺序决定优先级，最后一个兜底）
    DATA_SOURCE_TYPES: list = ["binance", "tiingo", "tradingview"]

    # 手动市场数据源映射（最高优先级）
    MANUAL_MARKET_DATASOURCE_MAPPING: dict = {
        # 'XAU/TAKER': 'tiingo',
        # 'XAG/TAKER': 'tiingo'
    }

    # UniLive 第三方用户信息接口
    UNILIVE_API_BASE_URL: str = "https://app.unilive.io"

    # 外部系统 API Key（用于 /users/external-relations 等对外接口）
    EXTERNAL_API_KEY: str = "ec-external-api-key-2026"

    # 合约签名私钥（用于 recharge/join 等合约调用的后端签名）
    CONTRACT_SIGNER_PRIVATE_KEY: str = ""

    # 提币合约配置
    WITHDRAW_CONTRACT_ADDRESS: str = ""     # 出金地址
    BSC_CHAIN_ID: int = 56                  # BSC链ID,testnet:97

    # 最小提币数量
    MIN_WITHDRAW_USDT: int = 10             # USDT 最小提币数量
    MIN_WITHDRAW_TAKER: int = 100           # TAKER 最小提币数量

    # 提币手续费（合约扣费，此处仅作配置预留，暂未使用）
    WITHDRAW_FEE_USDT: int = 1              # USDT 提币手续费
    WITHDRAW_FEE_TAKER: int = 50            # TAKER 提币手续费

    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_REGION: str = "ap-east-1"
    AWS_S3_BUCKET_NAME: str = "axi-contract-bucket"
    AWS_S3_BASE_URL: Optional[str] = None
    AWS_S3_ACL: str = "public-read"

    class Config:
        env_file = ".env"
        case_sensitive = True


# Global settings instance
settings = Settings()
