import { useMemo } from 'react';
import type { Position } from '../../types/position';
import PositionCountdown from './PositionCountdown';

/**
 * PositionList 组件属性
 */
interface PositionListProps {
  positions: Position[];
  activeTab: 'active' | 'history';
  onTabChange: (tab: 'active' | 'history') => void;
  onPositionExpire?: (positionId: number) => void;
}

/**
 * 格式化时间显示（使用 UTC 时间）
 * @param isoString ISO 8601 UTC 时间字符串
 * @returns 格式化的时间字符串
 */
function formatTime(isoString: string): string {
  const date = new Date(isoString);
  const month = String(date.getUTCMonth() + 1).padStart(2, '0');
  const day = String(date.getUTCDate()).padStart(2, '0');
  const hours = String(date.getUTCHours()).padStart(2, '0');
  const minutes = String(date.getUTCMinutes()).padStart(2, '0');
  return `${month}-${day} ${hours}:${minutes}`;
}

/**
 * 格式化方向显示
 * @param direction 交易方向
 * @returns 中文显示
 */
function formatDirection(direction: 'LONG' | 'SHORT'): string {
  return direction === 'LONG' ? '看涨' : '看跌';
}

/**
 * 格式化盈亏显示
 * @param profitLoss 盈亏金额
 * @returns 格式化的盈亏字符串
 */
function formatProfitLoss(profitLoss: string | null): string {
  if (!profitLoss) return '--';
  const value = parseFloat(profitLoss);
  if (value > 0) {
    return `+${value.toFixed(2)}`;
  }
  return value.toFixed(2);
}

/**
 * 持仓列表组件
 * 
 * 功能：
 * - 显示"持仓"和"历史持仓"标签页
 * - 活跃持仓显示倒计时
 * - 历史持仓显示盈亏
 * - 按创建时间倒序排列
 */
export default function PositionList({
  positions,
  activeTab,
  onTabChange,
  onPositionExpire,
}: PositionListProps) {
  /**
   * 过滤活跃持仓（ACTIVE 或 PENDING_SETTLEMENT）
   */
  const activePositions = useMemo(() => {
    return positions
      .filter(
        (position) =>
          position.status === 'ACTIVE' || position.status === 'PENDING_SETTLEMENT'
      )
      .sort((a, b) => {
        // 按创建时间倒序排列
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
  }, [positions]);

  /**
   * 过滤历史持仓（SETTLED）
   */
  const historyPositions = useMemo(() => {
    return positions
      .filter((position) => position.status === 'SETTLED')
      .sort((a, b) => {
        // 按创建时间倒序排列
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
  }, [positions]);

  /**
   * 根据当前标签页获取要显示的持仓列表
   */
  const displayPositions = activeTab === 'active' ? activePositions : historyPositions;

  /**
   * 处理持仓到期回调
   */
  const handlePositionExpire = (positionId: number) => {
    console.log(`持仓 ${positionId} 倒计时归零`);
    // 触发父组件的回调
    onPositionExpire?.(positionId);
  };

  return (
    <div>
      {/* 标签页切换 */}
      <div className="flex items-center gap-6 border-b border-slate-800 mb-4">
        <button
          onClick={() => onTabChange('active')}
          className={`pb-3 text-sm font-medium transition-colors relative ${
            activeTab === 'active' ? 'text-white' : 'text-slate-400'
          }`}
        >
          持仓
          {activeTab === 'active' && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-indigo-500" />
          )}
        </button>
        <button
          onClick={() => onTabChange('history')}
          className={`pb-3 text-sm font-medium transition-colors relative ${
            activeTab === 'history' ? 'text-white' : 'text-slate-400'
          }`}
        >
          历史持仓
          {activeTab === 'history' && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-indigo-500" />
          )}
        </button>
      </div>

      {/* 持仓列表 */}
      <div className="bg-slate-950 rounded-xl border border-slate-800 overflow-hidden">
        {displayPositions.length === 0 ? (
          // 空状态
          <div className="py-12 text-center">
            <svg
              className="w-12 h-12 text-slate-700 mx-auto mb-3"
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
            <p className="text-slate-600 text-sm">
              {activeTab === 'active' ? '暂无持仓' : '暂无历史持仓'}
            </p>
          </div>
        ) : (
          // 持仓列表
          <div className="divide-y divide-slate-800">
            {displayPositions.map((position) => (
              <div
                key={position.id}
                className="p-4 hover:bg-slate-900/30 transition-colors"
              >
                {/* 第一行：交易对、方向、金额 */}
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-3">
                    {/* 交易对 */}
                    <span className="text-white font-semibold text-base">
                      {position.symbol}
                    </span>
                    
                    {/* 方向标签 */}
                    <span
                      className={`px-2 py-0.5 rounded text-xs font-medium ${
                        position.direction === 'LONG'
                          ? 'bg-emerald-500/20 text-emerald-400'
                          : 'bg-red-500/20 text-red-400'
                      }`}
                    >
                      {formatDirection(position.direction)}
                    </span>

                    {/* 时间周期 */}
                    <span className="text-slate-400 text-xs">
                      {position.timeframe}
                    </span>
                  </div>

                  {/* 金额 */}
                  <div className="text-right">
                    <div className="text-white font-semibold">
                      {parseFloat(position.amount).toFixed(2)} {position.token_symbol}
                    </div>
                  </div>
                </div>

                {/* 第二行：开仓价、平仓价（历史持仓）、创建时间 */}
                <div className="flex items-center justify-between mb-3 text-sm">
                  <div className="flex items-center gap-4">
                    {/* 开仓价 */}
                    <div>
                      <span className="text-slate-500">开仓价: </span>
                      <span className="text-slate-300">
                        {parseFloat(position.open_price).toFixed(8)}
                      </span>
                    </div>

                    {/* 平仓价（仅历史持仓显示） */}
                    {position.close_price && (
                      <div>
                        <span className="text-slate-500">平仓价: </span>
                        <span className="text-slate-300">
                          {parseFloat(position.close_price).toFixed(8)}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* 创建时间 */}
                  <div className="text-slate-400 text-xs">
                    {formatTime(position.created_at)}
                  </div>
                </div>

                {/* 第三行：倒计时（活跃持仓）或盈亏（历史持仓） */}
                {activeTab === 'active' ? (
                  // 活跃持仓显示倒计时
                  <div className="flex items-center justify-between">
                    <PositionCountdown
                      settlementTime={position.settlement_time}
                      onExpire={() => handlePositionExpire(position.id)}
                    />
                    
                    {/* 状态标签 */}
                    <span
                      className={`px-2 py-1 rounded text-xs font-medium ${
                        position.status === 'ACTIVE'
                          ? 'bg-blue-500/20 text-blue-400'
                          : 'bg-yellow-500/20 text-yellow-400'
                      }`}
                    >
                      {position.status === 'ACTIVE' ? '活跃' : '待结算'}
                    </span>
                  </div>
                ) : (
                  // 历史持仓显示盈亏
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="text-slate-500 text-sm">盈亏:</span>
                      <span
                        className={`text-base font-semibold ${
                          position.profit_loss && parseFloat(position.profit_loss) > 0
                            ? 'text-emerald-400'
                            : position.profit_loss && parseFloat(position.profit_loss) < 0
                            ? 'text-red-400'
                            : 'text-slate-400'
                        }`}
                      >
                        {formatProfitLoss(position.profit_loss)} {position.token_symbol}
                      </span>
                    </div>

                    {/* 结算时间 */}
                    {position.settled_at && (
                      <div className="text-slate-400 text-xs">
                        结算于 {formatTime(position.settled_at)}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
