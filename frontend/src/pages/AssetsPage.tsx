import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useWallet } from '../hooks/useWallet';
import BottomNav from '../components/layout/BottomNav';
import { assetService } from '../services/assetService';
import { getUsdtCnyRate } from '../services/exchangeRateService';
import type { Asset } from '../types/asset';
import { ApiError } from '../services/apiClient';

export default function AssetsPage() {
  const navigate = useNavigate();
  const { isConnected } = useWallet();
  const [showSmallBalances, setShowSmallBalances] = useState(false);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [totalBalanceUsdt, setTotalBalanceUsdt] = useState<string>('0.00');
  const [usdtToCnyRate, setUsdtToCnyRate] = useState<number>(7.2); // 默认汇率
  const [isRefreshing, setIsRefreshing] = useState(false);
  const hasFetched = useRef(false);

  // 获取用户资产数据的函数
  const fetchUserAssets = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await assetService.getUserAssets();
      setAssets(data.assets);
      setTotalBalanceUsdt(data.total_balance_usdt);
    } catch (err) {
      console.error('获取用户资产失败:', err);
      if (err instanceof ApiError) {
        if (err.type === 'UNAUTHORIZED') {
          setError('未授权，请重新登录');
        } else if (err.type === 'NETWORK_ERROR') {
          setError('网络连接失败，请检查网络');
        } else {
          setError(err.message || '获取资产数据失败，请稍后重试');
        }
      } else {
        setError('获取资产数据失败，请稍后重试');
      }
    } finally {
      setLoading(false);
    }
  };

  // 刷新资产数据
  const handleRefresh = async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    await fetchUserAssets();
    setTimeout(() => setIsRefreshing(false), 500); // 延迟重置，确保动画完成
  };

  // 获取汇率
  useEffect(() => {
    const fetchExchangeRate = async () => {
      try {
        const rate = await getUsdtCnyRate();
        setUsdtToCnyRate(rate);
      } catch (err) {
        console.error('获取汇率失败，使用默认值:', err);
        // getUsdtCnyRate 已经在内部处理了错误并返回默认值 7.2
        // 这里设置默认值是为了确保状态更新
        setUsdtToCnyRate(7.2);
      }
    };

    fetchExchangeRate();
  }, []);

  // 初始加载用户资产数据
  useEffect(() => {
    if (hasFetched.current || !isConnected) return;
    hasFetched.current = true;
    fetchUserAssets();
  }, [isConnected]);

  // 如果未连接钱包，重定向到登录页
  if (!isConnected) {
    navigate('/login');
    return null;
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 text-white pb-20">
      {/* Header with Total Balance */}
      <div className="bg-gradient-to-br from-slate-900 to-slate-800 border-b border-slate-700/50">
        <div className="container mx-auto px-4 py-6">
          {/* Total Balance Card */}
          <div className="bg-slate-800/50 backdrop-blur-sm border border-slate-700/50 rounded-2xl p-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-slate-400">总资产折合 (USDT)</span>
              <button 
                onClick={handleRefresh}
                disabled={isRefreshing}
                className="p-1.5 hover:bg-slate-700/50 rounded-lg transition-colors group disabled:opacity-50 disabled:cursor-not-allowed"
                title="刷新资产"
              >
                <svg 
                  className={`w-4 h-4 text-slate-400 group-hover:text-white transition-all duration-300 ${isRefreshing ? 'animate-spin' : 'group-hover:rotate-180'}`} 
                  fill="none" 
                  stroke="currentColor" 
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
              </button>
            </div>
            <div className="text-3xl font-bold text-white mb-1">{parseFloat(totalBalanceUsdt).toFixed(2)}</div>
            <div className="text-sm text-slate-400">≈{(parseFloat(totalBalanceUsdt) * usdtToCnyRate).toFixed(2)} CNY</div>

            {/* Action Buttons */}
            <div className="grid grid-cols-4 gap-3 mt-6">
              <button className="py-2.5 bg-indigo-600 hover:bg-indigo-700 rounded-xl font-medium transition-colors">
                充值
              </button>
              <button className="py-2.5 bg-slate-700 hover:bg-slate-600 rounded-xl font-medium transition-colors">
                提现
              </button>
              <button className="py-2.5 bg-slate-700 hover:bg-slate-600 rounded-xl font-medium transition-colors">
                记录
              </button>
              <button className="py-2.5 bg-slate-700 hover:bg-slate-600 rounded-xl font-medium transition-colors">
                闪兑
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Assets List */}
      <div className="container mx-auto px-4 py-4">
        {/* Section Header */}
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-white">我的账户</h2>
          <button
            onClick={() => setShowSmallBalances(!showSmallBalances)}
            className="flex items-center gap-2 text-sm text-slate-400 hover:text-white transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
            </svg>
            {showSmallBalances ? '隐藏小额资产' : '显示小额资产'}
          </button>
        </div>

        {/* Loading State */}
        {loading && (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-indigo-500"></div>
          </div>
        )}

        {/* Error State */}
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-center">
            <p className="text-red-400">{error}</p>
            <button
              onClick={handleRefresh}
              className="mt-2 px-4 py-2 bg-red-500/20 hover:bg-red-500/30 rounded-lg text-sm transition-colors"
            >
              重试
            </button>
          </div>
        )}

        {/* Assets List */}
        {!loading && !error && (
          <div className="space-y-2">
            {assets
              .filter(asset => showSmallBalances || parseFloat(asset.balance) > 0)
              .map((asset, index) => (
              <div
                key={`${asset.chain_id}-${asset.token_symbol}-${index}`}
                className="bg-slate-900/50 border border-slate-800 rounded-xl p-3 hover:border-indigo-500/50 transition-all cursor-pointer"
              >
                <div className="flex items-center justify-between gap-4">
                  {/* Left: Icon & Symbol */}
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <img 
                      src={asset.icon} 
                      alt={asset.token_symbol}
                      className="w-8 h-8 rounded-full"
                      onError={(e) => {
                        e.currentTarget.src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="%236366f1"/></svg>';
                      }}
                    />
                    <div className="font-semibold text-white">{asset.token_symbol}</div>
                  </div>

                  {/* Price */}
                  <div className="text-sm text-slate-400 font-medium">
                    ${asset.current_price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </div>

                  {/* Change */}
                  <div className={`text-xs font-medium ${asset.price_change_24h >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                    {asset.price_change_24h >= 0 ? '+' : ''}{asset.price_change_24h.toFixed(2)}%
                  </div>
                </div>

                {/* Available & Total */}
                <div className="relative mt-2 text-base text-slate-400 h-6">
                  <div className="absolute left-0">
                    可用 <span className="text-white">{parseFloat(asset.available_balance).toFixed(4)}</span>
                  </div>
                  <div className="absolute left-1/2">
                    总共 <span className="text-white">{parseFloat(asset.balance).toFixed(4)}</span>
                  </div>
                </div>

                {/* Frozen Balance (if any) */}
                {parseFloat(asset.frozen_balance) > 0 && (
                  <div className="mt-1 text-xs text-amber-400">
                    冻结 {parseFloat(asset.frozen_balance).toFixed(4)}
                  </div>
                )}

                {/* Balance in USDT */}
                <div className="mt-1 text-xs text-slate-500">
                  ≈ {parseFloat(asset.balance_usdt).toFixed(2)} USDT
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Bottom Navigation */}
      <BottomNav />
    </div>
  );
}
