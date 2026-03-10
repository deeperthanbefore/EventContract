"""
CoinGecko API 服务模块

提供与 CoinGecko API 交互的功能，获取加密货币市场数据
"""
import logging
from typing import Dict, List, Optional, Tuple
import httpx
import msgspec

logger = logging.getLogger(__name__)
logger.info("CoinGeckoService JSON backend selected: msgspec")


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


def _json_dumps(payload) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class CoinGeckoService:
    """CoinGecko API 服务类，处理加密货币市场数据查询"""
    
    BASE_URL = "https://api.coingecko.com/api/v3"
    REQUEST_TIMEOUT = 10.0  # 请求超时时间（秒）
    CACHE_TTL = 86400  # 24 小时缓存过期时间
    CACHE_KEY_PREFIX = "coingecko"  # 缓存键前缀
    
    # 币种符号到链 ID 和合约地址的映射
    # chain_id: 0=平台内部, 1=Ethereum, 56=BSC, 137=Polygon, 42161=Arbitrum, 10=Optimism
    SYMBOL_MAPPING: Dict[str, Tuple[int, Optional[str]]] = {
        # 平台币
        "TAKER": (0, None),
        
        # Ethereum 主网资产
        "ETH": (1, "0x0"),  # Native token
        "USDT": (1, "0xdac17f958d2ee523a2206206994597c13d831ec7"),
        "USDC": (1, "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),
        "WBTC": (1, "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"),
        "DAI": (1, "0x6b175474e89094c44da98b954eedeac495271d0f"),
        
        # BSC 资产
        "BNB": (56, "0x0"),  # Native token
        
        # Polygon 资产
        "MATIC": (137, "0x0"),  # Native token
        
        # Arbitrum 资产
        "ARB": (42161, "0x912ce59144191c1204e64559fe8253a0e49e6548"),
        
        # Optimism 资产
        "OP": (10, "0x4200000000000000000000000000000000000042"),
    }
    
    # CoinGecko ID 到币种符号的映射
    COINGECKO_ID_TO_SYMBOL: Dict[str, str] = {
        "bitcoin": "BTC",
        "ethereum": "ETH",
        "tether": "USDT",
        "usd-coin": "USDC",
        "binancecoin": "BNB",
        "matic-network": "MATIC",
        "wrapped-bitcoin": "WBTC",
        "dai": "DAI",
        "arbitrum": "ARB",
        "optimism": "OP",
        "solana": "SOL",
        "cardano": "ADA",
        "dogecoin": "DOGE",
        "polkadot": "DOT",
        "avalanche-2": "AVAX",
    }
    
    def __init__(self, redis_client=None):
        """
        初始化 CoinGecko 服务
        
        Args:
            redis_client: Redis 客户端实例（可选）
        """
        self.redis_client = redis_client
    
    def _generate_cache_key(self, limit: int) -> str:
        """
        生成缓存键
        
        Args:
            limit: 币种数量限制
        
        Returns:
            str: 缓存键，格式为 "coingecko:top_coins:{limit}"
        """
        return f"{self.CACHE_KEY_PREFIX}:top_coins:{limit}"
    
    async def _get_from_cache(self, key: str) -> Optional[List[Dict]]:
        """
        从 Redis 缓存获取数据
        
        Args:
            key: 缓存键
        
        Returns:
            Optional[List[Dict]]: 缓存的币种数据，不存在或出错返回 None
        """
        if not self.redis_client or not self.redis_client.is_connected:
            return None
        
        try:
            cached_str = await self.redis_client.get(key)
            if cached_str:
                data = _json_loads(cached_str)
                logger.debug(f"缓存命中: {key}")
                return data
        except msgspec.DecodeError as e:
            logger.error(f"缓存数据反序列化失败 (key={key}): {e}")
            # 删除损坏的缓存
            await self.redis_client.delete(key)
        except Exception as e:
            logger.warning(f"从缓存读取数据失败 (key={key}): {e}")
        
        return None
    
    async def _set_to_cache(
        self,
        key: str,
        data: List[Dict]
    ) -> bool:
        """
        将数据存储到 Redis 缓存
        
        Args:
            key: 缓存键
            data: 币种数据
        
        Returns:
            bool: 是否存储成功
        """
        if not self.redis_client or not self.redis_client.is_connected:
            return False
        
        try:
            # 序列化数据
            cached_str = _json_dumps(data)
            
            # 存储到 Redis
            success = await self.redis_client.set(
                key,
                cached_str,
                self.CACHE_TTL
            )
            
            if success:
                logger.info(f"数据已缓存: {key}, TTL={self.CACHE_TTL}s")
            
            return success
        except (TypeError, ValueError) as e:
            logger.error(f"缓存数据序列化失败 (key={key}): {e}")
            return False
        except Exception as e:
            logger.error(f"存储数据到缓存失败 (key={key}): {e}")
            return False
    
    async def _fetch_from_api(self, limit: int) -> List[Dict]:
        """
        从 CoinGecko API 获取数据
        
        Args:
            limit: 返回数量
        
        Returns:
            List[Dict]: 币种信息列表
        
        Raises:
            httpx.HTTPError: API 请求失败
            httpx.TimeoutException: 请求超时
        """
        try:
            async with httpx.AsyncClient(timeout=self.REQUEST_TIMEOUT) as client:
                response = await client.get(
                    f"{self.BASE_URL}/coins/markets",
                    params={
                        "vs_currency": "usd",
                        "order": "market_cap_desc",
                        "per_page": limit,
                        "page": 1,
                        "sparkline": False,
                        "price_change_percentage": "24h"
                    }
                )
                response.raise_for_status()

                raw_content = response.content
                if isinstance(raw_content, (bytes, bytearray, str)):
                    coins = _json_loads(raw_content)
                    logger.debug("CoinGecko response parsed via msgspec from raw content")
                else:
                    # 兼容测试场景中的 MagicMock 响应对象
                    logger.warning(
                        "CoinGecko response content type is unexpected (%s), "
                        "fallback to response.json()",
                        type(raw_content).__name__
                    )
                    coins = response.json()
                
                # 转换数据格式
                result = []
                for coin in coins:
                    # 将 CoinGecko ID 映射到标准符号
                    symbol = self.COINGECKO_ID_TO_SYMBOL.get(
                        coin["id"],
                        coin["symbol"].upper()
                    )
                    
                    result.append({
                        "id": coin["id"],
                        "symbol": symbol,
                        "name": coin["name"],
                        "image": coin["image"],
                        "current_price": coin["current_price"],
                        "price_change_percentage_24h": coin.get("price_change_percentage_24h", 0.0),
                        "market_cap": coin.get("market_cap", 0)
                    })
                
                logger.info(f"从 CoinGecko API 获取 {len(result)} 个币种")
                return result
                
        except httpx.TimeoutException as e:
            logger.error(f"CoinGecko API 请求超时: {e}")
            raise
        except httpx.HTTPError as e:
            logger.error(f"CoinGecko API 请求失败: {e}")
            raise
        except Exception as e:
            logger.error(f"获取热门币种时发生未知错误: {e}")
            raise
    
    async def get_top_coins(self, limit: int = 10, force_refresh: bool = False) -> List[Dict]:
        """
        获取热门币种列表（带缓存）
        
        Args:
            limit: 返回数量，默认 10
            force_refresh: 是否强制刷新缓存，默认 False
        
        Returns:
            List[Dict]: 币种信息列表，每个字典包含：
                - id: CoinGecko ID
                - symbol: 币种符号（大写）
                - name: 币种名称
                - image: 图标 URL
                - current_price: 当前价格（USD）
                - price_change_percentage_24h: 24小时价格变化百分比
                - market_cap: 市值
        
        Raises:
            httpx.HTTPError: API 请求失败
            httpx.TimeoutException: 请求超时
        """
        # 1. 如果强制刷新，跳过缓存
        if force_refresh:
            logger.info(f"强制刷新缓存，直接调用 API")
            return await self._fetch_from_api(limit)
        
        # 2. 尝试从缓存获取
        cache_key = self._generate_cache_key(limit)
        cached_data = await self._get_from_cache(cache_key)
        
        if cached_data is not None:
            logger.info(f"缓存命中: {cache_key}")
            return cached_data
        
        # 3. 缓存未命中，调用 API
        logger.info(f"缓存未命中: {cache_key}，调用 CoinGecko API")
        data = await self._fetch_from_api(limit)
        
        # 4. 存储到缓存
        await self._set_to_cache(cache_key, data)
        
        return data
    
    def map_symbol_to_chain(self, symbol: str) -> Tuple[int, Optional[str]]:
        """
        将币种符号映射到链 ID 和合约地址
        
        Args:
            symbol: 代币符号（如 'USDT', 'ETH'，不区分大小写）
        
        Returns:
            Tuple[int, Optional[str]]: (chain_id, token_address)
                - chain_id: 链 ID
                - token_address: 合约地址（平台币为 None，native token 为 "0x0"）
        
        Note:
            如果符号不在映射表中，默认返回 Ethereum 主网 (chain_id=1) 和 None 地址
        """
        # 转换为大写进行查找
        normalized_symbol = symbol.upper()
        
        # 查找映射
        if normalized_symbol in self.SYMBOL_MAPPING:
            return self.SYMBOL_MAPPING[normalized_symbol]
        
        # 默认返回 Ethereum 主网
        logger.warning(
            f"币种符号 '{symbol}' 未在映射表中找到，"
            f"默认使用 Ethereum 主网 (chain_id=1)"
        )
        return (1, None)
    
    def get_taker_coin_data(self) -> Dict:
        """
        获取 TAKER 平台币的固定数据
        
        Returns:
            Dict: TAKER 币种信息，包含：
                - id: "taker"
                - symbol: "TAKER"
                - name: "TAKER Token"
                - image: 固定图标 URL
                - current_price: 1.0 (固定价格)
                - price_change_percentage_24h: 0.0
                - market_cap: 0
        """
        return {
            "id": "taker",
            "symbol": "TAKER",
            "name": "TAKER Token",
            "image": "https://bin.bnbstatic.com/images/web3-data/public/token/logos/4ae6f778a9794094ae9065f59a3fc6c1.png",
            "current_price": 1.0,
            "price_change_percentage_24h": 0.0,
            "market_cap": 0
        }
