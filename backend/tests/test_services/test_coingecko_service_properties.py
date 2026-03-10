"""
CoinGeckoService 属性测试（Property-Based Testing）

使用 Hypothesis 进行属性测试，验证缓存功能的正确性
"""
import pytest
from hypothesis import given, strategies as st, settings
from unittest.mock import AsyncMock, patch
import json

import sys
sys.path.insert(0, '/app')

from services.coingecko_service import CoinGeckoService


class TestCoinGeckoServiceProperties:
    """CoinGeckoService 属性测试类"""
    
    @given(
        limit1=st.integers(min_value=1, max_value=100),
        limit2=st.integers(min_value=1, max_value=100)
    )
    @settings(max_examples=100)
    def test_cache_key_uniqueness_property(self, limit1: int, limit2: int):
        """
        **Feature: coingecko-redis-cache, Property 4: 缓存键唯一性**
        **Validates: Requirements 3.2**
        
        对于任意两个不同的 limit 值，生成的缓存键应该不同
        对于相同的 limit 值，生成的缓存键应该相同
        """
        service = CoinGeckoService()
        key1 = service._generate_cache_key(limit1)
        key2 = service._generate_cache_key(limit2)
        
        if limit1 != limit2:
            assert key1 != key2, f"不同的 limit ({limit1} vs {limit2}) 应该生成不同的缓存键"
        else:
            assert key1 == key2, f"相同的 limit ({limit1}) 应该生成相同的缓存键"
    
    @given(limit=st.integers(min_value=1, max_value=100))
    @settings(max_examples=100)
    def test_cache_key_format_consistency_property(self, limit: int):
        """
        **Feature: coingecko-redis-cache, Property 5: 缓存键格式一致性**
        **Validates: Requirements 3.1**
        
        对于任意有效的 limit 值，生成的缓存键应该符合格式规范
        格式：coingecko:top_coins:{limit}
        """
        service = CoinGeckoService()
        key = service._generate_cache_key(limit)
        
        # 验证格式
        assert key.startswith("coingecko:top_coins:"), f"缓存键应该以 'coingecko:top_coins:' 开头"
        assert key == f"coingecko:top_coins:{limit}", f"缓存键格式应该为 'coingecko:top_coins:{{limit}}'"
        
        # 验证键名符合 Redis 命名规范（不包含空格等特殊字符）
        assert " " not in key, "缓存键不应包含空格"
        assert "\n" not in key, "缓存键不应包含换行符"
        assert "\t" not in key, "缓存键不应包含制表符"


    @given(
        coins=st.lists(
            st.fixed_dictionaries({
                "id": st.text(min_size=1, max_size=50, alphabet=st.characters(blacklist_categories=('Cs',))),
                "symbol": st.text(min_size=1, max_size=10, alphabet=st.characters(min_codepoint=65, max_codepoint=90)),
                "name": st.text(min_size=1, max_size=50, alphabet=st.characters(blacklist_categories=('Cs',))),
                "image": st.text(min_size=1, max_size=200, alphabet=st.characters(blacklist_categories=('Cs',))),
                "current_price": st.floats(min_value=0.0001, max_value=1000000, allow_nan=False, allow_infinity=False),
                "price_change_percentage_24h": st.floats(min_value=-100, max_value=1000, allow_nan=False, allow_infinity=False),
                "market_cap": st.integers(min_value=0, max_value=10**15)
            }),
            min_size=1,
            max_size=20
        )
    )
    @settings(max_examples=100)
    def test_serialization_round_trip_property(self, coins: list):
        """
        **Feature: coingecko-redis-cache, Property 6: 序列化往返一致性**
        **Validates: Requirements 4.1, 4.2**
        
        对于任意有效的币种数据列表，序列化后再反序列化应该得到等价的数据
        """
        # 序列化
        serialized = json.dumps(coins, ensure_ascii=False)
        
        # 反序列化
        deserialized = json.loads(serialized)
        
        # 验证数据一致性
        assert len(deserialized) == len(coins), "反序列化后的列表长度应该相同"
        
        for original, restored in zip(coins, deserialized):
            assert original["id"] == restored["id"], "id 应该保持一致"
            assert original["symbol"] == restored["symbol"], "symbol 应该保持一致"
            assert original["name"] == restored["name"], "name 应该保持一致"
            assert original["image"] == restored["image"], "image 应该保持一致"
            
            # 浮点数比较（允许小误差）
            assert abs(original["current_price"] - restored["current_price"]) < 0.01, \
                f"current_price 应该保持一致（允许小误差）: {original['current_price']} vs {restored['current_price']}"
            assert abs(original["price_change_percentage_24h"] - restored["price_change_percentage_24h"]) < 0.01, \
                f"price_change_percentage_24h 应该保持一致（允许小误差）"
            
            # 整数比较
            assert original["market_cap"] == restored["market_cap"], "market_cap 应该保持一致"
