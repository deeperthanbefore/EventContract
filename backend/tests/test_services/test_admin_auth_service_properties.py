"""
管理员认证服务属性测试

使用 Hypothesis 进行属性测试，验证管理员认证服务的正确性属性
"""
import pytest
import pytest_asyncio
from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from jose import jwt

import sys
sys.path.insert(0, '/app')

from models.admin import Admin
from services.admin_auth_service import AdminAuthService
from config import settings as app_settings


# 配置 Hypothesis 设置
settings.register_profile(
    "ci",
    max_examples=100,
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("ci")


# 生成有效的以太坊钱包地址策略
def eth_wallet_address():
    """生成有效的以太坊钱包地址（40个十六进制字符 + 0x前缀）"""
    return st.text(
        alphabet="0123456789abcdef",
        min_size=40,
        max_size=40
    ).map(lambda x: f"0x{x}")


class TestAdminModelProperties:
    """管理员模型属性测试类"""
    
    # ==================== Property 1: 钱包地址大小写不敏感匹配 ====================
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_wallet_address_case_insensitive(
        self,
        test_session: AsyncSession,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 1: 钱包地址大小写不敏感匹配**
        
        对于任意钱包地址，无论输入的大小写如何，查询管理员时应返回相同的结果
        
        **Validates: Requirements 1.2**
        """
        # 清理之前的测试数据
        normalized_address = wallet_address.lower()
        await test_session.execute(
            delete(Admin).where(
                Admin.wallet_address == normalized_address
            )
        )
        await test_session.commit()
        
        # 创建管理员（使用小写地址存储）
        admin = Admin(
            wallet_address=normalized_address,
            is_active=True
        )
        test_session.add(admin)
        await test_session.commit()
        await test_session.refresh(admin)
        
        # 生成不同大小写变体
        upper_address = wallet_address.upper()
        mixed_address = ''.join(
            c.upper() if i % 2 == 0 else c.lower()
            for i, c in enumerate(wallet_address)
        )
        
        # 测试用例：使用不同大小写查询应返回相同结果
        test_cases = [
            wallet_address,           # 原始地址
            normalized_address,       # 小写地址
            upper_address,            # 大写地址
            mixed_address,            # 混合大小写地址
        ]
        
        for test_address in test_cases:
            # 使用大小写不敏感查询
            query_address = Admin.normalize_wallet_address(test_address)
            result = await test_session.execute(
                select(Admin).where(Admin.wallet_address == query_address)
            )
            found_admin = result.scalar_one_or_none()
            
            assert found_admin is not None, \
                f"Admin should be found with address variant: {test_address}"
            assert found_admin.id == admin.id, \
                f"Should find the same admin regardless of case: {test_address}"
            assert found_admin.wallet_address == normalized_address, \
                f"Stored address should be lowercase: {found_admin.wallet_address}"
        
        # 清理测试数据
        await test_session.execute(
            delete(Admin).where(Admin.id == admin.id)
        )
        await test_session.commit()
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    def test_property_normalize_wallet_address_idempotent(
        self,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 1 (补充): 钱包地址标准化幂等性**
        
        对于任意钱包地址，多次调用 normalize_wallet_address 应返回相同结果
        
        **Validates: Requirements 1.2**
        """
        # 第一次标准化
        normalized_once = Admin.normalize_wallet_address(wallet_address)
        
        # 第二次标准化
        normalized_twice = Admin.normalize_wallet_address(normalized_once)
        
        # 第三次标准化
        normalized_thrice = Admin.normalize_wallet_address(normalized_twice)
        
        # 验证幂等性
        assert normalized_once == normalized_twice == normalized_thrice, \
            f"normalize_wallet_address should be idempotent: " \
            f"once={normalized_once}, twice={normalized_twice}, thrice={normalized_thrice}"
        
        # 验证结果是小写
        assert normalized_once == normalized_once.lower(), \
            f"Normalized address should be lowercase: {normalized_once}"
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    def test_property_normalize_preserves_content(
        self,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 1 (补充): 钱包地址标准化保留内容**
        
        对于任意钱包地址，标准化后的地址与原地址在忽略大小写时应相等
        
        **Validates: Requirements 1.2**
        """
        normalized = Admin.normalize_wallet_address(wallet_address)
        
        # 验证内容相同（忽略大小写）
        assert normalized.lower() == wallet_address.lower(), \
            f"Normalized address should equal original (case-insensitive): " \
            f"normalized={normalized}, original={wallet_address}"
        
        # 验证长度相同
        assert len(normalized) == len(wallet_address), \
            f"Normalized address should have same length: " \
            f"normalized={len(normalized)}, original={len(wallet_address)}"


class TestAdminAuthServiceProperties:
    """管理员认证服务属性测试类"""
    
    @pytest.fixture
    def admin_auth_service(self):
        """创建管理员认证服务实例"""
        return AdminAuthService()
    
    # ==================== Property 3: Nonce 唯一性 ====================
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_nonce_uniqueness(
        self,
        admin_auth_service: AdminAuthService,
        test_session: AsyncSession,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 3: Nonce 唯一性**
        
        对于任意两次连续的 nonce 生成请求（针对同一钱包地址），生成的 nonce 值应不同
        
        **Validates: Requirements 2.1**
        """
        normalized_address = wallet_address.lower()
        
        # 清理之前的测试数据
        await test_session.execute(
            delete(Admin).where(Admin.wallet_address == normalized_address)
        )
        await test_session.commit()
        
        # 创建管理员
        admin = Admin(
            wallet_address=normalized_address,
            is_active=True
        )
        test_session.add(admin)
        await test_session.commit()
        await test_session.refresh(admin)
        
        # 第一次生成 nonce
        nonce1 = await admin_auth_service.generate_nonce(wallet_address, test_session)
        
        # 第二次生成 nonce
        nonce2 = await admin_auth_service.generate_nonce(wallet_address, test_session)
        
        # 验证两次 nonce 不同
        assert nonce1 != nonce2, \
            f"Two consecutive nonce generations should produce different values: " \
            f"nonce1={nonce1}, nonce2={nonce2}"
        
        # 验证 nonce 长度（64 个十六进制字符）
        assert len(nonce1) == 64, f"Nonce should be 64 characters, got {len(nonce1)}"
        assert len(nonce2) == 64, f"Nonce should be 64 characters, got {len(nonce2)}"
        
        # 清理测试数据
        await test_session.execute(
            delete(Admin).where(Admin.id == admin.id)
        )
        await test_session.commit()
    
    # ==================== Property 5: 管理员 JWT Token 角色 ====================
    
    @given(
        wallet_address=eth_wallet_address(),
        admin_id=st.integers(min_value=1, max_value=1000000)
    )
    @settings(max_examples=100)
    def test_property_admin_jwt_token_role(
        self,
        admin_auth_service: AdminAuthService,
        wallet_address: str,
        admin_id: int
    ):
        """
        **Feature: admin-panel, Property 5: 管理员 JWT Token 角色**
        
        对于任意成功的管理员登录，返回的 JWT token 解码后应包含 role="admin" 字段
        
        **Validates: Requirements 2.3**
        """
        # 创建管理员 token
        token = admin_auth_service._create_admin_token(admin_id, wallet_address)
        
        # 解码 token
        payload = jwt.decode(
            token,
            app_settings.JWT_SECRET_KEY,
            algorithms=[app_settings.JWT_ALGORITHM]
        )
        
        # 验证 role 字段
        assert "role" in payload, "JWT token should contain 'role' field"
        assert payload["role"] == "admin", \
            f"JWT token role should be 'admin', got '{payload['role']}'"
        
        # 验证其他必要字段
        assert "sub" in payload, "JWT token should contain 'sub' field"
        assert payload["sub"] == str(admin_id), \
            f"JWT token sub should be '{admin_id}', got '{payload['sub']}'"
        
        assert "wallet_address" in payload, "JWT token should contain 'wallet_address' field"
        assert payload["wallet_address"] == wallet_address, \
            f"JWT token wallet_address should be '{wallet_address}', got '{payload['wallet_address']}'"
        
        assert "exp" in payload, "JWT token should contain 'exp' field"
        assert "iat" in payload, "JWT token should contain 'iat' field"
    
    # ==================== Property 6: 非管理员登录拒绝 ====================
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_non_admin_login_rejected(
        self,
        admin_auth_service: AdminAuthService,
        test_session: AsyncSession,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 6: 非管理员登录拒绝**
        
        对于任意不在 admins 表中或 is_active=false 的钱包地址，登录请求应被拒绝并返回错误
        
        **Validates: Requirements 2.4**
        """
        normalized_address = wallet_address.lower()
        
        # 清理之前的测试数据，确保钱包地址不在 admins 表中
        try:
            await test_session.execute(
                delete(Admin).where(Admin.wallet_address == normalized_address)
            )
            await test_session.commit()
        except Exception:
            await test_session.rollback()
        
        # 测试场景 1: 钱包地址不在 admins 表中
        with pytest.raises(ValueError) as exc_info:
            await admin_auth_service.generate_nonce(wallet_address, test_session)
        
        error_msg = str(exc_info.value)
        assert (
            "不是活跃管理员" in error_msg
            or "not an active admin" in error_msg.lower()
        ), f"Should reject non-admin wallet address: {exc_info.value}"
        
        # 回滚任何可能的事务状态
        try:
            await test_session.rollback()
        except Exception:
            pass
        
        # 测试场景 2: 钱包地址在 admins 表中但 is_active=false
        inactive_admin = Admin(
            wallet_address=normalized_address,
            is_active=False
        )
        test_session.add(inactive_admin)
        await test_session.commit()
        
        with pytest.raises(ValueError) as exc_info:
            await admin_auth_service.generate_nonce(wallet_address, test_session)
        
        error_msg = str(exc_info.value)
        assert (
            "不是活跃管理员" in error_msg
            or "not an active admin" in error_msg.lower()
        ), f"Should reject inactive admin: {exc_info.value}"
        
        # 回滚并清理测试数据
        try:
            await test_session.rollback()
            await test_session.execute(
                delete(Admin).where(Admin.wallet_address == normalized_address)
            )
            await test_session.commit()
        except Exception:
            await test_session.rollback()
    
    # ==================== Property 7: 登录后 Nonce 更新 ====================
    
    @given(
        wallet_address=eth_wallet_address()
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_nonce_updated_after_login(
        self,
        admin_auth_service: AdminAuthService,
        test_session: AsyncSession,
        wallet_address: str
    ):
        """
        **Feature: admin-panel, Property 7: 登录后 Nonce 更新**
        
        对于任意成功的管理员登录，登录前后的 nonce 值应不同
        
        **Validates: Requirements 2.5**
        """
        normalized_address = wallet_address.lower()
        
        # 清理之前的测试数据
        await test_session.execute(
            delete(Admin).where(Admin.wallet_address == normalized_address)
        )
        await test_session.commit()
        
        # 创建管理员
        admin = Admin(
            wallet_address=normalized_address,
            is_active=True
        )
        test_session.add(admin)
        await test_session.commit()
        await test_session.refresh(admin)
        
        # 记录登录前的 nonce
        nonce_before = admin.nonce
        
        # 调用 refresh_nonce（模拟登录成功后的 nonce 更新）
        new_nonce = await admin_auth_service.refresh_nonce(admin, test_session)
        
        # 验证 nonce 已更新
        assert new_nonce != nonce_before, \
            f"Nonce should be updated after login: before={nonce_before}, after={new_nonce}"
        
        # 验证数据库中的 nonce 也已更新
        await test_session.refresh(admin)
        assert admin.nonce == new_nonce, \
            f"Database nonce should match new nonce: db={admin.nonce}, new={new_nonce}"
        assert admin.nonce != nonce_before, \
            f"Database nonce should be different from before: db={admin.nonce}, before={nonce_before}"
        
        # 清理测试数据
        await test_session.execute(
            delete(Admin).where(Admin.id == admin.id)
        )
        await test_session.commit()
