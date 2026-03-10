"""频率限制中间件"""
import logging
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Dict
from datetime import datetime, timedelta, timezone
from collections import defaultdict
import asyncio
from config import settings
from schemas.response import ErrorResponse, ErrorDetail, ErrorCode
logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    频率限制中间件
    
    实现基于 IP 和用户的请求频率限制
    """
    
    def __init__(self, app, rate_limit_per_minute: int = None):
        super().__init__(app)
        self.rate_limit_per_minute = rate_limit_per_minute or settings.RATE_LIMIT_PER_MINUTE
        
        # 存储请求记录: {key: [(timestamp, count), ...]}
        self._requests: Dict[str, list] = defaultdict(list)
        self._lock = asyncio.Lock()
        
        # 登录端点的特殊限制（更严格）
        self.login_rate_limit = 5  # 5 次/分钟

        asyncio.create_task(self.cleanup_old_records())
    
    async def dispatch(self, request: Request, call_next):
        """
        处理请求并应用频率限制
        
        Args:
            request: 请求对象
            call_next: 下一个中间件或路由处理器
        
        Returns:
            响应对象
        """
        # 获取客户端标识
        client_id = self._get_client_id(request)
        
        # 确定频率限制
        rate_limit = self._get_rate_limit(request)
        
        # 检查频率限制
        async with self._lock:
            if not await self._check_rate_limit(client_id, rate_limit):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content=ErrorResponse(
                        success=False,
                        error=ErrorDetail(
                            code=ErrorCode.RATE_LIMIT_EXCEEDED,
                            message="Too many requests, please try again later",
                            details={
                                "rate_limit": rate_limit,
                                "window": "1 minute"
                            }
                        )
                    ).model_dump()
                )
        
        # 继续处理请求
        response = await call_next(request)
        return response
    
    def _get_client_id(self, request: Request) -> str:
        """
        获取客户端唯一标识
        
        优先使用用户 ID（从 JWT Token 提取），否则使用 IP 地址
        
        Args:
            request: 请求对象
        
        Returns:
            客户端标识字符串
        """
        # 尝试从 Authorization 头提取用户信息
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
            try:
                # 简单提取，不完整验证（避免循环依赖）
                from utils.jwt import decode_jwt_token
                payload = decode_jwt_token(token)
                user_id = payload.get("sub")
                if user_id:
                    return f"user:{user_id}"
            except Exception:
                pass
        
        # 使用 IP 地址作为标识
        # 优先使用 X-Forwarded-For（反向代理场景）
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # 取第一个 IP（客户端真实 IP）
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"
        
        return f"ip:{client_ip}"
    
    def _get_rate_limit(self, request: Request) -> int:
        """
        根据请求路径确定频率限制
        
        Args:
            request: 请求对象
        
        Returns:
            每分钟允许的请求次数
        """
        # 登录端点使用更严格的限制
        if request.url.path.endswith("/auth/login"):
            return self.login_rate_limit
        
        # 其他端点使用默认限制
        return self.rate_limit_per_minute
    
    async def _check_rate_limit(self, client_id: str, rate_limit: int) -> bool:
        """
        检查是否超过频率限制
        
        Args:
            client_id: 客户端标识
            rate_limit: 频率限制（每分钟请求数）
        
        Returns:
            True 如果未超限，False 如果超限
        """
        now = datetime.now(timezone.utc)
        window_start = now - timedelta(minutes=1)
        
        # 清理过期记录
        self._requests[client_id] = [
            timestamp for timestamp in self._requests[client_id]
            if timestamp > window_start
        ]
        
        # 检查当前窗口内的请求数
        current_count = len(self._requests[client_id])
        
        if current_count >= rate_limit:
            return False
        
        # 记录本次请求
        self._requests[client_id].append(now)
        
        return True
    
    async def cleanup_old_records(self):
        """
        定期清理过期的请求记录（可选的后台任务）
        """
        while True:
            await asyncio.sleep(60)  # 每分钟清理一次
            async with self._lock:
                now = datetime.now(timezone.utc)
                window_start = now - timedelta(minutes=2)  # 保留 2 分钟内的记录
                
                # 清理所有客户端的过期记录
                for client_id in list(self._requests.keys()):
                    self._requests[client_id] = [
                        timestamp for timestamp in self._requests[client_id]
                        if timestamp > window_start
                    ]
                    
                    # 删除空记录
                    if not self._requests[client_id]:
                        del self._requests[client_id]
            # 日志记录当前self._requests
            # logger.info(f"Current requests: {self._requests}")