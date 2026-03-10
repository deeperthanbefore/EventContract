import { useState, useEffect, useCallback } from 'react';

/**
 * PositionCountdown 组件属性
 */
interface PositionCountdownProps {
  settlementTime: string;  // ISO 8601 UTC 时间
  onExpire?: () => void;   // 倒计时归零时的回调
}

/**
 * 倒计时显示格式
 */
interface CountdownDisplay {
  days: number;
  hours: number;
  minutes: number;
  seconds: number;
  totalSeconds: number;
  isExpired: boolean;
}

/**
 * 计算倒计时
 * @param settlementTime ISO 8601 UTC 时间字符串
 * @returns 倒计时显示对象
 */
export function calculateCountdown(settlementTime: string): CountdownDisplay {
  const now = new Date();
  const settlement = new Date(settlementTime);
  
  // 计算时间差（毫秒）
  const diff = settlement.getTime() - now.getTime();
  
  // 如果已过期
  if (diff <= 0) {
    return {
      days: 0,
      hours: 0,
      minutes: 0,
      seconds: 0,
      totalSeconds: 0,
      isExpired: true,
    };
  }
  
  // 计算各个时间单位
  const totalSeconds = Math.floor(diff / 1000);
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  
  return {
    days,
    hours,
    minutes,
    seconds,
    totalSeconds,
    isExpired: false,
  };
}

/**
 * 格式化倒计时显示
 * @param countdown 倒计时对象
 * @returns 格式化的字符串
 */
export function formatCountdown(countdown: CountdownDisplay): string {
  if (countdown.isExpired) {
    return '00:00:00';
  }
  
  const { days, hours, minutes, seconds } = countdown;
  
  // 如果有天数，显示天数
  if (days > 0) {
    return `${days}天 ${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }
  
  // 否则只显示时:分:秒
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

/**
 * 持仓倒计时组件
 * 
 * 功能：
 * - 基于 UTC 时间计算倒计时
 * - 每秒更新显示
 * - 倒计时归零时触发回调
 * - 少于 10 秒时红色高亮
 */
export default function PositionCountdown({
  settlementTime,
  onExpire,
}: PositionCountdownProps) {
  const [countdown, setCountdown] = useState<CountdownDisplay>(() =>
    calculateCountdown(settlementTime)
  );
  const [hasExpired, setHasExpired] = useState<boolean>(false);

  /**
   * 更新倒计时
   */
  const updateCountdown = useCallback(() => {
    const newCountdown = calculateCountdown(settlementTime);
    setCountdown((prevCountdown) => {
      // 如果刚刚过期（从未过期变为过期），触发回调
      if (newCountdown.isExpired && !prevCountdown.isExpired && !hasExpired && onExpire) {
        setHasExpired(true);
        onExpire();
      }
      return newCountdown;
    });
  }, [settlementTime, hasExpired, onExpire]);

  /**
   * 每秒更新倒计时
   */
  useEffect(() => {
    // 立即更新一次
    updateCountdown();
    
    // 设置定时器每秒更新
    const timer = setInterval(updateCountdown, 1000);
    
    // 清理定时器
    return () => clearInterval(timer);
  }, [updateCountdown]);

  // 判断是否需要红色高亮（少于 10 秒）
  const isUrgent = countdown.totalSeconds > 0 && countdown.totalSeconds < 10;
  
  // 格式化显示文本
  const displayText = formatCountdown(countdown);

  return (
    <div className="flex items-center gap-2">
      {/* 倒计时图标 */}
      <svg
        className={`w-4 h-4 ${
          countdown.isExpired
            ? 'text-gray-400'
            : isUrgent
            ? 'text-red-400 animate-pulse'
            : 'text-indigo-400'
        }`}
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
        />
      </svg>

      {/* 倒计时文本 */}
      <div className="flex flex-col">
        <span className="text-xs text-gray-400">距离结算</span>
        <span
          className={`text-sm font-mono font-semibold ${
            countdown.isExpired
              ? 'text-gray-400'
              : isUrgent
              ? 'text-red-400 animate-pulse'
              : 'text-white'
          }`}
        >
          {displayText}
        </span>
      </div>
    </div>
  );
}
