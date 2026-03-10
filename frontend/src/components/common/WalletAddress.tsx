import React, { useState } from 'react';
import { formatAddress } from '../../utils/formatAddress';

interface WalletAddressProps {
  address: string;
  onDisconnect: () => void;
}

const WalletAddress: React.FC<WalletAddressProps> = ({ address, onDisconnect }) => {
  const [showTooltip, setShowTooltip] = useState(false);

  return (
    <div className="flex items-center gap-3">
      <div className="relative">
        <div
          className="bg-gray-100 px-4 py-2 rounded-lg text-sm font-mono text-gray-700 cursor-pointer hover:bg-gray-200 transition-colors"
          onMouseEnter={() => setShowTooltip(true)}
          onMouseLeave={() => setShowTooltip(false)}
        >
          {formatAddress(address)}
        </div>
        
        {showTooltip && (
          <div className="absolute top-full mt-2 left-1/2 transform -translate-x-1/2 z-50">
            <div className="bg-gray-900 text-white text-xs px-3 py-2 rounded shadow-lg whitespace-nowrap">
              {address}
              <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 border-4 border-transparent border-b-gray-900"></div>
            </div>
          </div>
        )}
      </div>

      <button
        onClick={onDisconnect}
        className="px-4 py-2 text-sm font-medium text-red-600 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-2"
      >
        断开连接
      </button>
    </div>
  );
};

export default WalletAddress;
