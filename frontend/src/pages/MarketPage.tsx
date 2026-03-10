import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useWallet } from '../hooks/useWallet';
import BottomNav from '../components/layout/BottomNav';

interface MarketItem {
  symbol: string;
  name: string;
  icon: string;
  price: string;
  priceInCNY: string;
  volume: string;
  change24h: number;
}

export default function MarketPage() {
  const navigate = useNavigate();
  const { isConnected } = useWallet();
  const [activeTab, setActiveTab] = useState('spot');
  const [activeFilter, setActiveFilter] = useState('main');

  // 模拟行情数据
  const marketData: MarketItem[] = [
    { symbol: 'BTC/AMA', name: 'Bitcoin', icon: '₿', price: '103083.68', priceInCNY: '≈752510.864 CNY', volume: '2.3239 亿', change24h: -1.400 },
    { symbol: 'ETH/AMA', name: 'Ethereum', icon: 'Ξ', price: '3498.38', priceInCNY: '≈25538.174 CNY', volume: '65.4234 亿', change24h: 0.365 },
    { symbol: 'BNB/AMA', name: 'BNB', icon: '◆', price: '961.39', priceInCNY: '≈7018.147 CNY', volume: '22.1706 亿', change24h: -0.526 },
    { symbol: 'LTC/AMA', name: 'Litecoin', icon: 'Ł', price: '99.74', priceInCNY: '≈728.102 CNY', volume: '118.6475 亿', change24h: -1.763 },
    { symbol: 'ADA/AMA', name: 'Cardano', icon: '₳', price: '0.5657', priceInCNY: '≈4.130 CNY', volume: '10899.0464 亿', change24h: -0.352 },
    { symbol: 'LINK/AMA', name: 'Chainlink', icon: '🔗', price: '15.71', priceInCNY: '≈114.683 CNY', volume: '508.6083 亿', change24h: -0.254 },
    { symbol: 'ATOM/AMA', name: 'Cosmos', icon: '⚛', price: '2.938', priceInCNY: '≈21.447 CNY', volume: '202.9962 亿', change24h: -3.672 },
    { symbol: 'DOGE/AMA', name: 'Dogecoin', icon: 'Ð', price: '0.1749', priceInCNY: '≈1.277 CNY', volume: '115120.8117 亿', change24h: 0.063 },
    { symbol: 'SOL/AMA', name: 'Solana', icon: '◎', price: '155.3', priceInCNY: '≈1133.690 CNY', volume: '407.2856 亿', change24h: -1.752 },
    { symbol: 'DOT/AXI', name: 'Polkadot', icon: '●', price: '2.973', priceInCNY: '≈21.703 CNY', volume: '956.4074 亿', change24h: -5.077 },
  ];

  // 如果未连接钱包，重定向到登录页
  if (!isConnected) {
    navigate('/login');
    return null;
  }

  return (
    <div className="min-h-screen bg-black text-white pb-20">
      {/* Header */}
      <header className="sticky top-0 z-40 bg-black/95 backdrop-blur-sm border-b border-slate-800/50">
        <div className="container mx-auto px-4">
          {/* Top Bar */}
          <div className="flex items-center justify-between h-14">
            <div className="flex items-center gap-6">
              <button
                onClick={() => setActiveTab('spot')}
                className={`text-sm font-medium transition-colors ${
                  activeTab === 'spot' ? 'text-white' : 'text-slate-400'
                }`}
              >
                现货
              </button>
              <button
                onClick={() => setActiveTab('contract')}
                className={`text-sm font-medium transition-colors ${
                  activeTab === 'contract' ? 'text-white' : 'text-slate-400'
                }`}
              >
                合约
              </button>
              <button
                onClick={() => setActiveTab('select')}
                className={`text-sm font-medium transition-colors ${
                  activeTab === 'select' ? 'text-white' : 'text-slate-400'
                }`}
              >
                自选
              </button>
            </div>
            <button className="p-2 hover:bg-slate-800/50 rounded-lg transition-colors">
              <svg className="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
            </button>
          </div>

          {/* Filter Tabs */}
          <div className="flex items-center gap-2 pb-3 overflow-x-auto scrollbar-hide">
            {[
              { id: 'main', label: '主流币' },
              { id: 'hot', label: '热门榜' },
              { id: 'rise', label: '涨幅榜' },
              { id: 'price', label: '价格榜' },
            ].map((filter) => (
              <button
                key={filter.id}
                onClick={() => setActiveFilter(filter.id)}
                className={`px-4 py-1.5 rounded-full text-sm font-medium whitespace-nowrap transition-all ${
                  activeFilter === filter.id
                    ? 'bg-slate-800 text-white'
                    : 'bg-transparent text-slate-400 hover:text-slate-300'
                }`}
              >
                {filter.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Market List Header */}
      <div className="sticky top-[108px] z-30 bg-black/95 backdrop-blur-sm border-b border-slate-800/30">
        <div className="container mx-auto px-4 py-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <div className="flex-1">交易对</div>
            <div className="flex-1 text-right">最新价</div>
            <div className="w-20 text-right">今日涨跌幅</div>
          </div>
        </div>
      </div>

      {/* Market List */}
      <div className="container mx-auto px-4">
        <div className="divide-y divide-slate-800/30">
          {marketData.map((item, index) => (
            <div
              key={index}
              className="flex items-center justify-between py-3 hover:bg-slate-900/30 transition-colors cursor-pointer"
              onClick={() => navigate('/trade')}
            >
              {/* Left: Symbol & Volume */}
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <div className="w-6 h-6 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-full flex items-center justify-center text-sm">
                    {item.icon}
                  </div>
                  <span className="font-semibold text-white">{item.symbol}</span>
                </div>
                <div className="text-xs text-slate-500">{item.volume}</div>
              </div>

              {/* Center: Price */}
              <div className="flex-1 text-right">
                <div className={`font-mono font-semibold mb-1 ${
                  item.change24h >= 0 ? 'text-emerald-400' : 'text-red-400'
                }`}>
                  {item.price}
                </div>
                <div className="text-xs text-slate-500">{item.priceInCNY}</div>
              </div>

              {/* Right: Change */}
              <div className="w-20 text-right">
                <div className={`inline-block px-2 py-1 rounded text-xs font-medium ${
                  item.change24h >= 0
                    ? 'bg-emerald-500/20 text-emerald-400'
                    : 'bg-red-500/20 text-red-400'
                }`}>
                  {item.change24h >= 0 ? '+' : ''}{item.change24h.toFixed(3)}%
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Navigation */}
      <BottomNav />
    </div>
  );
}
