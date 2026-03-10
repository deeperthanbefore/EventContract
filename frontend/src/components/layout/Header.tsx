import React from 'react';
import { Link } from 'react-router-dom';
import { useWallet } from '../../hooks/useWallet';
import WalletAddress from '../common/WalletAddress';

const Header: React.FC = () => {
  const { address, isConnected, disconnect } = useWallet();

  return (
    <header className="bg-white shadow-sm border-b border-gray-200">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          {/* Logo 和导航 */}
          <div className="flex items-center">
            <Link to="/" className="flex items-center">
              <h1 className="text-xl md:text-2xl font-bold text-blue-600 hover:text-blue-700 transition-colors">
                instantContract
              </h1>
            </Link>
            
            {/* 导航链接 - 桌面端 */}
            <nav className="hidden md:flex ml-10 space-x-8">
              <Link
                to="/"
                className="text-gray-700 hover:text-blue-600 px-3 py-2 text-sm font-medium transition-colors"
              >
                首页
              </Link>
              {isConnected && (
                <Link
                  to="/dashboard"
                  className="text-gray-700 hover:text-blue-600 px-3 py-2 text-sm font-medium transition-colors"
                >
                  控制台
                </Link>
              )}
            </nav>
          </div>

          {/* 钱包连接状态 */}
          <div className="flex items-center">
            {isConnected && address ? (
              <WalletAddress address={address} onDisconnect={disconnect} />
            ) : (
              <Link
                to="/login"
                className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
              >
                连接钱包
              </Link>
            )}
          </div>
        </div>

        {/* 移动端导航 */}
        {isConnected && (
          <nav className="md:hidden pb-3 space-x-4">
            <Link
              to="/"
              className="text-gray-700 hover:text-blue-600 text-sm font-medium transition-colors"
            >
              首页
            </Link>
            <Link
              to="/dashboard"
              className="text-gray-700 hover:text-blue-600 text-sm font-medium transition-colors"
            >
              控制台
            </Link>
          </nav>
        )}
      </div>
    </header>
  );
};

export default Header;
