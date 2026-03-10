/**
 * 时间处理工具函数
 * 统一使用 UTC 时区处理价格目标的时间
 */

/**
 * 将 UTC datetime-local 格式转换为 ISO 字符串（精确到秒）
 * @param utcDateTimeString - UTC 时间字符串，格式: "2024-12-01T10:30:45" 或 "2024/12/01 10:30:45"
 * @returns ISO 8601 格式的 UTC 时间字符串，格式: "2024-12-01T10:30:45Z"
 * @example
 * utcDateTimeToISO("2024-12-01T10:30:45") // "2024-12-01T10:30:45Z"
 * utcDateTimeToISO("2024/12/01 10:30:45") // "2024-12-01T10:30:45Z"
 */
export function utcDateTimeToISO(utcDateTimeString: string): string {
  if (!utcDateTimeString) {
    throw new Error('UTC datetime string is required');
  }
  
  // 规范化输入格式：将斜杠替换为连字符，空格替换为 T
  // "2025/11/27 07:35:00" -> "2025-11-27T07:35:00"
  // "2025-11-27T07:35" -> "2025-11-27T07:35:00" (补充秒数)
  let normalized = utcDateTimeString
    .replace(/\//g, '-')  // 替换斜杠为连字符
    .replace(' ', 'T');   // 替换空格为 T
  
  // 检查是否缺少秒数（datetime-local 有时不返回秒数）
  // 格式: YYYY-MM-DDTHH:mm (16字符) 需要补充 :ss
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(normalized)) {
    normalized = `${normalized}:00`;
  }
  
  // 确保格式正确（YYYY-MM-DDTHH:mm:ss）
  const match = normalized.match(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/);
  if (!match) {
    throw new Error('Invalid UTC datetime format. Expected: YYYY-MM-DDTHH:mm:ss or YYYY/MM/DD HH:mm:ss');
  }
  
  // 添加 Z 后缀表示 UTC 时区
  return `${normalized}Z`;
}

/**
 * 将 UTC ISO 字符串转换为 datetime-local 格式（精确到秒）
 * @param utcISOString - ISO 8601 格式的 UTC 时间字符串
 * @returns datetime-local 格式的字符串，格式: "2024-12-01T10:30:45"
 * @example
 * isoToUTCDateTime("2024-12-01T10:30:45Z") // "2024-12-01T10:30:45"
 * isoToUTCDateTime("2024-12-01T10:30:45.123Z") // "2024-12-01T10:30:45"
 * isoToUTCDateTime("2024-12-01T10:30:45+00:00") // "2024-12-01T10:30:45"
 */
export function isoToUTCDateTime(utcISOString: string): string {
  if (!utcISOString) {
    throw new Error('UTC ISO string is required');
  }
  
  // 移除毫秒和时区标识，保留到秒
  // "2024-12-01T10:30:45.123Z" -> "2024-12-01T10:30:45"
  // "2024-12-01T10:30:45Z" -> "2024-12-01T10:30:45"
  // "2024-12-01T10:30:45+00:00" -> "2024-12-01T10:30:45"
  return utcISOString
    .replace(/\.\d{3}Z$/, '')      // 移除毫秒和 Z
    .replace(/Z$/, '')              // 移除 Z
    .replace(/\+00:00$/, '')        // 移除 +00:00
    .replace(/\.\d{6}\+00:00$/, '') // 移除微秒和 +00:00
    .slice(0, 19);                  // 确保只保留前19个字符 (YYYY-MM-DDTHH:mm:ss)
}

/**
 * 格式化 UTC 时间为显示字符串（带 UTC 标注）
 * @param utcISOString - ISO 8601 格式的 UTC 时间字符串
 * @returns 格式化的显示字符串，格式: "2024-12-01 10:30:45 UTC"
 * @example
 * formatUTCDateTime("2024-12-01T10:30:45Z") // "2024-12-01 10:30:45 UTC"
 * formatUTCDateTime("2024-12-01T10:30:45.123Z") // "2024-12-01 10:30:45 UTC"
 */
export function formatUTCDateTime(utcISOString: string): string {
  if (!utcISOString) {
    return '';
  }
  
  try {
    // 解析 ISO 字符串
    const date = new Date(utcISOString);
    
    // 检查日期是否有效
    if (isNaN(date.getTime())) {
      throw new Error('Invalid date');
    }
    
    // 获取 UTC 时间的各个部分
    const year = date.getUTCFullYear();
    const month = String(date.getUTCMonth() + 1).padStart(2, '0');
    const day = String(date.getUTCDate()).padStart(2, '0');
    const hours = String(date.getUTCHours()).padStart(2, '0');
    const minutes = String(date.getUTCMinutes()).padStart(2, '0');
    const seconds = String(date.getUTCSeconds()).padStart(2, '0');
    
    return `${year}-${month}-${day} ${hours}:${minutes}:${seconds} UTC`;
  } catch (error) {
    console.error('Error formatting UTC datetime:', error);
    return utcISOString;
  }
}
