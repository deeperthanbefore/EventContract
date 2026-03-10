import React, { useState, useEffect } from 'react';
import type { WalletType } from '../../types/wallet';
import { WALLET_CONFIG } from '../../constants/wallets';
import { walletService } from '../../services/walletService';
import WalletOption from './WalletOption';

interface WalletSelectorProps {
  onSelect: (walletType: WalletType) => void;
  isConnecting: boolean;
}

const WalletSelector: React.FC<WalletSelectorProps> = ({
  onSelect,
  isConnecting,
}) => {
  const [installedWallets, setInstalledWallets] = useState<{
    [key in WalletType]: boolean;
  }>({
    'metamask': false,
    'tokenpocket': false,
  });

  // 检测已安装的钱包
  useEffect(() => {
    const checkInstalledWallets = () => {
      setInstalledWallets({
        'metamask': walletService.isMetamaskInstalled(),
        'tokenpocket': walletService.isTokenPocketInstalled(),
      });
    };

    checkInstalledWallets();
    
    // 监听 window.ethereum 的变化（某些钱包可能延迟注入）
    const timer = setTimeout(checkInstalledWallets, 1000);
    
    return () => clearTimeout(timer);
  }, []);

  const handleWalletClick = (walletType: WalletType) => {
    const isInstalled = installedWallets[walletType];
    
    if (!isInstalled) {
      // 如果钱包未安装，打开下载页面
      const downloadUrl = WALLET_CONFIG[walletType].downloadUrl;
      window.open(downloadUrl, '_blank', 'noopener,noreferrer');
      return;
    }

    // 如果钱包已安装，触发连接
    onSelect(walletType);
  };

  return (
    <div className="w-full max-w-md mx-auto space-y-4">
      <div className="text-center mb-6">
        <h2 className="text-2xl font-bold text-gray-900 mb-2">
          连接钱包
        </h2>
        <p className="text-gray-600">
          选择您的钱包以连接到 instantContract
        </p>
      </div>

      <div className="space-y-3">
        {(['metamask', 'tokenpocket'] as WalletType[]).map((walletType) => {
          const config = WALLET_CONFIG[walletType];
          const isInstalled = installedWallets[walletType];
          
          return (
            <WalletOption
              key={walletType}
              walletType={walletType}
              icon={config.icon}
              name={config.name}
              onClick={() => handleWalletClick(walletType)}
              disabled={isConnecting}
              isInstalled={isInstalled}
            />
          );
        })}
      </div>

      {!installedWallets['metamask'] && 
       !installedWallets['tokenpocket'] && (
        <div className="mt-6 p-4 bg-yellow-50 border border-yellow-200 rounded-lg">
          <div className="flex items-start gap-3">
            <svg 
              className="w-5 h-5 text-yellow-600 flex-shrink-0 mt-0.5" 
              fill="currentColor" 
              viewBox="0 0 20 20"
            >
              <path 
                fillRule="evenodd" 
                d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" 
                clipRule="evenodd" 
              />
            </svg>
            <div className="flex-1">
              <h3 className="text-sm font-medium text-yellow-800 mb-1">
                未检测到钱包
              </h3>
              <p className="text-sm text-yellow-700">
                请先安装 MetaMask 或 TokenPocket 钱包扩展程序。点击上方选项可跳转到下载页面。
              </p>
            </div>
          </div>
        </div>
      )}

      {isConnecting && (
        <div className="mt-4 flex items-center justify-center gap-2 text-blue-600">
          <svg 
            className="animate-spin h-5 w-5" 
            xmlns="http://www.w3.org/2000/svg" 
            fill="none" 
            viewBox="0 0 24 24"
          >
            <circle 
              className="opacity-25" 
              cx="12" 
              cy="12" 
              r="10" 
              stroke="currentColor" 
              strokeWidth="4"
            />
            <path 
              className="opacity-75" 
              fill="currentColor" 
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
            />
          </svg>
          <span className="text-sm font-medium">正在连接...</span>
        </div>
      )}
    </div>
  );
};

export default WalletSelector;
