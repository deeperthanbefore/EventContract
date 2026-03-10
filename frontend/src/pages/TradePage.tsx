import { useState, useCallback, useMemo, memo, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useWallet } from '../hooks/useWallet';
import { useMarketPrice } from '../hooks/useMarketPrice';
import { usePosition } from '../hooks/usePosition';
import type { MarketPair } from '../components/trading/PairSelector';
import BottomNav from '../components/layout/BottomNav';
import PairSelector from '../components/trading/PairSelector';
import TradingChart from '../components/trading/TradingChart';
import PositionModal from '../components/trading/PositionModal';
import PositionList from '../components/trading/PositionList';
import ErrorBoundary from '../components/common/ErrorBoundary';
import { calculatePricePrecision } from '../utils/chartHelpers';
import type { PositionDirection, TimeFrame } from '../types/position';

type OrderTab = 'active' | 'history';

// 连接状态指示器组件（使用 memo 优化）
const ConnectionStatus = memo(({ status }: { status: string }) => (
  <div className="flex items-center justify-end mb-2">
    <div className="flex items-center gap-2 text-xs">
      <div
        className={`w-2 h-2 rounded-full ${
          status === 'connected'
            ? 'bg-green-500'
            : status === 'connecting'
            ? 'bg-yellow-500 animate-pulse'
            : 'bg-red-500'
        }`}
      />
      <span className="text-slate-400">
        {status === 'connected'
          ? '实时连接'
          : status === 'connecting'
          ? '连接中...'
          : '已断开'}
      </span>
    </div>
  </div>
));

ConnectionStatus.displayName = 'ConnectionStatus';

// 价格信息组件（使用 memo 优化）
const PriceInfo = memo(
  ({
    displayData,
  }: {
    displayData: {
      currentPrice: string;
      priceInCNY: string;
      priceChange: string;
      highest24h: string;
      lowest24h: string;
      amount24h: string;
      volume24h: string;
      isPositive: boolean;
    };
  }) => (
    <div className="flex items-start justify-between mb-4">
      {/* Left: Current Price */}
      <div>
        <div
          className={`text-3xl font-bold mb-1 ${
            displayData.isPositive ? 'text-green-400' : 'text-red-400'
          }`}
        >
          {displayData.currentPrice}
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-slate-400">{displayData.priceInCNY}</span>
          <span
            className={displayData.isPositive ? 'text-green-400' : 'text-red-400'}
          >
            {displayData.priceChange}
          </span>
        </div>
      </div>

      {/* Right: 24h Stats */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
        <div>
          <div className="text-slate-500">24H highest</div>
          <div className="text-white font-medium">{displayData.highest24h}</div>
        </div>
        <div>
          <div className="text-slate-500">24H lowest</div>
          <div className="text-white font-medium">{displayData.lowest24h}</div>
        </div>
        <div>
          <div className="text-slate-500">24H amount</div>
          <div className="text-white font-medium">{displayData.amount24h}</div>
        </div>
        <div>
          <div className="text-slate-500">24小时成交额</div>
          <div className="text-white font-medium">{displayData.volume24h}</div>
        </div>
      </div>
    </div>
  )
);

PriceInfo.displayName = 'PriceInfo';

// 加载骨架屏组件
const LoadingSkeleton = memo(() => (
  <div className="container mx-auto px-4 py-4 animate-pulse">
    <div className="h-8 bg-slate-800 rounded w-1/3 mb-4" />
    <div className="h-64 bg-slate-800 rounded mb-4" />
    <div className="grid grid-cols-2 gap-3">
      <div className="h-12 bg-slate-800 rounded" />
      <div className="h-12 bg-slate-800 rounded" />
    </div>
  </div>
));

LoadingSkeleton.displayName = 'LoadingSkeleton';

// 默认交易对列表（静态数据，后续可从后端获取）
const DEFAULT_MARKETS: MarketPair[] = [
  { symbol: 'BTCAMA', displaySymbol: 'BTC/AMA', baseAsset: 'BTC', quoteAsset: 'AMA', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'ETHAXI', displaySymbol: 'ETH/AXI', baseAsset: 'ETH', quoteAsset: 'AXI', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'BNBAXI', displaySymbol: 'BNB/AXI', baseAsset: 'BNB', quoteAsset: 'AXI', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
  { symbol: 'SOLAXI', displaySymbol: 'SOL/AXI', baseAsset: 'SOL', quoteAsset: 'AXI', lastPrice: 0, priceChangePercent: 0, highPrice: 0, lowPrice: 0, volume: 0, quoteVolume: 0, pricePrecision: 2 },
];

export default function TradePage() {
  const navigate = useNavigate();
  const { isConnected } = useWallet();
  const [selectedTimeFrame, setSelectedTimeFrame] = useState<TimeFrame>('1m');
  const [activeTab, setActiveTab] = useState<OrderTab>('active');
  const [isPairSelectorOpen, setIsPairSelectorOpen] = useState(false);

  // 持仓弹窗状态
  const [isPositionModalOpen, setIsPositionModalOpen] = useState(false);
  const [selectedDirection, setSelectedDirection] = useState<PositionDirection>('LONG');

  // 市场数据状态
  const [markets] = useState<MarketPair[]>(DEFAULT_MARKETS);
  const [selectedPair, setSelectedPair] = useState<MarketPair>(DEFAULT_MARKETS[0]);
  const [isLoading] = useState(false);
  const [error] = useState<string | null>(null);

  // 使用 useMarketPrice Hook 获取实时价格
  const { priceState, isConnected: isPriceConnected, isConnecting } = useMarketPrice(selectedPair.displaySymbol);
  
  // 计算连接状态
  const connectionStatus = isPriceConnected ? 'connected' : isConnecting ? 'connecting' : 'disconnected';

  // 选择交易对
  const selectPair = useCallback((symbol: string) => {
    const pair = markets.find(m => m.symbol === symbol);
    if (pair) {
      setSelectedPair(pair);
    }
  }, [markets]);

  // 重试（目前为空操作）
  const retry = useCallback(() => {
    // 后续可实现重新加载市场数据
  }, []);

  // 使用 usePosition Hook 获取持仓数据
  const { positions, refreshPositions, pollPositionSettlement } = usePosition();

  // 页面挂载时加载持仓列表
  useEffect(() => {
    refreshPositions();
  }, [refreshPositions]);

  // 状态：存储从 TradingChart 传回的实时数据
  const [tickerData, setTickerData] = useState<any>(null);
  const [maData, setMaData] = useState<{ ma5: number | null; ma10: number | null; ma20: number | null }>({
    ma5: null,
    ma10: null,
    ma20: null,
  });

  // 格式化价格显示（使用交易对的精度信息）
  const formatPrice = useCallback((price: number, precision?: number): string => {
    // 优先使用交易对的精度，否则使用智能计算
    const decimals = precision !== undefined ? precision : calculatePricePrecision(price);
    
    return price.toLocaleString('en-US', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }, []);

  // 格式化大数字（成交量、成交额）
  const formatLargeNumber = useCallback((num: number): string => {
    if (num >= 1e9) {
      return `${(num / 1e9).toFixed(2)}B`;
    }
    if (num >= 1e6) {
      return `${(num / 1e6).toFixed(2)}M`;
    }
    if (num >= 1e3) {
      return `${(num / 1e3).toFixed(2)}K`;
    }
    return num.toFixed(2);
  }, []);

  // 计算显示数据（优先使用 SSE 实时数据，否则使用初始数据）
  const displayData = useMemo(() => {
    // 如果有实时价格，使用实时价格
    const currentPrice = priceState.price ? parseFloat(priceState.price) : (tickerData?.lastPrice || selectedPair?.lastPrice || 0);
    const data = tickerData || selectedPair;
    
    if (!data) {
      return {
        currentPrice: '--',
        priceInCNY: '--',
        priceChange: '--',
        highest24h: '--',
        lowest24h: '--',
        amount24h: '--',
        volume24h: '--',
        isPositive: false,
      };
    }

    const price = currentPrice || data?.lastPrice || 0;
    const changePercent = data?.priceChangePercent || 0;
    const isPositive = changePercent >= 0;
    const precision = selectedPair?.pricePrecision; // 使用交易对的精度

    // 简单的 CNY 汇率转换（假设 1 AXI = 7.3 CNY）
    const priceInCNY = price * 7.3;

    return {
      currentPrice: formatPrice(price, precision),
      priceInCNY: `≈${formatPrice(priceInCNY, precision)} CNY`,
      priceChange: `${isPositive ? '+' : ''}${changePercent.toFixed(2)}%`,
      highest24h: formatPrice(data.highPrice, precision),
      lowest24h: formatPrice(data.lowPrice, precision),
      amount24h: formatLargeNumber(data.volume),
      volume24h: formatLargeNumber(data?.quoteVolume || 0),
      isPositive,
    };
  }, [tickerData, selectedPair, priceState.price, formatPrice, formatLargeNumber]);

  // 处理交易对选择
  const handlePairSelect = useCallback((symbol: string) => {
    selectPair(symbol);
    setIsPairSelectorOpen(false);
  }, [selectPair]);

  // 处理关闭选择器
  const handleClose = useCallback(() => {
    setIsPairSelectorOpen(false);
  }, []);

  // 处理时间周期变化
  const handleIntervalChange = useCallback((interval: string) => {
    setSelectedTimeFrame(interval as TimeFrame);
  }, []);

  // 处理看涨按钮点击
  const handleLongClick = useCallback(() => {
    setSelectedDirection('LONG');
    setIsPositionModalOpen(true);
  }, []);

  // 处理看跌按钮点击
  const handleShortClick = useCallback(() => {
    setSelectedDirection('SHORT');
    setIsPositionModalOpen(true);
  }, []);

  // 处理持仓创建成功
  const handlePositionSuccess = useCallback(() => {
    // 刷新持仓列表
    refreshPositions();
  }, [refreshPositions]);

  // 处理标签页切换
  const handleTabChange = useCallback((tab: 'active' | 'history') => {
    setActiveTab(tab);
  }, []);

  // 处理持仓到期 - 启动轮询检查结算状态
  const handlePositionExpire = useCallback((positionId: number) => {
    console.log(`持仓 ${positionId} 到期，启动轮询检查结算状态`);
    pollPositionSettlement(positionId);
  }, [pollPositionSettlement]);

  // 如果未连接钱包，重定向到登录页
  if (!isConnected) {
    navigate('/login');
    return null;
  }

  return (
    <div className="min-h-screen bg-black text-white pb-20">
      {/* Header */}
      <header className="sticky top-0 z-40 bg-black/95 backdrop-blur-sm border-b border-slate-800/50">
        <div className="container mx-auto px-4 py-3">
          <div className="flex items-center justify-between">
            {/* Trading Pair Selector Button */}
            <button
              onClick={() => setIsPairSelectorOpen(true)}
              className="flex items-center gap-2 px-3 py-2 bg-slate-800/50 hover:bg-slate-800 rounded-lg transition-colors"
            >
              <svg className="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7h12M8 12h12m-12 5h12M4 7h.01M4 12h.01M4 17h.01" />
              </svg>
              <span className="text-lg font-bold text-white">
                {selectedPair?.displaySymbol || 'BTC/AXI'}
              </span>
              <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            <button className="p-1.5 hover:bg-slate-800/50 rounded-lg transition-colors">
              <svg className="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 5v.01M12 12v.01M12 19v.01M12 6a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2z" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      {/* Trading Pair Selector */}
      <PairSelector
        markets={markets}
        selectedSymbol={selectedPair?.symbol || ''}
        onSelect={handlePairSelect}
        isOpen={isPairSelectorOpen}
        onClose={handleClose}
        isLoading={isLoading}
        error={error}
        onRetry={retry}
      />

      {/* Price Info */}
      <div className="container mx-auto px-4 py-4">
        {/* SSE 连接状态指示器 */}
        <ConnectionStatus status={connectionStatus} />

        {/* 价格信息 */}
        <PriceInfo displayData={displayData} />

        {/* MA 指标信息 */}
        {(maData.ma5 !== null || maData.ma10 !== null || maData.ma20 !== null) && (
          <div className="flex items-center gap-4 mb-3 text-xs">
            {maData.ma5 !== null && (
              <div className="flex items-center gap-1.5">
                <span style={{ color: '#a855f7' }}>MA5:</span>
                <span className="text-slate-200 font-medium">{formatPrice(maData.ma5, selectedPair?.pricePrecision)}</span>
              </div>
            )}
            {maData.ma10 !== null && (
              <div className="flex items-center gap-1.5">
                <span style={{ color: '#eab308' }}>MA10:</span>
                <span className="text-slate-200 font-medium">{formatPrice(maData.ma10, selectedPair?.pricePrecision)}</span>
              </div>
            )}
            {maData.ma20 !== null && (
              <div className="flex items-center gap-1.5">
                <span style={{ color: '#06b6d4' }}>MA20:</span>
                <span className="text-slate-200 font-medium">{formatPrice(maData.ma20, selectedPair?.pricePrecision)}</span>
              </div>
            )}
          </div>
        )}

        {/* Trading Chart with Error Boundary */}
        <ErrorBoundary>
          {selectedPair ? (
            <TradingChart
              symbol={selectedPair.displaySymbol}
              interval={selectedTimeFrame}
              currentPrice={priceState.price}
              onIntervalChange={handleIntervalChange}
              onTickerUpdate={setTickerData}
              onMAUpdate={setMaData}
              pricePrecision={selectedPair.pricePrecision}
            />
          ) : (
            <LoadingSkeleton />
          )}
        </ErrorBoundary>

        {/* Trade Buttons */}
        <div className="grid grid-cols-2 gap-3 mb-6">
          <button 
            onClick={handleLongClick}
            className="py-4 bg-emerald-500 hover:bg-emerald-600 rounded-xl font-bold text-lg transition-colors"
          >
            看涨
          </button>
          <button 
            onClick={handleShortClick}
            className="py-4 bg-red-500 hover:bg-red-600 rounded-xl font-bold text-lg transition-colors"
          >
            看跌
          </button>
        </div>

        {/* Position List */}
        <PositionList
          positions={positions}
          activeTab={activeTab}
          onTabChange={handleTabChange}
          onPositionExpire={handlePositionExpire}
        />
      </div>

      {/* Bottom Navigation */}
      <BottomNav />

      {/* Position Modal */}
      <PositionModal
        isOpen={isPositionModalOpen}
        onClose={() => setIsPositionModalOpen(false)}
        direction={selectedDirection}
        symbol={selectedPair?.symbol || 'BTCAXI'}
        displaySymbol={selectedPair?.displaySymbol || 'BTC/AXI'}
        currentTimeframe={selectedTimeFrame}
        onSuccess={handlePositionSuccess}
      />
    </div>
  );
}
