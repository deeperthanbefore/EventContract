"""
Price Storage Usage Example

演示如何使用价格存储模块。

需求：6.1-6.8, 12.1-12.5
"""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

from storage import (
    PriceData,
    price_storage,
    store_price,
    connect_storage,
    close_storage,
)


async def example_basic_usage():
    """基本使用示例。"""
    print("=== 基本使用示例 ===\n")
    
    # 1. 连接存储服务
    print("1. 连接 Redis 和 PostgreSQL...")
    redis_ok, postgres_ok = await connect_storage()
    print(f"   Redis: {'✓' if redis_ok else '✗'}")
    print(f"   PostgreSQL: {'✓' if postgres_ok else '✗'}\n")
    
    # 2. 创建价格数据
    print("2. 创建价格数据...")
    price_data = PriceData(
        symbol="BTC/TAKER",
        price=Decimal("95000.12345678"),
        real_price=Decimal("94500.00000000"),
        timestamp=datetime.now(timezone.utc),
        is_mixed=True
    )
    print(f"   Symbol: {price_data.symbol}")
    print(f"   Mixed Price: {price_data.price}")
    print(f"   Real Price: {price_data.real_price}\n")
    
    # 3. 存储并发布
    print("3. 存储价格并发布更新...")
    results = await price_storage.store_and_publish(price_data)
    print(f"   Redis 存储: {'✓' if results['redis_stored'] else '✗'}")
    print(f"   消息发布: {'✓' if results['published'] else '✗'}")
    print(f"   PostgreSQL 任务: {'✓' if results['postgres_stored'] else '✗'}\n")
    
    # 4. 获取缓存价格
    print("4. 从 Redis 获取缓存价格...")
    cached = await price_storage.get_cached_price("BTC/TAKER")
    if cached:
        print(f"   缓存命中: {cached['symbol']}")
        print(f"   价格: {cached['price']}\n")
    else:
        print("   缓存未命中\n")
    
    # 5. 关闭连接
    print("5. 关闭连接...")
    await close_storage()
    print("   完成\n")


async def example_convenience_function():
    """便捷函数使用示例。"""
    print("=== 便捷函数使用示例 ===\n")
    
    # 连接
    await connect_storage()
    
    # 使用便捷函数存储价格
    print("使用 store_price() 便捷函数...")
    results = await store_price(
        symbol="ETH/TAKER",
        price=Decimal("3500.50"),
        real_price=Decimal("3480.25"),
        timestamp=datetime.now(timezone.utc),
        is_mixed=True
    )
    
    print(f"存储结果: {results}\n")
    
    # 关闭
    await close_storage()


async def example_non_mixed_price():
    """非混合价格示例（不存储到 PostgreSQL）。"""
    print("=== 非混合价格示例 ===\n")
    
    # 连接
    await connect_storage()
    
    # 创建非混合价格数据
    price_data = PriceData(
        symbol="BTC/TAKER",
        price=Decimal("94500.00"),
        real_price=Decimal("94500.00"),
        timestamp=datetime.now(timezone.utc),
        is_mixed=False  # 非混合价格
    )
    
    print(f"存储非混合价格: {price_data.symbol}")
    print(f"is_mixed: {price_data.is_mixed}")
    
    results = await price_storage.store_and_publish(price_data)
    print(f"结果: {results}")
    print("注意: 非混合价格不会存储到 PostgreSQL\n")
    
    # 关闭
    await close_storage()


async def example_batch_storage():
    """批量存储示例。"""
    print("=== 批量存储示例 ===\n")
    
    # 连接
    await connect_storage()
    
    # 批量存储多个交易对的价格
    symbols = ["BTC/TAKER", "ETH/TAKER", "BNB/TAKER"]
    
    print(f"批量存储 {len(symbols)} 个交易对的价格...")
    
    for symbol in symbols:
        await store_price(
            symbol=symbol,
            price=Decimal("1000.00"),
            real_price=Decimal("990.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
        print(f"  ✓ {symbol}")
    
    print("\n批量存储完成\n")
    
    # 关闭
    await close_storage()


async def example_error_handling():
    """错误处理示例。"""
    print("=== 错误处理示例 ===\n")
    
    # 不连接，测试错误处理
    print("测试未连接时的行为...")
    
    price_data = PriceData(
        symbol="BTC/TAKER",
        price=Decimal("95000.00"),
        real_price=Decimal("94500.00"),
        timestamp=datetime.now(timezone.utc),
        is_mixed=True
    )
    
    # 尝试存储（应该失败但不抛出异常）
    results = await price_storage.store_and_publish(price_data)
    
    print(f"Redis 存储: {results['redis_stored']} (预期: False)")
    print(f"消息发布: {results['published']} (预期: False)")
    print("注意: 系统优雅降级，不抛出异常\n")


async def main():
    """主函数。"""
    print("\n" + "="*60)
    print("Price Storage Module - Usage Examples")
    print("="*60 + "\n")
    
    try:
        # 运行各个示例
        await example_basic_usage()
        await example_convenience_function()
        await example_non_mixed_price()
        await example_batch_storage()
        await example_error_handling()
        
        print("="*60)
        print("所有示例运行完成")
        print("="*60 + "\n")
        
    except Exception as e:
        print(f"\n错误: {e}\n")


if __name__ == "__main__":
    asyncio.run(main())
