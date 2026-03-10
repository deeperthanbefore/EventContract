#!/usr/bin/env python3
"""
TradingView Python Bridge - 高级异步 Demo
展示批量订阅、并发处理、数据聚合等高级用法
"""

import asyncio
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List
from collections import defaultdict
import time

sys.path.insert(0, str(Path(__file__).parent))

from market_client_async import TradingViewClient, QuoteData


@dataclass
class PriceAlert:
    """价格预警"""
    symbol: str
    condition: str  # 'above' or 'below'
    target_price: float
    triggered: bool = False


class MarketDataAggregator:
    """市场数据聚合器 - 展示如何同时处理多个symbol的数据"""

    def __init__(self):
        self.price_history: Dict[str, List[QuoteData]] = defaultdict(list)
        self.max_history = 100
        self.alerts: List[PriceAlert] = []
        self.stats = {
            'total_updates': 0,
            'start_time': time.time()
        }

    def add_alert(self, alert: PriceAlert):
        """添加价格预警"""
        self.alerts.append(alert)
        print(f"🚨 添加预警: {alert.symbol} {alert.condition} ${alert.target_price:,.2f}")

    async def on_data(self, data: QuoteData):
        """处理数据更新"""
        if not data.lp:
            return

        # 保存历史
        self.price_history[data.symbol].append(data)
        if len(self.price_history[data.symbol]) > self.max_history:
            self.price_history[data.symbol].pop(0)

        self.stats['total_updates'] += 1

        # 检查预警
        for alert in self.alerts:
            if alert.symbol == data.symbol and not alert.triggered:
                if alert.condition == 'above' and data.lp >= alert.target_price:
                    print(f"🚨🚨🚨 预警触发! {data.symbol} 突破 ${alert.target_price:,.2f}")
                    alert.triggered = True
                elif alert.condition == 'below' and data.lp <= alert.target_price:
                    print(f"🚨🚨🚨 预警触发! {data.symbol} 跌破 ${alert.target_price:,.2f}")
                    alert.triggered = True

    def get_summary(self) -> str:
        """获取统计摘要"""
        elapsed = time.time() - self.stats['start_time']
        rate = self.stats['total_updates'] / elapsed if elapsed > 0 else 0
        return f"总更新: {self.stats['total_updates']} | 频率: {rate:.1f}/秒 | 监控: {len(self.price_history)} 个品种"


async def batch_subscribe(client: TradingViewClient, symbols: List[tuple]) -> List:
    """批量订阅多个symbol"""
    markets = []
    tasks = []

    for symbol, name, flag in symbols:
        async def do_subscribe(s=symbol, n=name, f=flag):
            market = await client.subscribe(s, n)
            market.on_loaded(lambda sym=s, nm=n, fl=f: print(f"[{fl}] {nm}({sym}) 已订阅"))
            return market

        tasks.append(do_subscribe())

    markets = await asyncio.gather(*tasks)
    return markets


async def main():
    print('=' * 60)
    print('🚀 TradingView Python Bridge - 高级异步 Demo')
    print('=' * 60)

    # 要订阅的品种列表: (symbol, name, flag)
    symbols = [
        ('HSI:HSI', '恒生指数', '📊'),
        ('INDEX:NKY', '日经225', '🗾'),
        ('BINANCE:BTCUSDT', 'BTC/USDT', '₿'),
        ('BINANCE:ETHUSDT', 'ETH/USDT', 'Ξ'),
        ('NASDAQ:AAPL', 'Apple', '🍎'),
        ('NASDAQ:TSLA', 'Tesla', '🚗'),
    ]

    async with TradingViewClient() as client:
        print(f"✅ 已连接，正在批量订阅 {len(symbols)} 个品种...\n")

        # 创建数据聚合器
        aggregator = MarketDataAggregator()

        # 添加价格预警
        aggregator.add_alert(PriceAlert('BINANCE:BTCUSDT', 'above', 50000))
        aggregator.add_alert(PriceAlert('BINANCE:ETHUSDT', 'below', 2000))

        # 批量订阅
        markets = await batch_subscribe(client, symbols)

        # 为所有市场设置统一的回调
        async def on_data_with_print(data: QuoteData):
            """处理数据并打印（带symbol标识）"""
            await aggregator.on_data(data)
            # 实时打印每个数据（便于验证）
            flag = {'HSI:HSI': '📊', 'INDEX:NKY': '🗾'}.get(data.symbol, '📈')
            currency = data.currency_code or ''
            print(f"[{data.formatted_time}] {flag} {data.symbol}: {data.lp:,.2f} {currency}")

        for market in markets:
            market.on_data(on_data_with_print)
            market.on_error(lambda e, m=market: print(f"❌ {m.symbol} 错误: {e}"))

        print(f"\n{'=' * 60}")
        print('[提示] 按 Ctrl+C 退出 | 输入 "stats" 查看统计 | 输入 "quit" 退出')
        print('=' * 60)

        # 创建任务：数据处理和命令输入
        async def stats_reporter():
            """定期报告统计信息"""
            while True:
                await asyncio.sleep(10)
                print(f"\n📊 {aggregator.get_summary()}")
                # 打印每个品种的最新价格
                for symbol, history in sorted(aggregator.price_history.items()):
                    if history:
                        latest = history[-1]
                        currency = latest.currency_code or ''
                        print(f"   {symbol}: {latest.lp:,.2f} {currency}")

        async def command_handler():
            """处理用户命令"""
            loop = asyncio.get_event_loop()
            while True:
                # 在单独的线程中读取输入，避免阻塞事件循环
                command = await loop.run_in_executor(None, input, "\n> ")
                command = command.strip().lower()

                if command == 'stats':
                    print(f"\n{aggregator.get_summary()}")
                    for symbol, history in aggregator.price_history.items():
                        if history:
                            latest = history[-1]
                            print(f"   {symbol}: ${latest.lp:,.2f}")

                elif command == 'history':
                    for symbol, history in aggregator.price_history.items():
                        print(f"\n{symbol}: {len(history)} 条记录")

                elif command == 'quit' or command == 'exit':
                    raise asyncio.CancelledError()

                elif command.startswith('alert '):
                    parts = command.split()
                    if len(parts) >= 4:
                        _, sym, cond, price = parts
                        aggregator.add_alert(PriceAlert(sym, cond, float(price)))

                else:
                    print("可用命令: stats, history, alert <symbol> <above|below> <price>, quit")

        # 并发运行所有任务
        try:
            await asyncio.gather(
                stats_reporter(),
                command_handler()
            )
        except asyncio.CancelledError:
            print('\n[退出] 正在关闭...')


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\n[退出] 已安全退出')
