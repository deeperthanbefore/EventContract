import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useWallet } from '../hooks/useWallet';
import TransactionHistory from '../components/wallet/TransactionHistory';
import SettingsModal from '../components/wallet/SettingsModal';
import DashboardHeader from '../components/layout/DashboardHeader';
import ReferralLink from '../components/wallet/ReferralLink';
import ReferralList from '../components/wallet/ReferralList';
import BottomNav from '../components/layout/BottomNav';
import { SUPPORTED_CHAINS } from '../constants/chains';

export default function DashboardPage() {
  const navigate = useNavigate();
  const { address, isConnected, balance, chainId } = useWallet();
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const currentChain = chainId ? SUPPORTED_CHAINS[chainId] : null;

  // 如果未连接，重定向到登录页
  useEffect(() => {
    if (!isConnected) {
      navigate('/login');
    }
  }, [isConnected, navigate]);

  if (!isConnected || !address) {
    return null;
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900 overflow-x-hidden">
      {/* Animated Background */}
      <div className="fixed inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-purple-500/10 rounded-full blur-3xl animate-pulse" />
        <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-indigo-500/10 rounded-full blur-3xl animate-pulse delay-1000" />
      </div>

      <DashboardHeader />

      {/* Main Content */}
      <div className="relative container mx-auto px-4 py-6 pb-20 max-w-7xl">
        {/* Stats Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-gradient-to-br from-indigo-500/20 to-purple-500/20 backdrop-blur-sm border border-indigo-500/30 rounded-xl p-5 hover:shadow-lg hover:shadow-indigo-500/20 transition-all">
            <div className="flex items-center justify-between mb-2">
              <span className="text-indigo-300 text-sm font-medium">钱包地址</span>
              <svg className="w-5 h-5 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z" />
              </svg>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <div className="text-white font-mono text-sm">{address?.slice(0, 10)}...{address?.slice(-8)}</div>
                <button
                  onClick={() => setIsSettingsOpen(true)}
                  className="p-2 bg-indigo-500/40 hover:bg-indigo-500/60 border border-indigo-400/50 hover:border-indigo-400/80 rounded-lg transition-all group shadow-lg shadow-indigo-500/30 hover:shadow-indigo-500/50"
                  aria-label="设置"
                >
                  <svg className="w-5 h-5 text-indigo-200 group-hover:text-white group-hover:rotate-90 transition-all duration-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                </button>
              </div>
              <div className="flex items-center gap-2">
                {currentChain?.iconUrl && (
                  <img src={currentChain.iconUrl} alt={currentChain.chainName} className="w-5 h-5 rounded-full" />
                )}
                <span className="text-indigo-200 text-xs font-medium">
                  {currentChain?.chainName || 'Unknown Network'}
                </span>
              </div>
            </div>
          </div>
          
          <div className="bg-gradient-to-br from-emerald-500/20 to-teal-500/20 backdrop-blur-sm border border-emerald-500/30 rounded-xl p-5 hover:shadow-lg hover:shadow-emerald-500/20 transition-all">
            <div className="flex items-center justify-between mb-2">
              <span className="text-emerald-300 text-sm font-medium">账户余额</span>
              <svg className="w-5 h-5 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="text-white font-semibold text-lg">{balance?.formatted} {balance?.symbol}</div>
          </div>
          
          <div className="bg-gradient-to-br from-green-500/20 to-emerald-500/20 backdrop-blur-sm border border-green-500/30 rounded-xl p-5 hover:shadow-lg hover:shadow-green-500/20 transition-all">
            <div className="flex items-center justify-between mb-2">
              <span className="text-green-300 text-sm font-medium">网络状态</span>
              <svg className="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
              </svg>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 bg-green-400 rounded-full animate-pulse" />
              <span className="text-white font-semibold">已连接</span>
            </div>
          </div>

          {/* 邀请链接卡片 */}
          <ReferralLink />
        </div>

        {/* 邀请列表 */}
        <div className="mb-6">
          <ReferralList />
        </div>

        {/* Transaction History */}
        <div className="bg-white/10 backdrop-blur-md rounded-2xl p-6 border border-white/20">
          <h3 className="text-2xl font-bold text-white mb-6">交易历史</h3>
          <TransactionHistory />
        </div>
      </div>

      {/* 设置弹窗 */}
      <SettingsModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />

      {/* 底部导航 */}
      <BottomNav />
    </div>
  );
}
