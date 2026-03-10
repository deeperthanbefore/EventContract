/**
 * 邀请列表展示组件
 * 显示用户邀请的所有用户列表，支持分页
 */

import { useState, useEffect } from 'react';
import { userService, type ReferralUser } from '../../services/userService';
import { ApiError } from '../../services/apiClient';

export default function ReferralList() {
  const [referrals, setReferrals] = useState<ReferralUser[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(10);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadReferrals();
  }, [page]);

  const loadReferrals = async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await userService.getReferrals({ page, page_size: pageSize });
      setReferrals(response.items);
      setTotal(response.total);
    } catch (err) {
      const errorMessage = err instanceof ApiError 
        ? err.message 
        : '获取邀请列表失败';
      setError(errorMessage);
    } finally {
      setIsLoading(false);
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    });
  };

  const formatAddress = (address: string) => {
    return `${address.slice(0, 6)}...${address.slice(-4)}`;
  };

  if (isLoading && referrals.length === 0) {
    return (
      <div className="bg-white/10 backdrop-blur-md rounded-2xl p-6 border border-white/20">
        <h3 className="text-2xl font-bold text-white mb-6">我的邀请</h3>
        <div className="flex items-center justify-center py-12">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-violet-400"></div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white/10 backdrop-blur-md rounded-2xl p-6 border border-white/20">
        <h3 className="text-2xl font-bold text-white mb-6">我的邀请</h3>
        <div className="text-center py-12">
          <svg className="w-16 h-16 text-red-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="text-red-300 mb-4">{error}</p>
          <button
            onClick={loadReferrals}
            className="px-6 py-2 bg-violet-500/40 hover:bg-violet-500/60 border border-violet-400/50 rounded-lg text-white font-medium transition-all"
          >
            重试
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-white/10 backdrop-blur-md rounded-2xl p-6 border border-white/20">
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-2xl font-bold text-white">我的邀请</h3>
        <div className="bg-violet-500/30 px-4 py-2 rounded-lg border border-violet-400/50">
          <span className="text-violet-200 text-sm font-medium">总计: </span>
          <span className="text-white text-lg font-bold">{total}</span>
        </div>
      </div>

      {referrals.length === 0 ? (
        <div className="text-center py-12">
          <svg className="w-16 h-16 text-gray-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
          </svg>
          <p className="text-gray-400 text-lg">暂无邀请记录</p>
          <p className="text-gray-500 text-sm mt-2">分享您的邀请链接来邀请新用户</p>
        </div>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-white/10">
                  <th className="text-left py-3 px-4 text-violet-300 font-medium text-sm">钱包地址</th>
                  <th className="text-left py-3 px-4 text-violet-300 font-medium text-sm">等级</th>
                  <th className="text-left py-3 px-4 text-violet-300 font-medium text-sm">加入时间</th>
                </tr>
              </thead>
              <tbody>
                {referrals.map((referral) => (
                  <tr 
                    key={referral.id} 
                    className="border-b border-white/5 hover:bg-white/5 transition-colors"
                  >
                    <td className="py-3 px-4">
                      <span className="text-white font-mono text-sm">
                        {formatAddress(referral.wallet_address)}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                        Level {referral.user_level}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-gray-300 text-sm">
                        {formatDate(referral.created_at)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* 分页控件 */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between mt-6 pt-4 border-t border-white/10">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page === 1 || isLoading}
                className="px-4 py-2 bg-violet-500/40 hover:bg-violet-500/60 disabled:bg-gray-500/20 disabled:cursor-not-allowed border border-violet-400/50 disabled:border-gray-500/30 rounded-lg text-white font-medium transition-all flex items-center gap-2"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                </svg>
                上一页
              </button>

              <span className="text-gray-300">
                第 {page} / {totalPages} 页
              </span>

              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page === totalPages || isLoading}
                className="px-4 py-2 bg-violet-500/40 hover:bg-violet-500/60 disabled:bg-gray-500/20 disabled:cursor-not-allowed border border-violet-400/50 disabled:border-gray-500/30 rounded-lg text-white font-medium transition-all flex items-center gap-2"
              >
                下一页
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
