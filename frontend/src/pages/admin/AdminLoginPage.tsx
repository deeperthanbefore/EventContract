import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAdmin } from '../../hooks/useAdmin';
import { adminWalletLogin } from '../../contexts/AdminContext';
import type { WalletType } from '../../types/wallet';

/**
 * 管理员登录页面
 * 提供钱包连接和签名认证流程
 */
export default function AdminLoginPage() {
  const navigate = useNavigate();
  const { isAuthenticated, isLoading, error, login, clearError } = useAdmin();
  const [connectingWallet, setConnectingWallet] = useState<WalletType | null>(null);

  // 如果已认证，重定向到管理后台
  useEffect(() => {
    if (isAuthenticated) {
      navigate('/admin/overview');
    }
  }, [isAuthenticated, navigate]);

  const handleLogin = async (walletType: WalletType) => {
    setConnectingWallet(walletType);
    clearError();
    console.info('[AdminLoginPage] 用户发起管理员登录', { walletType });
    
    try {
      await adminWalletLogin(login, walletType);
      console.info('[AdminLoginPage] 管理员登录成功', { walletType });
    } catch (err) {
      // 错误已在 AdminContext 中处理
      console.error('[AdminLoginPage] 管理员登录失败', { walletType, err });
    } finally {
      setConnectingWallet(null);
    }
  };

  const loading = isLoading || connectingWallet !== null;

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 to-gray-800 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-indigo-600 rounded-full mb-4">
            <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
            </svg>
          </div>
          <h1 className="text-3xl font-bold text-white mb-2">
            管理后台
          </h1>
          <p className="text-gray-400">
            使用授权钱包登录管理系统
          </p>
        </div>

        {/* Login Card */}
        <div className="bg-gray-800 rounded-xl shadow-2xl p-8 border border-gray-700">
          <div className="space-y-6">
            {/* 说明文字 */}
            <div className="text-center">
              <p className="text-gray-300 text-sm">
                请使用已授权的管理员钱包进行签名登录
              </p>
            </div>

            {/* 登录按钮 */}
            <div className="space-y-3">
              <button
                onClick={() => handleLogin('metamask')}
                disabled={loading}
                className="w-full flex items-center justify-center gap-3 px-6 py-4 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-800 disabled:cursor-not-allowed text-white font-medium rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-gray-800"
              >
                {connectingWallet === 'metamask' ? (
                  <>
                    <svg className="animate-spin h-5 w-5" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                    </svg>
                    <span>连接 MetaMask 中...</span>
                  </>
                ) : (
                  <span>使用 MetaMask 登录</span>
                )}
              </button>

              <button
                onClick={() => handleLogin('tokenpocket')}
                disabled={loading}
                className="w-full flex items-center justify-center gap-3 px-6 py-4 bg-gray-700 hover:bg-gray-600 disabled:bg-gray-700/70 disabled:cursor-not-allowed text-white font-medium rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-gray-500 focus:ring-offset-2 focus:ring-offset-gray-800"
              >
                {connectingWallet === 'tokenpocket' ? (
                  <>
                    <svg className="animate-spin h-5 w-5" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                    </svg>
                    <span>连接 TokenPocket 中...</span>
                  </>
                ) : (
                  <span>使用 TokenPocket 登录</span>
                )}
              </button>
            </div>

            {/* 错误消息 */}
            {error && (
              <div className="bg-red-900/50 border border-red-700 rounded-lg p-4">
                <div className="flex items-start gap-3">
                  <svg className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                  </svg>
                  <div className="flex-1">
                    <p className="text-sm text-red-300">{error}</p>
                    <button
                      onClick={clearError}
                      className="mt-2 text-xs text-red-400 hover:text-red-300 underline"
                    >
                      关闭
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* 提示信息 */}
        <div className="mt-6 text-center">
          <p className="text-gray-500 text-xs">
            仅限授权管理员访问 · 未授权钱包将被拒绝
          </p>
        </div>

        {/* 返回主站 */}
        <div className="mt-8 text-center">
          <button
            onClick={() => navigate('/')}
            className="text-gray-400 hover:text-white transition-colors text-sm"
          >
            ← 返回主站
          </button>
        </div>
      </div>
    </div>
  );
}
