import { useContext } from 'react';
import { AdminContext } from '../contexts/AdminContext';
import type { AdminContextValue } from '../types/admin';

/**
 * useAdmin Hook
 * 提供访问 AdminContext 的便捷方式
 * 
 * @returns {AdminContextValue} 完整的管理员上下文值
 * @throws {Error} 如果在 AdminProvider 外部使用会抛出错误
 */
export function useAdmin(): AdminContextValue {
  const context = useContext(AdminContext);

  if (!context) {
    throw new Error('useAdmin 必须在 AdminProvider 内部使用');
  }

  return context;
}
