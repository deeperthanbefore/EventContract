/**
 * 邀请链接展示组件
 * 显示用户的邀请链接并提供复制功能
 */

import { useState, useEffect } from 'react';
import { userService } from '../../services/userService';
import { ApiError } from '../../services/apiClient';

export default function ReferralLink() {
  const [referralLink, setReferralLink] = useState<string>('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    loadReferralLink();
  }, []);

  const loadReferralLink = async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await userService.getReferralLink();
      
      // 前端自动生成完整的邀请链接
      const baseUrl = window.location.origin;
      const fullLink = `${baseUrl}/login?ref=${response.referral_code}`;
      setReferralLink(fullLink);
    } catch (err) {
      const errorMessage = err instanceof ApiError 
        ? err.message 
        : '获取邀请链接失败';
      setError(errorMessage);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(referralLink);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('复制失败:', err);
    }
  };

  if (isLoading) {
    return (
      <div className="bg-gradient-to-br from-violet-500/20 to-fuchsia-500/20 backdrop-blur-sm border border-violet-500/30 rounded-xl p-5">
        <div className="flex items-center justify-center py-4">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-violet-400"></div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-gradient-to-br from-red-500/20 to-pink-500/20 backdrop-blur-sm border border-red-500/30 rounded-xl p-5">
        <div className="flex items-center justify-between mb-2">
          <span className="text-red-300 text-sm font-medium">邀请链接</span>
          <svg className="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        </div>
        <p className="text-red-200 text-sm">{error}</p>
        <button
          onClick={loadReferralLink}
          className="mt-3 px-4 py-2 bg-red-500/40 hover:bg-red-500/60 border border-red-400/50 rounded-lg text-white text-sm transition-all"
        >
          重试
        </button>
      </div>
    );
  }

  return (
    <div className="bg-gradient-to-br from-violet-500/20 to-fuchsia-500/20 backdrop-blur-sm border border-violet-500/30 rounded-xl p-5 hover:shadow-lg hover:shadow-violet-500/20 transition-all">
      <div className="flex items-center justify-between mb-3">
        <span className="text-violet-300 text-sm font-medium">我的邀请链接</span>
        <svg className="w-5 h-5 text-violet-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
        </svg>
      </div>
      
      <div className="bg-black/20 rounded-lg p-3 mb-3">
        <p className="text-white text-sm font-mono break-all">{referralLink}</p>
      </div>

      <button
        onClick={handleCopy}
        className="w-full px-4 py-2 bg-violet-500/40 hover:bg-violet-500/60 border border-violet-400/50 hover:border-violet-400/80 rounded-lg text-white font-medium transition-all shadow-lg shadow-violet-500/30 hover:shadow-violet-500/50 flex items-center justify-center gap-2"
      >
        {copied ? (
          <>
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
            已复制
          </>
        ) : (
          <>
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
            复制链接
          </>
        )}
      </button>
    </div>
  );
}
