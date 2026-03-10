/**
 * 汇率服务模块
 * 
 * 提供汇率查询功能，替代原有的 coinService
 */
import { apiClient } from './apiClient';

export interface ExchangeRateResponse {
  rate: string;
  updated_at: string;
}

/**
 * 获取 USDT/CNY 汇率
 * 
 * @returns Promise<number> 汇率值
 * @throws Error 如果 API 调用失败且无法使用默认值
 */
export async function getUsdtCnyRate(): Promise<number> {
  try {
    // apiClient.get 返回的是 response.data（已经解包）
    const data = await apiClient.get<ExchangeRateResponse>('/exchange-rate/usdt-cny');
    
    if (data && data.rate) {
      const rate = parseFloat(data.rate);
      // 验证解析后的汇率是否有效
      if (!isNaN(rate) && rate > 0) {
        console.log(`获取 USDT/CNY 汇率成功: ${rate}`);
        return rate;
      }
    }
    
    // API 返回数据格式错误，使用默认汇率
    console.warn('汇率 API 返回数据格式错误，使用默认汇率 7.2');
    return 7.2;
  } catch (error) {
    console.error('获取 USDT/CNY 汇率失败:', error);
    // 网络错误或其他异常，使用默认汇率
    return 7.2;
  }
}
