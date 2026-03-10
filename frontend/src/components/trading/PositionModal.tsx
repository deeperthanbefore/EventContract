import { useState, useEffect, useCallback } from 'react';
import type { PositionDirection, TimeFrame } from '../../types/position';
import { usePosition } from '../../hooks/usePosition';
import { assetService } from '../../services/assetService';
import type { Asset } from '../../types/asset';

/**
 * PositionModal 组件属性
 */
interface PositionModalProps {
  isOpen: boolean;
  onClose: () => void;
  direction: PositionDirection;
  symbol: string;  // 币安格式的交易对符号，如 "BTCUSDT"（保留用于兼容性）
  displaySymbol: string;  // 显示格式的交易对符号，如 "BTC/AXI"（用于 UI 显示和后端 API）
  currentTimeframe: TimeFrame;
  onSuccess?: () => void;
}

/**
 * 时间周期选项（仅支持 1m）
 */
const TIMEFRAME_OPTIONS: { value: TimeFrame; label: string }[] = [
  { value: '1m', label: '1m' },
];

/**
 * 持仓创建弹窗组件
 */
export default function PositionModal({
  isOpen,
  onClose,
  direction,
  symbol: _symbol,  // 保留参数用于兼容性，但使用 displaySymbol 作为后端 API 符号
  displaySymbol,
  currentTimeframe,
  onSuccess,
}: PositionModalProps) {
  const { createPosition } = usePosition();
  
  // 表单状态
  const [amount, setAmount] = useState<string>('');
  const [timeframe, setTimeframe] = useState<TimeFrame>(currentTimeframe);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  
  // 余额状态
  const [axiBalance, setAxiBalance] = useState<Asset | null>(null);
  const [isLoadingBalance, setIsLoadingBalance] = useState<boolean>(false);

  /**
   * 获取 AXI 代币余额
   */
  const fetchAxiBalance = useCallback(async () => {
    setIsLoadingBalance(true);
    try {
      const userAssets = await assetService.getUserAssets();
      // 查找 AXI 代币（chain_id = 0 表示平台内部）
      const axi = userAssets.assets.find(
        (asset) => asset.chain_id === 0 && asset.token_symbol === 'AXI'
      );
      setAxiBalance(axi || null);
    } catch (err) {
      console.error('获取余额失败:', err);
      setError('获取余额失败，请重试');
    } finally {
      setIsLoadingBalance(false);
    }
  }, []);

  /**
   * 弹窗打开时获取余额
   */
  useEffect(() => {
    if (isOpen) {
      fetchAxiBalance();
      // 重置表单
      setAmount('');
      setTimeframe('1m'); // 默认选择 1m
      setError(null);
    }
  }, [isOpen, fetchAxiBalance]);

  /**
   * 按 ESC 键关闭弹窗
   */
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSubmitting) {
        onClose();
      }
    };

    if (isOpen) {
      document.addEventListener('keydown', handleEsc);
      // 防止背景滚动
      document.body.style.overflow = 'hidden';
    }

    return () => {
      document.removeEventListener('keydown', handleEsc);
      document.body.style.overflow = 'unset';
    };
  }, [isOpen, isSubmitting, onClose]);

  /**
   * 验证输入金额
   */
  const validateAmount = useCallback((): boolean => {
    if (!amount || amount.trim() === '') {
      setError('请输入持仓金额');
      return false;
    }

    const numAmount = parseFloat(amount);
    
    if (isNaN(numAmount) || numAmount <= 0) {
      setError('持仓金额必须大于 0');
      return false;
    }

    if (!axiBalance) {
      setError('无法获取余额信息');
      return false;
    }

    const availableBalance = parseFloat(axiBalance.available_balance);
    
    if (numAmount > availableBalance) {
      setError(`可用余额不足（可用: ${availableBalance.toFixed(2)} AXI）`);
      return false;
    }

    return true;
  }, [amount, axiBalance]);

  /**
   * 处理金额输入变化
   */
  const handleAmountChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    
    // 只允许数字和小数点
    if (value === '' || /^\d*\.?\d*$/.test(value)) {
      setAmount(value);
      setError(null);
    }
  };

  /**
   * 处理表单提交
   */
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // 验证输入
    if (!validateAmount()) {
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      // 使用 displaySymbol（平台格式，如 BTC/AXI）作为后端 API 的符号
      // 后端期望的格式是 BTC/AXI
      const backendSymbol = displaySymbol;
      
      // 调用 PositionContext 的 createPosition 方法
      await createPosition({
        symbol: backendSymbol,
        direction,
        amount,
        token_symbol: 'AXI',
        timeframe,
      });

      // 成功后关闭弹窗
      onClose();
      
      // 调用成功回调
      if (onSuccess) {
        onSuccess();
      }
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : '创建持仓失败';
      setError(errorMessage);
    } finally {
      setIsSubmitting(false);
    }
  };

  /**
   * 设置最大金额
   */
  const handleSetMaxAmount = () => {
    if (axiBalance) {
      setAmount(axiBalance.available_balance);
      setError(null);
    }
  };

  if (!isOpen) return null;

  return (
    <>
      {/* 背景遮罩 */}
      <div
        className="fixed inset-0 z-[70] bg-black/50 backdrop-blur-sm animate-fade-in"
        onClick={!isSubmitting ? onClose : undefined}
      />

      {/* 弹窗内容 */}
      <div className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[80] w-full max-w-md mx-4">
        <div className="bg-gradient-to-br from-slate-800 to-slate-900 backdrop-blur-xl border border-indigo-500/30 rounded-2xl shadow-2xl animate-scale-in">
          {/* 头部 */}
          <div className="flex items-center justify-between p-6 border-b border-white/10">
            <h2 className="text-xl font-bold text-white flex items-center gap-2">
              <svg
                className={`w-6 h-6 ${direction === 'LONG' ? 'text-green-400' : 'text-red-400'}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                {direction === 'LONG' ? (
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"
                  />
                ) : (
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M13 17h8m0 0V9m0 8l-8-8-4 4-6-6"
                  />
                )}
              </svg>
              {direction === 'LONG' ? '看涨' : '看跌'} - {displaySymbol}
            </h2>
            <button
              onClick={onClose}
              disabled={isSubmitting}
              className="p-2 text-gray-400 hover:text-white hover:bg-white/10 rounded-lg transition-all disabled:opacity-50 disabled:cursor-not-allowed"
              aria-label="关闭"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          {/* 表单内容 */}
          <form onSubmit={handleSubmit} className="p-6 space-y-6">
            {/* 可用余额显示 */}
            <div className="bg-indigo-500/10 border border-indigo-500/30 rounded-lg p-4">
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-300">可用余额</span>
                {isLoadingBalance ? (
                  <div className="animate-pulse bg-gray-600 h-5 w-24 rounded"></div>
                ) : axiBalance ? (
                  <span className="text-lg font-semibold text-white">
                    {parseFloat(axiBalance.available_balance).toFixed(2)} AXI
                  </span>
                ) : (
                  <span className="text-sm text-red-400">无法获取余额</span>
                )}
              </div>
            </div>

            {/* 持仓金额输入 */}
            <div>
              <label className="block text-sm font-medium text-gray-300 mb-2">
                持仓金额 (AXI)
              </label>
              <div className="relative">
                <input
                  type="text"
                  value={amount}
                  onChange={handleAmountChange}
                  placeholder="请输入持仓金额"
                  disabled={isSubmitting || isLoadingBalance}
                  className="w-full px-4 py-3 bg-slate-700/50 border border-slate-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent disabled:opacity-50 disabled:cursor-not-allowed"
                />
                <button
                  type="button"
                  onClick={handleSetMaxAmount}
                  disabled={isSubmitting || isLoadingBalance || !axiBalance}
                  className="absolute right-2 top-1/2 -translate-y-1/2 px-3 py-1 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  最大
                </button>
              </div>
            </div>

            {/* 时间周期选择 */}
            <div>
              <label className="block text-sm font-medium text-gray-300 mb-2">
                时间周期
              </label>
              <div className="grid grid-cols-3 gap-2">
                {TIMEFRAME_OPTIONS.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => setTimeframe(option.value)}
                    disabled={isSubmitting}
                    className={`px-4 py-2 rounded-lg font-medium transition-all disabled:opacity-50 disabled:cursor-not-allowed ${
                      timeframe === option.value
                        ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/30'
                        : 'bg-slate-700/50 text-gray-300 hover:bg-slate-700 border border-slate-600'
                    }`}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>

            {/* 错误提示 */}
            {error && (
              <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 flex items-start gap-2">
                <svg
                  className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5"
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
                <span className="text-sm text-red-400">{error}</span>
              </div>
            )}

            {/* 按钮组 */}
            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="flex-1 px-4 py-3 bg-slate-700 hover:bg-slate-600 text-white font-medium rounded-lg transition-all disabled:opacity-50 disabled:cursor-not-allowed"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={isSubmitting || isLoadingBalance || !axiBalance}
                className={`flex-1 px-4 py-3 font-medium rounded-lg transition-all shadow-lg disabled:opacity-50 disabled:cursor-not-allowed ${
                  direction === 'LONG'
                    ? 'bg-gradient-to-r from-green-600 to-emerald-600 hover:from-green-500 hover:to-emerald-500 text-white shadow-green-500/30'
                    : 'bg-gradient-to-r from-red-600 to-rose-600 hover:from-red-500 hover:to-rose-500 text-white shadow-red-500/30'
                }`}
              >
                {isSubmitting ? (
                  <span className="flex items-center justify-center gap-2">
                    <svg className="animate-spin h-5 w-5" fill="none" viewBox="0 0 24 24">
                      <circle
                        className="opacity-25"
                        cx="12"
                        cy="12"
                        r="10"
                        stroke="currentColor"
                        strokeWidth="4"
                      />
                      <path
                        className="opacity-75"
                        fill="currentColor"
                        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                      />
                    </svg>
                    创建中...
                  </span>
                ) : (
                  '确认创建'
                )}
              </button>
            </div>
          </form>
        </div>
      </div>

      <style>{`
        @keyframes fade-in {
          from {
            opacity: 0;
          }
          to {
            opacity: 1;
          }
        }
        
        @keyframes scale-in {
          from {
            opacity: 0;
            transform: scale(0.95);
          }
          to {
            opacity: 1;
            transform: scale(1);
          }
        }
        
        .animate-fade-in {
          animation: fade-in 0.2s ease-out;
        }
        
        .animate-scale-in {
          animation: scale-in 0.3s ease-out;
        }
      `}</style>
    </>
  );
}
