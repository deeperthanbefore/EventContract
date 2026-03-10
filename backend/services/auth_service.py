"""
认证服务模块

提供用户认证相关的业务逻辑处理
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from models.user_login_nonce import UserLoginNonce
from utils.crypto import verify_eth_signature, generate_login_challenge_message
from utils.jwt import create_jwt_token, decode_jwt_token
from services.user_service import UserService
from config import settings

logger = logging.getLogger(__name__)


class AuthService:
    """认证服务类，处理用户认证相关的业务逻辑"""

    def __init__(self):
        self.user_service = UserService()

    def verify_signature(
            self,
            wallet_address: str,
            message: str,
            signature: str
    ) -> bool:
        """
        验证钱包签名
        
        Args:
            wallet_address: 钱包地址
            message: 原始消息
            signature: 签名
        
        Returns:
            bool: 签名是否有效
        """
        return verify_eth_signature(wallet_address, message, signature)

    async def login_or_register(
            self,
            wallet_address: str,
            referrer_code: str | None,
            session: AsyncSession
    ) -> User:
        """
        登录或注册用户
        
        如果用户已存在则返回现有用户，否则创建新用户
        
        Args:
            wallet_address: 钱包地址
            referrer_code: 邀请码（可选，仅在注册时使用）
            session: 数据库会话
        
        Returns:
            User: 用户对象
        """
        user, _ = await self.login_or_register_with_status(
            wallet_address=wallet_address,
            referrer_code=referrer_code,
            session=session,
        )
        return user

    async def login_or_register_with_status(
            self,
            wallet_address: str,
            referrer_code: str | None,
            session: AsyncSession
    ) -> tuple[User, bool]:
        """
        登录或注册用户，并返回是否新注册。

        Returns:
            tuple[User, bool]: (用户对象, 是否新创建)
        """
        # 查询用户是否已存在
        user = await self.user_service.get_user_by_wallet(wallet_address, session)

        if user is None:
            # 用户不存在，创建新用户
            user = await self.user_service.create_user(
                wallet_address=wallet_address,
                referrer_code=referrer_code,
                session=session
            )
            return user, True

        return user, False

    @staticmethod
    async def issue_login_challenge(
            wallet_address: str,
            session: AsyncSession
    ) -> UserLoginNonce:
        """
        为钱包地址签发一次性登录 challenge

        Args:
            wallet_address: 钱包地址
            session: 数据库会话

        Returns:
            UserLoginNonce: challenge 记录
        """
        normalized_address = wallet_address.lower()
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=settings.USER_LOGIN_NONCE_EXPIRE_SECONDS)
        nonce = secrets.token_hex(32)
        message = generate_login_challenge_message(
            wallet_address=normalized_address,
            nonce=nonce,
            expires_at=expires_at,
        )

        query = select(UserLoginNonce).where(
            func.lower(UserLoginNonce.wallet_address) == normalized_address
        )
        result = await session.execute(query)
        challenge = result.scalar_one_or_none()

        if challenge is None:
            challenge = UserLoginNonce(
                wallet_address=normalized_address,
                nonce=nonce,
                message=message,
                expires_at=expires_at,
                used_at=None,
            )
            session.add(challenge)
            logger.info(
                "[AUTH_CHALLENGE] 创建新挑战记录: wallet=%s, expires_at=%s",
                normalized_address,
                expires_at.isoformat(),
            )
        else:
            challenge.nonce = nonce
            challenge.message = message
            challenge.expires_at = expires_at
            challenge.used_at = None
            logger.info(
                "[AUTH_CHALLENGE] 刷新挑战记录: wallet=%s, challenge_id=%s, expires_at=%s",
                normalized_address,
                challenge.id,
                expires_at.isoformat(),
            )

        await session.commit()
        await session.refresh(challenge)
        return challenge

    @staticmethod
    async def validate_login_challenge(
            wallet_address: str,
            message: str,
            session: AsyncSession
    ) -> UserLoginNonce:
        """
        校验钱包登录 challenge 是否有效

        Args:
            wallet_address: 钱包地址
            message: 待校验消息
            session: 数据库会话

        Returns:
            UserLoginNonce: challenge 记录

        Raises:
            ValueError: challenge 不存在、已过期、已消费或消息不匹配
        """
        normalized_address = wallet_address.lower()
        query = select(UserLoginNonce).where(
            func.lower(UserLoginNonce.wallet_address) == normalized_address
        )
        result = await session.execute(query)
        challenge = result.scalar_one_or_none()
        now = datetime.now(timezone.utc)

        if challenge is None:
            logger.warning("[AUTH_CHALLENGE] 挑战不存在: wallet=%s", normalized_address)
            raise ValueError("登录挑战不存在或已过期")

        if challenge.used_at is not None:
            logger.warning(
                "[AUTH_CHALLENGE] 挑战已消费: wallet=%s, challenge_id=%s, used_at=%s",
                normalized_address,
                challenge.id,
                challenge.used_at.isoformat(),
            )
            raise ValueError("登录挑战已使用，请重新获取")

        if challenge.expires_at < now:
            logger.warning(
                "[AUTH_CHALLENGE] 挑战已过期: wallet=%s, challenge_id=%s, expires_at=%s, now=%s",
                normalized_address,
                challenge.id,
                challenge.expires_at.isoformat(),
                now.isoformat(),
            )
            raise ValueError("登录挑战已过期，请重新获取")

        if challenge.message != message:
            logger.warning(
                "[AUTH_CHALLENGE] 挑战消息不匹配: wallet=%s, challenge_id=%s",
                normalized_address,
                challenge.id,
            )
            raise ValueError("登录挑战无效，请重新获取")

        logger.info(
            "[AUTH_CHALLENGE] 挑战校验通过: wallet=%s, challenge_id=%s",
            normalized_address,
            challenge.id,
        )
        return challenge

    @staticmethod
    async def consume_login_challenge(
            challenge_id: int,
            session: AsyncSession
    ) -> bool:
        """
        原子消费 challenge，确保同一 challenge 仅可使用一次

        Args:
            challenge_id: challenge 记录 ID
            session: 数据库会话

        Returns:
            bool: 是否成功消费
        """
        now = datetime.now(timezone.utc)
        stmt = (
            update(UserLoginNonce)
            .where(
                UserLoginNonce.id == challenge_id,
                UserLoginNonce.used_at.is_(None),
                UserLoginNonce.expires_at >= now,
            )
            .values(used_at=now, updated_at=now)
        )
        result = await session.execute(stmt)
        consumed = (result.rowcount or 0) > 0
        await session.commit()

        if consumed:
            logger.info(
                "[AUTH_CHALLENGE] 挑战消费成功: challenge_id=%s, consumed_at=%s",
                challenge_id,
                now.isoformat(),
            )
        else:
            logger.warning(
                "[AUTH_CHALLENGE] 挑战消费失败（可能已过期或已被消费）: challenge_id=%s",
                challenge_id,
            )
        return consumed

    def create_access_token(
            self,
            user_id: int,
            wallet_address: str
    ) -> str:
        """
        创建 JWT Token
        
        Args:
            user_id: 用户 ID
            wallet_address: 钱包地址
        
        Returns:
            str: JWT Token
        """
        return create_jwt_token(user_id, wallet_address)

    def verify_token(
            self,
            token: str
    ) -> dict:
        """
        验证 JWT Token 有效性
        
        Args:
            token: JWT Token
        
        Returns:
            dict: Token 载荷，包含 user_id 和 wallet_address
        
        Raises:
            JWTError: Token 无效或过期
        """
        payload = decode_jwt_token(token)
        return payload

    def refresh_token(
            self,
            old_token: str
    ) -> str:
        """
        刷新 Token
        
        验证旧 Token 是否在刷新窗口期内，如果是则生成新 Token
        
        Args:
            old_token: 旧的 JWT Token
        
        Returns:
            str: 新的 JWT Token
        
        Raises:
            JWTError: Token 无效
            ValueError: Token 已过期超过刷新窗口期
        """
        # 解码旧 Token
        payload = decode_jwt_token(old_token)

        # 检查过期时间
        exp = payload.get("exp")
        if exp:
            exp_datetime = datetime.fromtimestamp(exp, tz=timezone.utc)
            now = datetime.now(timezone.utc)

            # 如果已过期超过刷新窗口期，拒绝刷新
            refresh_window = timedelta(hours=settings.JWT_REFRESH_WINDOW_HOURS)
            if now > exp_datetime + refresh_window:
                raise ValueError("Token 已过期超过刷新窗口期，请重新登录")

        # 提取用户信息
        user_id = int(payload.get("sub"))
        wallet_address = payload.get("wallet_address")

        # 生成新 Token
        new_token = create_jwt_token(user_id, wallet_address)
        return new_token
