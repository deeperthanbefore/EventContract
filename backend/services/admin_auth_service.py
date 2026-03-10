"""
管理员认证服务模块

提供管理员认证相关的业务逻辑处理
"""
import secrets
from typing import Optional
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from jose import jwt, JWTError

from models.admin import Admin
from utils.crypto import verify_eth_signature
from config import settings


class AdminAuthService:
    """管理员认证服务类，处理管理员认证相关的业务逻辑"""
    
    async def get_admin_by_wallet(
        self,
        wallet_address: str,
        session: AsyncSession,
        active_only: bool = True
    ) -> Optional[Admin]:
        """
        根据钱包地址获取管理员（大小写不敏感查询）
        
        Args:
            wallet_address: 钱包地址
            session: 数据库会话
            active_only: 是否只返回活跃的管理员
        
        Returns:
            Admin | None: 管理员对象或 None
        """
        normalized_address = wallet_address.lower()
        
        query = select(Admin).where(
            func.lower(Admin.wallet_address) == normalized_address
        )
        
        if active_only:
            query = query.where(Admin.is_active == True)
        
        result = await session.execute(query)
        return result.scalar_one_or_none()
    
    async def generate_nonce(
        self,
        wallet_address: str,
        session: AsyncSession
    ) -> str:
        """
        为管理员生成新的 nonce
        
        如果管理员存在且活跃，生成新的 nonce 并返回
        
        Args:
            wallet_address: 钱包地址
            session: 数据库会话
        
        Returns:
            str: 新生成的 nonce
        
        Raises:
            ValueError: Wallet address is not an active admin
        """
        admin = await self.get_admin_by_wallet(wallet_address, session)
        
        if admin is None:
            raise ValueError("Wallet address is not an active admin")
        
        # 生成新的 nonce
        admin.regenerate_nonce()
        await session.commit()
        await session.refresh(admin)
        
        return admin.nonce
    
    def verify_admin_signature(
        self,
        wallet_address: str,
        signature: str,
        message: str
    ) -> bool:
        """
        验证管理员钱包签名
        
        Args:
            wallet_address: 钱包地址
            signature: 签名
            message: 原始消息
        
        Returns:
            bool: 签名是否有效
        """
        return verify_eth_signature(wallet_address, message, signature)
    
    def _create_admin_token(
        self,
        admin_id: int,
        wallet_address: str,
        expires_delta: Optional[timedelta] = None
    ) -> str:
        """
        创建管理员 JWT Token（包含 role=admin）
        
        Args:
            admin_id: 管理员 ID
            wallet_address: 钱包地址
            expires_delta: 过期时间增量
        
        Returns:
            str: JWT Token
        """
        if expires_delta:
            expire = datetime.now(timezone.utc)  + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(hours=settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS)
        
        to_encode = {
            "sub": str(admin_id),
            "wallet_address": wallet_address,
            "role": "admin",
            "exp": expire,
            "iat": datetime.now(timezone.utc)
        }
        
        encoded_jwt = jwt.encode(
            to_encode,
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM
        )
        return encoded_jwt
    
    async def admin_login(
        self,
        wallet_address: str,
        signature: str,
        message: str,
        session: AsyncSession
    ) -> str:
        """
        管理员登录
        
        验证签名并返回 JWT Token
        
        Args:
            wallet_address: 钱包地址
            signature: 签名
            message: 签名消息（应包含 nonce）
            session: 数据库会话
        
        Returns:
            str: JWT Token
        
        Raises:
            ValueError: 登录失败（钱包不是管理员、签名无效等）
        """
        # 获取管理员（仅活跃的）
        admin = await self.get_admin_by_wallet(wallet_address, session)
        
        if admin is None:
            raise ValueError("Wallet address is not an active admin")
        
        # 验证签名
        if not self.verify_admin_signature(wallet_address, signature, message):
            raise ValueError("Signature verification failed")
        
        # 验证消息中包含正确的 nonce
        if admin.nonce not in message:
            raise ValueError("Nonce is invalid or expired")
        
        # 登录成功后重新生成 nonce（防止重放攻击）
        await self.refresh_nonce(admin, session)
        
        # 创建并返回 JWT Token
        token = self._create_admin_token(admin.id, admin.wallet_address)
        return token
    
    async def refresh_nonce(
        self,
        admin: Admin,
        session: AsyncSession
    ) -> str:
        """
        刷新管理员的 nonce
        
        Args:
            admin: 管理员对象
            session: 数据库会话
        
        Returns:
            str: 新的 nonce 值
        """
        new_nonce = admin.regenerate_nonce()
        await session.commit()
        await session.refresh(admin)
        return new_nonce
    
    def decode_admin_token(
        self,
        token: str
    ) -> dict:
        """
        解码管理员 JWT Token
        
        Args:
            token: JWT Token
        
        Returns:
            dict: Token 载荷
        
        Raises:
            JWTError: Token 无效或过期
            ValueError: Token 不是管理员 Token
        """
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        
        # 验证是否为管理员 Token
        if payload.get("role") != "admin":
            raise ValueError("Token 不是管理员 Token")
        
        return payload
    
    def refresh_admin_token(
        self,
        old_token: str
    ) -> str:
        """
        刷新管理员 Token
        
        Args:
            old_token: 旧的 JWT Token
        
        Returns:
            str: 新的 JWT Token
        
        Raises:
            JWTError: Token 无效
            ValueError: Token 已过期超过刷新窗口期或不是管理员 Token
        """
        # 解码旧 Token
        payload = self.decode_admin_token(old_token)
        
        # 检查过期时间
        exp = payload.get("exp")
        if exp:
            exp_datetime = datetime.fromtimestamp(exp, tz=timezone.utc)
            now = datetime.now(timezone.utc)
            
            # 如果已过期超过刷新窗口期，拒绝刷新
            refresh_window = timedelta(hours=settings.JWT_REFRESH_WINDOW_HOURS)
            if now > exp_datetime + refresh_window:
                raise ValueError("Token 已过期超过刷新窗口期，请重新登录")
        
        # 提取管理员信息
        admin_id = int(payload.get("sub"))
        wallet_address = payload.get("wallet_address")
        
        # 生成新 Token
        new_token = self._create_admin_token(admin_id, wallet_address)
        return new_token


# 创建服务实例
admin_auth_service = AdminAuthService()
