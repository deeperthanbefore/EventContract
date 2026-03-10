import logging
from datetime import datetime, timezone
from typing import Optional

import redis.asyncio as redis
import msgspec
from config import settings

logger = logging.getLogger(__name__)
logger.info("market_subscription_service JSON backend selected: msgspec")

# Redis 键前缀
SUBSCRIPTION_COUNT_KEY = "subscription_count:{symbol}"
SUBSCRIPTION_REQUEST_CHANNEL = "subscription_request:{symbol}"
SUBSCRIPTION_CANCEL_CHANNEL = "subscription_cancel:{symbol}"
MARKET_UPDATE_CHANNEL = "market_update:{symbol}"


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


async def get_market_redis_client() -> Optional[redis.Redis]:
    """
    获取用于市场数据的 Redis 客户端 (DB 2)
    """
    try:
        redis_url = getattr(settings, 'PRICE_ENGINE_REDIS_URL', 'redis://redis:6379/2')
        client = redis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=None,
            max_connections=getattr(settings, "REDIS_MAX_CONNECTIONS", 50),
            health_check_interval=getattr(settings, "REDIS_HEALTH_CHECK_INTERVAL", 30),
        )
        await client.ping()
        logger.debug(
            "Market Redis client created: url=%s max_connections=%s",
            redis_url,
            getattr(settings, "REDIS_MAX_CONNECTIONS", 50),
        )
        return client
    except Exception as e:
        logger.error(f"Failed to connect to Redis for market data: {e}")
        return None

async def increment_subscription_count(
        redis_client: redis.Redis,
        symbol: str
) -> int:
    """
    增加订阅计数
    """
    key = SUBSCRIPTION_COUNT_KEY.format(symbol=symbol)
    count = await redis_client.incr(key)
    logger.info(f"Subscription count incremented for {symbol}: {count}")
    return count


async def decrement_subscription_count(
        redis_client: redis.Redis,
        symbol: str
) -> int:
    """
    减少订阅计数
    """
    key = SUBSCRIPTION_COUNT_KEY.format(symbol=symbol)
    count = await redis_client.decr(key)
    # 确保计数不会小于 0
    if count < 0:
        await redis_client.set(key, 0)
        count = 0
    logger.info(f"Subscription count decremented for {symbol}: {count}")
    return count


async def publish_subscription_request(
        redis_client: redis.Redis,
        symbol: str
):
    """
    发布订阅请求通知
    """
    channel = SUBSCRIPTION_REQUEST_CHANNEL.format(symbol=symbol)
    message = _json_dumps({
        "symbol": symbol,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    await redis_client.publish(channel, message)
    logger.info(f"Published subscription request for {symbol}")


async def publish_subscription_cancel(
        redis_client: redis.Redis,
        symbol: str
):
    """
    发布取消订阅通知
    """
    channel = SUBSCRIPTION_CANCEL_CHANNEL.format(symbol=symbol)
    message = _json_dumps({
        "symbol": symbol,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    await redis_client.publish(channel, message)
    logger.info(f"Published subscription cancel for {symbol}")

async def handle_subscribe(redis_client: redis.Redis, symbol: str) -> int:
    """
    处理订阅逻辑：增加计数，如果是第一个订阅者则发送请求
    """
    count = await increment_subscription_count(redis_client, symbol)
    if count == 1:
        await publish_subscription_request(redis_client, symbol)
    return count

async def handle_unsubscribe(redis_client: redis.Redis, symbol: str) -> int:
    """
    处理取消订阅逻辑：减少计数，如果是最后一个订阅者则发送取消请求
    """
    count = await decrement_subscription_count(redis_client, symbol)
    if count == 0:
        await publish_subscription_cancel(redis_client, symbol)
    return count
