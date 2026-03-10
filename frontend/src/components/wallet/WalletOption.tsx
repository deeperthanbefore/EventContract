import React from 'react';
import type { WalletType } from '../../types/wallet';

interface WalletOptionProps {
  walletType: WalletType;
  icon: string;
  name: string;
  onClick: () => void;
  disabled: boolean;
  isInstalled: boolean;
}

const WalletOption: React.FC<WalletOptionProps> = ({
  icon,
  name,
  onClick,
  disabled,
  isInstalled,
}) => {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`
        w-full flex items-center gap-4 p-6 rounded-xl border-2 
        transition-all duration-200
        ${disabled 
          ? 'opacity-50 cursor-not-allowed bg-gray-50 border-gray-200' 
          : 'hover:border-blue-500 hover:bg-blue-50 border-gray-300 bg-white cursor-pointer'
        }
        focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2
      `}
      aria-label={`使用 ${name} 连接`}
      aria-disabled={disabled}
    >
      <div className="flex-shrink-0 w-12 h-12 flex items-center justify-center">
        <img 
          src={icon} 
          alt={`${name} logo`} 
          className="w-full h-full object-contain"
        />
      </div>
      
      <div className="flex-1 text-left">
        <h3 className="text-lg font-semibold text-gray-900">{name}</h3>
        {!isInstalled && (
          <p className="text-sm text-red-600 mt-1">未安装</p>
        )}
      </div>
      
      {!disabled && (
        <div className="flex-shrink-0">
          <svg 
            className="w-6 h-6 text-gray-400" 
            fill="none" 
            stroke="currentColor" 
            viewBox="0 0 24 24"
          >
            <path 
              strokeLinecap="round" 
              strokeLinejoin="round" 
              strokeWidth={2} 
              d="M9 5l7 7-7 7" 
            />
          </svg>
        </div>
      )}
    </button>
  );
};

export default WalletOption;
