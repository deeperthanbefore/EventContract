"""
注册防刷服务

基于客户端 IP 记录注册次数，并在达到阈值后进行临时封禁。
"""
import logging
from typing import Optional

from fastapi import Request

from config import settings
from redis_client import RedisClient

logger = logging.getLogger(__name__)


class RegistrationAbuseService:
    """注册防刷服务"""

    KEY_PREFIX = "register:ip"

    @staticmethod
    def get_client_ip(request: Request) -> str:
        """
        获取客户端 IP（优先取 X-Forwarded-For 的首个地址）
        """
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
            if client_ip:
                return client_ip

        return request.client.host if request.client else "unknown"

    def _counter_key(self, client_ip: str) -> str:
        return f"{self.KEY_PREFIX}:counter:{client_ip}"

    def _blocked_key(self, client_ip: str) -> str:
        return f"{self.KEY_PREFIX}:blocked:{client_ip}"

    async def is_blocked(self, redis_client: RedisClient, client_ip: str) -> tuple[bool, Optional[int]]:
        """
        检查 IP 是否在封禁名单中。

        Returns:
            (is_blocked, ttl_seconds)
        """
        if not redis_client.is_connected or not redis_client._client:
            logger.warning(
                "[REG_ABUSE] Redis 不可用，跳过封禁校验: ip=%s",
                client_ip,
            )
            return False, None

        blocked_key = self._blocked_key(client_ip)
        try:
            blocked = await redis_client._client.exists(blocked_key)
            if not blocked:
                return False, None

            ttl_seconds = await redis_client._client.ttl(blocked_key)
            ttl_value = ttl_seconds if ttl_seconds and ttl_seconds > 0 else None
            logger.warning(
                "[REG_ABUSE] 命中注册封禁: ip=%s, ttl_seconds=%s",
                client_ip,
                ttl_value,
            )
            return True, ttl_value
        except Exception as exc:
            logger.error(
                "[REG_ABUSE] 校验封禁状态失败，降级放行: ip=%s, error=%s",
                client_ip,
                exc,
                exc_info=True,
            )
            return False, None

    async def record_successful_registration(
        self,
        redis_client: RedisClient,
        client_ip: str,
    ) -> tuple[int, bool]:
        """
        记录成功注册次数；达到阈值后写入封禁键。

        Returns:
            (current_count, blocked_now)
        """
        if not redis_client.is_connected or not redis_client._client:
            logger.warning(
                "[REG_ABUSE] Redis 不可用，跳过注册计数: ip=%s",
                client_ip,
            )
            return 0, False

        counter_key = self._counter_key(client_ip)
        blocked_key = self._blocked_key(client_ip)
        window_seconds = settings.REGISTRATION_IP_BLOCK_SECONDS
        threshold = settings.REGISTRATION_IP_LIMIT

        try:
            current_count = await redis_client._client.incr(counter_key)
            if current_count == 1:
                await redis_client._client.expire(counter_key, window_seconds)

            logger.info(
                "[REG_ABUSE] 注册计数更新: ip=%s, count=%s, threshold=%s",
                client_ip,
                current_count,
                threshold,
            )

            blocked_now = False
            if current_count >= threshold:
                await redis_client._client.set(blocked_key, "1", ex=window_seconds)
                blocked_now = True
                logger.warning(
                    "[REG_ABUSE] IP 达到阈值并封禁: ip=%s, count=%s, block_seconds=%s",
                    client_ip,
                    current_count,
                    window_seconds,
                )

            return int(current_count), blocked_now
        except Exception as exc:
            logger.error(
                "[REG_ABUSE] 记录注册次数失败: ip=%s, error=%s",
                client_ip,
                exc,
                exc_info=True,
            )
            return 0, False
