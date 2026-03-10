/**
 * 交易对选择器组件
 * 抽屉式 UI，显示热门交易对列表
 */

import { formatPrice, formatPercent, getPriceChangeColorClass } from '../../utils/chartHelpers';

/**
 * 市场交易对数据接口
 */
export interface MarketPair {
  symbol: string;           // 交易对符号（如 BTCAXI）
  displaySymbol: string;    // 显示符号（如 BTC/AXI）
  baseAsset: string;        // 基础资产（如 BTC）
  quoteAsset: string;       // 报价资产（如 AXI）
  lastPrice: number;        // 最新价格
  priceChangePercent: number; // 24h 涨跌幅
  highPrice: number;        // 24h 最高价
  lowPrice: number;         // 24h 最低价
  volume: number;           // 24h 成交量
  quoteVolume: number;      // 24h 成交额
  pricePrecision?: number;  // 价格精度
  quantityPrecision?: number; // 数量精度
}

interface PairSelectorProps {
  markets: MarketPair[];
  selectedSymbol: string;
  onSelect: (symbol: string) => void;
  isOpen: boolean;
  onClose: () => void;
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

export default function PairSelector({
  markets,
  selectedSymbol,
  onSelect,
  isOpen,
  onClose,
  isLoading = false,
  error = null,
  onRetry,
}: PairSelectorProps) {
  /**
   * 处理交易对选择
   */
  const handleSelect = (symbol: string) => {
    onSelect(symbol);
    onClose();
  };

  return (
    <>
      {/* 背景遮罩 */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 transition-opacity duration-300"
          onClick={onClose}
        />
      )}

      {/* 抽屉容器 */}
      <div
        className={`
          fixed top-0 left-0 h-full w-80 bg-gray-900 z-50
          transform transition-transform duration-300 ease-in-out
          ${isOpen ? 'translate-x-0' : '-translate-x-full'}
          shadow-2xl border-r border-gray-800
        `}
      >
        {/* 头部 */}
        <div className="flex items-center justify-between p-4 border-b border-gray-800">
          <h2 className="text-lg font-semibold text-white">选择交易对</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-white transition-colors"
            aria-label="关闭"
          >
            <svg
              className="w-6 h-6"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        {/* 内容区域 */}
        <div className="h-[calc(100%-64px)] overflow-y-auto">
          {/* 加载状态 */}
          {isLoading && (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <div className="inline-block w-8 h-8 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-2" />
                <p className="text-gray-400 text-sm">加载中...</p>
              </div>
            </div>
          )}

          {/* 错误状态 */}
          {error && !isLoading && (
            <div className="flex items-center justify-center h-full px-4">
              <div className="text-center">
                <svg
                  className="w-12 h-12 text-red-500 mx-auto mb-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                  />
                </svg>
                <p className="text-red-400 text-sm mb-4">{error}</p>
                {onRetry && (
                  <button
                    onClick={onRetry}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
                  >
                    重试
                  </button>
                )}
              </div>
            </div>
          )}

          {/* 空列表状态 */}
          {!isLoading && !error && markets.length === 0 && (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <svg
                  className="w-12 h-12 text-gray-600 mx-auto mb-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4"
                  />
                </svg>
                <p className="text-gray-400 text-sm">暂无交易对数据</p>
              </div>
            </div>
          )}

          {/* 交易对列表 */}
          {!isLoading && !error && markets.length > 0 && (
            <div className="py-2">
              {markets.map((market) => {
                const isSelected = market.symbol === selectedSymbol;

                return (
                  <button
                    key={market.symbol}
                    onClick={() => handleSelect(market.symbol)}
                    className={`
                      w-full px-4 py-3 flex items-center justify-between
                      hover:bg-gray-800 transition-colors
                      ${isSelected ? 'bg-gray-800 border-l-4 border-blue-500' : ''}
                    `}
                  >
                    {/* 左侧：币种信息 */}
                    <div className="flex items-center space-x-3">
                      {/* 币种图标占位 */}
                      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
                        <span className="text-white text-xs font-bold">
                          {market.baseAsset.substring(0, 2)}
                        </span>
                      </div>

                      {/* 币种名称和交易对 */}
                      <div className="text-left">
                        <div className="text-white font-medium">
                          {market.baseAsset}
                        </div>
                        <div className="text-gray-400 text-xs">
                          {market.displaySymbol}
                        </div>
                      </div>
                    </div>

                    {/* 右侧：价格和涨跌幅 */}
                    <div className="text-right">
                      <div className="text-white font-medium">
                        ${formatPrice(market.lastPrice, market.pricePrecision)}
                      </div>
                      <div className={`text-xs font-medium ${getPriceChangeColorClass(market.priceChangePercent)}`}>
                        {formatPercent(market.priceChangePercent)}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
