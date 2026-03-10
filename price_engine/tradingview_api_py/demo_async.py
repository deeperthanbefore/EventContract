#!/usr/bin/env python3
"""
TradingView Python Bridge - 异步版 Demo
复刻 SimpleChart.js 功能，使用 asyncio
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from market_client_async import TradingViewClient, QuoteData, subscribe_market


def format_time(timestamp):
    """格式化时间戳"""
    if not timestamp:
        return 'N/A'
    from datetime import datetime
    dt = datetime.fromtimestamp(timestamp)
    return dt.strftime('%m-%d %H:%M:%S')


def format_change(lp, prev_close):
    """格式化价格变化"""
    if lp is None or prev_close is None:
        return {'text': 'N/A', 'trend': ''}
    change = lp - prev_close
    change_pct = (change / prev_close) * 100
    trend = '📈' if change >= 0 else '📉'
    sign = '+' if change >= 0 else ''
    return {
        'text': f"{trend} {sign}{change:.2f} ({sign}{change_pct:.2f}%)",
        'trend': 'up' if change >= 0 else 'down'
    }


def format_value(value, fmt='.2f'):
    """格式化数值"""
    if value is None:
        return 'N/A'
    return f"{value:{fmt}}"


async def main():
    print('=' * 50)
    print('🐍 TradingView Python Bridge - 异步版 Demo')
    print('=' * 50)
    print('[启动] 正在连接 TradingView...\n')

    # 使用 async with 自动管理资源
    async with TradingViewClient() as client:
        print("✅ TradingView Client 已连接\n")

        # 异步订阅多个市场
        hsi = await subscribe_market(client, 'HSI:HSI', '恒生指数', '📊')
        nikkei = await subscribe_market(client, 'INDEX:NKY', '日经225指数', '🗾')
        btc = await subscribe_market(client, 'BINANCE:BTCUSDT', 'BTC/USDT', '₿')

        # 设置回调
        async def on_hsi_data(data: QuoteData):
            if not data.lp:
                return
            change = format_change(data.lp, data.prev_close_price)
            print(f"\n[{format_time(data.lp_time)}] 📊 恒生指数: ${data.lp:,.2f} {change['text']}")

        async def on_nikkei_data(data: QuoteData):
            if not data.lp:
                return
            change = format_change(data.lp, data.prev_close_price)
            print(f"[{format_time(data.lp_time)}] 🗾 日经225: ¥{data.lp:,.2f} {change['text']}")

        async def on_btc_data(data: QuoteData):
            if not data.lp:
                return
            change = format_change(data.lp, data.prev_close_price)
            print(f"[{format_time(data.lp_time)}] ₿ BTC/USDT: ${data.lp:,.2f} {change['text']}")

        hsi.on_data(on_hsi_data)
        nikkei.on_data(on_nikkei_data)
        btc.on_data(on_btc_data)

        # 错误处理
        hsi.on_error(lambda e: print(f"❌ HSI 错误: {e}"))
        nikkei.on_error(lambda e: print(f"❌ NKY 错误: {e}"))
        btc.on_error(lambda e: print(f"❌ BTC 错误: {e}"))

        print('[提示] 按 Ctrl+C 退出程序')
        print('=' * 50)

        # 保持运行
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            print('\n[退出] 正在关闭...')


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\n[退出] 已安全退出')
