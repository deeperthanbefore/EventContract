/**
 * 图表辅助工具函数
 * 提供图表相关的通用功能
 */

import type { CandlestickData, Time } from 'lightweight-charts';

/**
 * 智能计算价格显示精度
 * 根据价格的有效数字和变化范围自动确定最佳小数位数
 * 
 * @param price - 单个价格或价格数组
 * @returns 建议的小数位数（0-8）
 * 
 * @example
 * ```ts
 * calculatePricePrecision(0.9998) // 返回 4
 * calculatePricePrecision(43250.5) // 返回 2
 * calculatePricePrecision([0.9998, 1.0001, 0.9999]) // 返回 4
 * ```
 */
export function calculatePricePrecision(price: number | number[]): number {
  const prices = Array.isArray(price) ? price : [price];
  
  // 过滤掉无效价格
  const validPrices = prices.filter(p => p > 0 && isFinite(p));
  if (validPrices.length === 0) {
    return 2; // 默认精度
  }

  // 计算价格范围
  const minPrice = Math.min(...validPrices);
  const maxPrice = Math.max(...validPrices);
  const avgPrice = validPrices.reduce((sum, p) => sum + p, 0) / validPrices.length;
  const priceRange = maxPrice - minPrice;

  // 方法1：基于价格变化范围计算精度
  // 如果价格变化很小，需要更高精度来显示差异
  let precisionByRange = 2;
  if (priceRange > 0) {
    // 计算需要多少位小数才能显示出 0.01% 的变化
    const minMeaningfulChange = avgPrice * 0.0001; // 0.01% 的变化
    precisionByRange = Math.max(0, Math.ceil(-Math.log10(minMeaningfulChange)));
  }

  // 方法2：基于价格大小计算精度
  // 确保至少显示 4 位有效数字
  let precisionBySize = 2;
  if (avgPrice < 0.0001) {
    precisionBySize = 8;
  } else if (avgPrice < 0.001) {
    precisionBySize = 7;
  } else if (avgPrice < 0.01) {
    precisionBySize = 6;
  } else if (avgPrice < 0.1) {
    precisionBySize = 5;
  } else if (avgPrice < 1) {
    precisionBySize = 4;
  } else if (avgPrice < 10) {
    precisionBySize = 3;
  } else {
    // 对于价格 >= 10 的币种，始终显示 2 位小数
    // 这样可以显示如 91,428.55 而不是 91428
    precisionBySize = 2;
  }

  // 取两种方法的最大值，确保精度足够
  const precision = Math.max(precisionByRange, precisionBySize);

  // 限制在合理范围内（0-8位小数），但至少保留 2 位小数
  return Math.min(8, Math.max(2, precision));
}

/**
 * 根据时间间隔获取建议的 K 线数据量
 * 
 * @param interval - 时间间隔（如 "1m", "15m", "1h", "4h", "1d", "1w"）
 * @returns K 线数据量
 */
export function getKlineLimitByInterval(interval: string): number {
  // 短周期（1分钟、15分钟）加载更多数据
  if (interval === '1m' || interval === '15m') {
    return 500;
  }
  // 中周期（1小时、4小时）加载中等数据量
  if (interval === '1h' || interval === '4h') {
    return 300;
  }
  // 长周期（1天、1周）加载较少数据
  if (interval === '1d' || interval === '1w') {
    return 200;
  }
  // 默认值
  return 500;
}

/**
 * 计算简单移动平均线 (SMA)
 * 
 * @param data - K 线数据数组
 * @param period - 周期（如 5、10、20）
 * @returns 移动平均线数据数组
 */
export function calculateSMA(
  data: CandlestickData<Time>[],
  period: number
): { time: Time; value: number }[] {
  const result: { time: Time; value: number }[] = [];

  // 数据不足一个周期，无法计算
  if (data.length < period) {
    return result;
  }

  // 从第 period 个数据点开始计算
  for (let i = period - 1; i < data.length; i++) {
    let sum = 0;
    // 计算最近 period 个收盘价的总和
    for (let j = 0; j < period; j++) {
      sum += data[i - j].close;
    }
    // 计算平均值
    const average = sum / period;
    result.push({
      time: data[i].time,
      value: average,
    });
  }

  return result;
}

/**
 * 格式化价格显示
 * 优先使用提供的精度，否则使用智能精度计算
 * 
 * @param price - 价格数值
 * @param precision - 可选的精度（小数位数），如果不提供则自动计算
 * @returns 格式化后的价格字符串
 */
export function formatPrice(price: number, precision?: number): string {
  const finalPrecision = precision !== undefined ? precision : calculatePricePrecision(price);
  return price.toFixed(finalPrecision);
}

/**
 * 格式化涨跌幅显示
 * 
 * @param percent - 涨跌幅百分比
 * @returns 格式化后的涨跌幅字符串（带符号）
 */
export function formatPercent(percent: number): string {
  const sign = percent >= 0 ? '+' : '';
  return `${sign}${percent.toFixed(2)}%`;
}

/**
 * 格式化成交量显示
 * 将大数字转换为 K、M、B 等单位
 * 
 * @param volume - 成交量数值
 * @returns 格式化后的成交量字符串
 */
export function formatVolume(volume: number): string {
  if (volume >= 1_000_000_000) {
    return `${(volume / 1_000_000_000).toFixed(2)}B`;
  }
  if (volume >= 1_000_000) {
    return `${(volume / 1_000_000).toFixed(2)}M`;
  }
  if (volume >= 1_000) {
    return `${(volume / 1_000).toFixed(2)}K`;
  }
  return volume.toFixed(2);
}

/**
 * 判断价格变化是否为正
 * 
 * @param priceChangePercent - 价格变化百分比
 * @returns 是否为正变化
 */
export function isPriceChangePositive(priceChangePercent: number): boolean {
  return priceChangePercent >= 0;
}

/**
 * 获取价格变化的颜色类名
 * 
 * @param priceChangePercent - 价格变化百分比
 * @returns Tailwind CSS 颜色类名
 */
export function getPriceChangeColorClass(priceChangePercent: number): string {
  return isPriceChangePositive(priceChangePercent) ? 'text-green-500' : 'text-red-500';
}

/**
 * 转换交易对符号格式
 * 将显示格式（BTC/AMA）转换为内部格式（BTCAMA）
 * 
 * @param symbol - 显示格式的交易对符号（如 "BTC/AMA"）
 * @returns 内部格式的交易对符号（如 "BTCAMA"）
 */
export function convertSymbolToBinanceFormat(symbol: string): string {
  return symbol.replace('/', '');
}

/**
 * 转换交易对符号为显示格式
 * 将币安 API 格式（BTCUSDT）转换为显示格式（BTC/AMA）
 * 
 * @param symbol - 币安 API 格式的交易对符号（如 "BTCUSDT"）
 * @returns 显示格式的交易对符号（如 "BTC/AMA"）
 */
export function convertSymbolToDisplayFormat(symbol: string): string {
  // 移除 USDT 后缀并添加斜杠，显示为平台币 AMA
  const baseAsset = symbol.replace('USDT', '');
  return `${baseAsset}/AMA`;
}
