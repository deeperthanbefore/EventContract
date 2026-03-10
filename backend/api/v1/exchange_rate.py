"""
汇率相关的 API 端点

提供汇率查询接口
"""
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
import httpx
import msgspec

from schemas.response import SuccessResponse
from redis_client import RedisClient
from api.deps import get_redis_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/exchange-rate", tags=["汇率"])


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


def _json_dumps(payload) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class ExchangeRateResponse(BaseModel):
    """汇率响应模型"""
    rate: str = Field(..., description="汇率值")
    updated_at: str = Field(..., description="更新时间（ISO 8601 格式）")


@router.get(
    "/usdt-cny",
    response_model=SuccessResponse[ExchangeRateResponse],
    summary="获取 USDT/CNY 汇率"
)
async def get_usdt_cny_rate(redis_client: RedisClient = Depends(get_redis_client)):
    """
    获取 USDT 对人民币的汇率
    
    使用 CoinGecko API 获取 USDT 的 CNY 价格，并缓存 1 小时
    
    Args:
        redis_client: Redis 客户端（依赖注入）
    
    Returns:
        SuccessResponse[ExchangeRateResponse]: 包含汇率和更新时间
    
    Note:
        - 优先从缓存获取汇率（TTL: 1 小时）
        - 缓存未命中时调用 CoinGecko API
        - API 失败时返回默认汇率 7.2
    """
    logger.info("USDT/CNY 汇率查询开始, json_backend=msgspec")
    cache_key = "exchange_rate:usdt_cny"
    cache_ttl = 3600  # 1 小时
    
    # 1. 尝试从缓存获取
    try:
        cached_data = await redis_client.get(cache_key)
        if cached_data:
            data = _json_loads(cached_data)
            logger.info("汇率缓存命中, json_backend=msgspec")
            return SuccessResponse(
                success=True,
                data=ExchangeRateResponse(**data)
            )
    except Exception as e:
        logger.warning(f"读取汇率缓存失败: {e}")
    
    # 2. 调用 CoinGecko API 获取 USDT 的 CNY 价格
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={
                    "ids": "tether",  # USDT 的 CoinGecko ID
                    "vs_currencies": "cny"
                }
            )
            response.raise_for_status()
            
            raw_content = response.content
            if isinstance(raw_content, (bytes, bytearray, str)):
                data = _json_loads(raw_content)
                logger.debug("CoinGecko response parsed via msgspec from raw content")
            else:
                # 兼容测试场景中的 MagicMock 响应对象
                logger.warning(
                    "CoinGecko response content type is unexpected (%s), "
                    "fallback to response.json()",
                    type(raw_content).__name__
                )
                data = response.json()
            
            # 提取 USDT 的 CNY 价格
            if "tether" in data and "cny" in data["tether"]:
                rate = str(data["tether"]["cny"])
                updated_at = datetime.now(timezone.utc).isoformat()
                logger.info(f"成功获取 USDT/CNY 汇率: {rate}")
            else:
                raise ValueError("CoinGecko API 返回数据格式错误")
                
    except Exception as e:
        logger.error(f"获取 USDT/CNY 汇率失败: {e}")
        rate = "7.2"  # 默认汇率
        updated_at = datetime.now(timezone.utc).isoformat()
    
    # 3. 存储到缓存
    response_data = {
        "rate": rate,
        "updated_at": updated_at
    }
    
    try:
        await redis_client.set(
            cache_key,
            _json_dumps(response_data),
            cache_ttl
        )
        logger.info(f"汇率已缓存: {cache_key}, TTL={cache_ttl}s, json_backend=msgspec")
    except Exception as e:
        logger.warning(f"缓存汇率失败: {e}")
    
    # 4. 返回响应
    return SuccessResponse(
        success=True,
        data=ExchangeRateResponse(**response_data)
    )
