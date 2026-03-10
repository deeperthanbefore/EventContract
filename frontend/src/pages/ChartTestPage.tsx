import { useState, useCallback } from 'react';
import TradingChart from '../components/trading/TradingChart';
import PairSelector, { type MarketPair } from '../components/trading/PairSelector';

// 仅支持 1m 周期（与后端 K 线混合策略保持一致）
type TimeFrame = '1m';

// 默认交易对列表
const DEFAULT_MARKETS: MarketPair[] = [
  { symbol: 'BTCAMA', displaySymbol: 'BTC/AMA', baseAsset: 'BTC', quoteAsset: 'AMA', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'ETHAMA', displaySymbol: 'ETH/AMA', baseAsset: 'ETH', quoteAsset: 'AMA', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'BNBAXI', displaySymbol: 'BNB/AXI', baseAsset: 'BNB', quoteAsset: 'AXI', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'SOLAXI', displaySymbol: 'SOL/AXI', baseAsset: 'SOL', quoteAsset: 'AXI', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
];

export default function ChartTestPage() {
  const [selectedTimeFrame, setSelectedTimeFrame] = useState<TimeFrame>('1m');
  const [isPairSelectorOpen, setIsPairSelectorOpen] = useState(false);
  
  // 市场数据状态
  const [markets] = useState<MarketPair[]>(DEFAULT_MARKETS);
  const [selectedPair, setSelectedPair] = useState<MarketPair>(DEFAULT_MARKETS[0]);
  const [isLoading] = useState(false);
  const [error] = useState<string | null>(null);

  // 选择交易对
  const selectPair = useCallback((symbol: string) => {
    const pair = markets.find(m => m.symbol === symbol);
    if (pair) {
      setSelectedPair(pair);
    }
  }, [markets]);

  // 重试
  const retry = useCallback(() => {
    // 后续可实现重新加载市场数据
  }, []);

  // 仅支持 1m 周期（与后端 K 线混合策略保持一致）
  const timeFrames: TimeFrame[] = ['1m'];

  return (
    <div className="min-h-screen bg-black text-white p-4">
      <div className="container mx-auto max-w-6xl">
        <h1 className="text-2xl font-bold mb-4">币安交易集成测试</h1>
        
        {/* 交易对选择按钮 */}
        <div className="mb-4 flex items-center gap-4">
          <button
            onClick={() => setIsPairSelectorOpen(true)}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors flex items-center gap-2"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
            选择交易对
          </button>
          <span className="text-lg font-bold text-white">
            {selectedPair?.displaySymbol || '加载中...'}
          </span>
          {selectedPair && (
            <span className={`text-sm font-medium ${selectedPair.priceChangePercent >= 0 ? 'text-green-500' : 'text-red-500'}`}>
              {selectedPair.priceChangePercent >= 0 ? '+' : ''}{selectedPair.priceChangePercent.toFixed(2)}%
            </span>
          )}
        </div>

        {/* PairSelector 组件 */}
        <PairSelector
          markets={markets}
          selectedSymbol={selectedPair?.symbol || ''}
          onSelect={selectPair}
          isOpen={isPairSelectorOpen}
          onClose={() => setIsPairSelectorOpen(false)}
          isLoading={isLoading}
          error={error}
          onRetry={retry}
        />

        {/* 时间周期选择器 */}
        <div className="flex items-center gap-2 mb-4">
          {timeFrames.map((tf) => (
            <button
              key={tf}
              onClick={() => setSelectedTimeFrame(tf)}
              className={`px-3 py-1.5 rounded text-sm font-medium transition-all ${
                selectedTimeFrame === tf
                  ? 'bg-slate-800 text-white'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              {tf}
            </button>
          ))}
        </div>

        {/* TradingChart 组件 */}
        {selectedPair && (
          <TradingChart 
            symbol={selectedPair.displaySymbol} 
            interval={selectedTimeFrame}
          />
        )}

        <div className="mt-4 p-4 bg-slate-900 rounded-lg">
          <h2 className="text-lg font-bold mb-2">测试说明</h2>
          <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
            <li>点击"选择交易对"按钮打开交易对选择器</li>
            <li>交易对选择器显示前 20 个热门 AXI 交易对</li>
            <li>当前选中: {selectedPair?.displaySymbol || '无'}</li>
            <li>当前时间周期: {selectedTimeFrame}</li>
            <li>图表应该包含蜡烛图、成交量和移动平均线（MA5、MA10、MA20）</li>
            <li>切换时间周期应该重新加载数据</li>
            <li>图表应该实时更新（通过 WebSocket）</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
