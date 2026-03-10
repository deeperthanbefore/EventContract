import { useNavigate } from 'react-router-dom';
import { useState } from 'react';
import GlowingButton from '../components/common/GlowingButton';
import { useWallet } from '../hooks/useWallet';
import BottomNav from '../components/layout/BottomNav';

// 模拟交易对数据
interface TradingPair {
  symbol: string;
  name: string;
  price: string;
  change24h: number;
  volume24h: string;
  icon: string;
}

export default function HomePage() {
  const navigate = useNavigate();
  const { isConnected } = useWallet();
  const [tradingPairs] = useState<TradingPair[]>([
    { symbol: 'BTC/AMA', name: 'Bitcoin', price: '43,256.80', change24h: 2.34, volume24h: '2.8B', icon: '₿' },
    { symbol: 'ETH/AMA', name: 'Ethereum', price: '2,287.45', change24h: -1.23, volume24h: '1.2B', icon: 'Ξ' },
    { symbol: 'BNB/AMA', name: 'BNB', price: '312.67', change24h: 3.45, volume24h: '456M', icon: '◆' },
    { symbol: 'SOL/AMA', name: 'Solana', price: '98.23', change24h: 5.67, volume24h: '789M', icon: '◎' },
    { symbol: 'ARB/AMA', name: 'Arbitrum', price: '1.23', change24h: -2.34, volume24h: '234M', icon: '🔷' },
    { symbol: 'MATIC/AMA', name: 'Polygon', price: '0.87', change24h: 1.89, volume24h: '345M', icon: '⬡' },
    { symbol: 'AVAX/AMA', name: 'Avalanche', price: '36.45', change24h: 4.12, volume24h: '567M', icon: '🔺' },
    { symbol: 'LINK/AMA', name: 'Chainlink', price: '14.56', change24h: -0.89, volume24h: '123M', icon: '🔗' },
  ]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950">
      {/* Header */}
      <header className="border-b border-slate-800/50 backdrop-blur-sm bg-slate-950/80 sticky top-0 z-50">
        <div className="container mx-auto px-4">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-8">
              {/* 九宫格按钮 - 仅在已连接钱包时显示 */}
              {isConnected && (
                <button
                  onClick={() => navigate('/dashboard')}
                  className="p-2 hover:bg-slate-800/50 rounded-lg transition-all group"
                  aria-label="控制台"
                >
                  <div className="grid grid-cols-3 gap-1 w-6 h-6">
                    {[...Array(9)].map((_, i) => (
                      <div
                        key={i}
                        className="w-1.5 h-1.5 bg-slate-400 rounded-sm group-hover:bg-indigo-400 transition-colors"
                      />
                    ))}
                  </div>
                </button>
              )}
              
              <h1 className="text-xl font-bold bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent">
                instantContract
              </h1>
              <nav className="hidden md:flex gap-6">
                <a href="#trade" className="text-sm text-slate-400 hover:text-white transition-colors">交易</a>
                <a href="#features" className="text-sm text-slate-400 hover:text-white transition-colors">功能</a>
                <a href="#about" className="text-sm text-slate-400 hover:text-white transition-colors">关于</a>
              </nav>
            </div>
            {/* 连接钱包按钮 - 仅在未连接钱包时显示 */}
            {!isConnected && (
              <GlowingButton
                onClick={() => navigate('/login')}
                variant="primary"
                className="text-sm px-6 py-2"
              >
                连接钱包
              </GlowingButton>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <div className="relative container mx-auto px-4 py-16 pb-20 md:py-24">
        {/* Hero Content */}
        <div className="text-center max-w-4xl mx-auto mb-16">
          <div className="inline-flex items-center gap-3 mb-6">
            <div className="w-16 h-16 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center shadow-lg shadow-indigo-500/50">
              <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
            </div>
          </div>
          <h1 className="text-5xl md:text-6xl font-bold text-white mb-4">
            instantContract
          </h1>
          <p className="text-xl text-slate-400 mb-8">
            下一代 Web3 去中心化交易平台 · 一键即达，秒级交易
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center">
            <GlowingButton
              onClick={() => navigate('/login')}
              variant="primary"
              className="text-base px-8 py-3"
            >
              充值
            </GlowingButton>
            <button
              onClick={() => navigate('/login')}
              className="px-8 py-3 rounded-xl font-medium text-white border border-slate-700 hover:border-slate-600 hover:bg-slate-800/50 transition-all"
            >
              推荐好友
            </button>
          </div>
        </div>

        {/* Feature Icons */}
        <div className="grid grid-cols-5 gap-4 max-w-3xl mx-auto mb-16">
          {[
            { icon: '⚡', label: '即时交易' },
            { icon: '🔒', label: '安全保障' },
            { icon: '💰', label: '低手续费' },
            { icon: '🌐', label: '多链支持' },
            { icon: '📊', label: '实时行情' },
          ].map((feature, idx) => (
            <div key={idx} className="flex flex-col items-center gap-2 p-4 rounded-xl bg-slate-900/50 border border-slate-800 hover:border-indigo-500/50 transition-all cursor-pointer group">
              <div className="text-3xl group-hover:scale-110 transition-transform">{feature.icon}</div>
              <div className="text-xs text-slate-400 group-hover:text-white transition-colors">{feature.label}</div>
            </div>
          ))}
        </div>

        {/* Product Highlight */}
        <div id="features" className="bg-slate-900/50 border border-slate-800 rounded-2xl p-8 max-w-4xl mx-auto mb-16">
          <div className="flex flex-col md:flex-row items-center gap-8">
            <div className="flex-1">
              <div className="w-full h-48 bg-gradient-to-br from-indigo-500/20 to-purple-600/20 rounded-xl flex items-center justify-center border border-indigo-500/30">
                <svg className="w-24 h-24 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
              </div>
            </div>
            <div className="flex-1">
              <h2 className="text-2xl font-bold text-white mb-3">
                量子级速度，颠覆传统交易
              </h2>
              <p className="text-slate-400 leading-relaxed mb-4">
                采用先进的 Layer 2 技术和智能路由算法，实现毫秒级交易确认。告别漫长等待，享受极致流畅的交易体验。
              </p>
              <div className="flex flex-wrap gap-2">
                <span className="px-3 py-1 bg-indigo-500/20 text-indigo-300 rounded-lg text-sm">秒级确认</span>
                <span className="px-3 py-1 bg-purple-500/20 text-purple-300 rounded-lg text-sm">节省 50% Gas</span>
                <span className="px-3 py-1 bg-pink-500/20 text-pink-300 rounded-lg text-sm">智能路由</span>
              </div>
            </div>
          </div>
        </div>

        {/* Trading Pairs */}
        <div id="trade" className="max-w-6xl mx-auto mb-16">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-2xl font-bold text-white">热门交易对</h2>
            <button className="text-sm text-indigo-400 hover:text-indigo-300 transition-colors">
              查看全部 →
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {tradingPairs.map((pair, idx) => (
              <div
                key={idx}
                className="bg-slate-900/50 border border-slate-800 rounded-xl p-4 hover:border-indigo-500/50 transition-all cursor-pointer group"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-full flex items-center justify-center text-xl">
                      {pair.icon}
                    </div>
                    <div>
                      <div className="font-semibold text-white group-hover:text-indigo-400 transition-colors">
                        {pair.symbol}
                      </div>
                      <div className="text-xs text-slate-500">{pair.name}</div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-lg text-white">${pair.price}</div>
                    <div className={`text-sm font-medium ${pair.change24h >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {pair.change24h >= 0 ? '+' : ''}{pair.change24h}%
                    </div>
                  </div>
                  <button className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                    pair.change24h >= 0 
                      ? 'bg-emerald-500/20 text-emerald-400 hover:bg-emerald-500/30' 
                      : 'bg-red-500/20 text-red-400 hover:bg-red-500/30'
                  }`}>
                    {pair.change24h >= 0 ? '买入' : '卖出'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Invite Section */}
        <div className="bg-gradient-to-r from-indigo-900/50 to-purple-900/50 border border-indigo-500/30 rounded-2xl p-8 max-w-4xl mx-auto mb-16">
          <div className="flex flex-col md:flex-row items-center justify-between gap-6">
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-2xl flex items-center justify-center">
                <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
                </svg>
              </div>
              <div>
                <h3 className="text-xl font-bold text-white mb-1">邀请好友，赚取佣金</h3>
                <p className="text-slate-400 text-sm">推荐用户注册，最高可获得 5% 交易佣金分成</p>
              </div>
            </div>
            <button
              onClick={() => navigate('/login')}
              className="px-6 py-3 bg-white text-indigo-600 rounded-xl font-medium hover:bg-slate-100 transition-all whitespace-nowrap"
            >
              立即邀请
            </button>
          </div>
        </div>

        {/* Announcements */}
        <div id="about" className="max-w-4xl mx-auto">
          <h2 className="text-2xl font-bold text-white mb-6">📢 公告</h2>
          <div className="space-y-3">
            <div className="bg-slate-900/50 border border-slate-800 rounded-xl p-4 hover:border-indigo-500/50 transition-all cursor-pointer">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="text-2xl">🎉</span>
                  <div>
                    <div className="text-white font-medium">平台正式上线，新用户注册送 100 AMA 体验金</div>
                    <div className="text-xs text-slate-500 mt-1">2025-11-13 10:00:00</div>
                  </div>
                </div>
                <svg className="w-5 h-5 text-slate-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
              </div>
            </div>
            <div className="bg-slate-900/50 border border-slate-800 rounded-xl p-4 hover:border-indigo-500/50 transition-all cursor-pointer">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="text-2xl">🔒</span>
                  <div>
                    <div className="text-white font-medium">智能合约已通过 CertiK 安全审计</div>
                    <div className="text-xs text-slate-500 mt-1">2025-11-10 14:30:00</div>
                  </div>
                </div>
                <svg className="w-5 h-5 text-slate-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Footer */}
      <footer className="border-t border-slate-800/50 bg-slate-950/80 py-12 mt-20">
        <div className="container mx-auto px-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8 mb-8">
            <div>
              <h3 className="text-lg font-bold bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent mb-3">
                instantContract
              </h3>
              <p className="text-slate-500 text-sm leading-relaxed">
                下一代 Web3 去中心化交易平台，为全球用户提供快速、安全、透明的区块链交易服务。
              </p>
            </div>
            <div>
              <h4 className="font-semibold text-white mb-3 text-sm">产品</h4>
              <ul className="space-y-2 text-slate-500 text-sm">
                <li><a href="#trade" className="hover:text-indigo-400 transition-colors">即时合约</a></li>
                <li><a href="#features" className="hover:text-indigo-400 transition-colors">快速交易</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">邀请返佣</a></li>
              </ul>
            </div>
            <div>
              <h4 className="font-semibold text-white mb-3 text-sm">资源</h4>
              <ul className="space-y-2 text-slate-500 text-sm">
                <li><a href="#" className="hover:text-indigo-400 transition-colors">开发文档</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">API 接口</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">使用教程</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">社区论坛</a></li>
              </ul>
            </div>
            <div>
              <h4 className="font-semibold text-white mb-3 text-sm">关于</h4>
              <ul className="space-y-2 text-slate-500 text-sm">
                <li><a href="#about" className="hover:text-indigo-400 transition-colors">关于我们</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">安全审计</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">隐私政策</a></li>
                <li><a href="#" className="hover:text-indigo-400 transition-colors">服务条款</a></li>
              </ul>
            </div>
          </div>
          <div className="border-t border-slate-800/50 pt-6 flex flex-col md:flex-row items-center justify-between gap-4">
            <p className="text-slate-600 text-xs">
              © 2025 instantContract. All rights reserved.
            </p>
            <div className="flex items-center gap-4">
              <a href="#" className="text-slate-600 hover:text-indigo-400 transition-colors">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M23 3a10.9 10.9 0 01-3.14 1.53 4.48 4.48 0 00-7.86 3v1A10.66 10.66 0 013 4s-4 9 5 13a11.64 11.64 0 01-7 2c9 5 20 0 20-11.5a4.5 4.5 0 00-.08-.83A7.72 7.72 0 0023 3z" />
                </svg>
              </a>
              <a href="#" className="text-slate-600 hover:text-indigo-400 transition-colors">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0024 12c0-6.63-5.37-12-12-12z" />
                </svg>
              </a>
              <a href="#" className="text-slate-600 hover:text-indigo-400 transition-colors">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M20.317 4.37a19.791 19.791 0 00-4.885-1.515.074.074 0 00-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 00-5.487 0 12.64 12.64 0 00-.617-1.25.077.077 0 00-.079-.037A19.736 19.736 0 003.677 4.37a.07.07 0 00-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 00.031.057 19.9 19.9 0 005.993 3.03.078.078 0 00.084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 00-.041-.106 13.107 13.107 0 01-1.872-.892.077.077 0 01-.008-.128 10.2 10.2 0 00.372-.292.074.074 0 01.077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 01.078.01c.12.098.246.198.373.292a.077.077 0 01-.006.127 12.299 12.299 0 01-1.873.892.077.077 0 00-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 00.084.028 19.839 19.839 0 006.002-3.03.077.077 0 00.032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 00-.031-.03zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z" />
                </svg>
              </a>
            </div>
          </div>
        </div>
      </footer>

      {/* 底部导航 - 仅在已连接钱包时显示 */}
      {isConnected && <BottomNav />}
    </div>
  );
}
