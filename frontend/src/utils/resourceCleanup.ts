/**
 * 资源清理工具
 * 帮助管理和清理各种资源，避免内存泄漏
 */

/**
 * 清理定时器
 */
export function clearTimer(timerId: NodeJS.Timeout | number | null | undefined): void {
  if (timerId) {
    clearTimeout(timerId as any);
  }
}

/**
 * 清理 WebSocket 连接
 */
export function closeWebSocket(ws: WebSocket | null | undefined): void {
  if (!ws) return;

  try {
    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
      ws.close();
      console.log('WebSocket 连接已关闭');
    }
  } catch (err) {
    console.error('关闭 WebSocket 时出错:', err);
  }
}

/**
 * 取消防抖/节流函数
 */
export function cancelDebouncedFunction(fn: any): void {
  if (fn && typeof fn.cancel === 'function') {
    fn.cancel();
  }
}

/**
 * 清理图表实例
 */
export function destroyChart(chart: any): void {
  if (!chart) return;

  try {
    if (typeof chart.remove === 'function') {
      chart.remove();
      console.log('图表实例已销毁');
    }
  } catch (err) {
    console.error('销毁图表时出错:', err);
  }
}
