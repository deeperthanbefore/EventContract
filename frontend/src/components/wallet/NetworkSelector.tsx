import { useState } from 'react';
import { SUPPORTED_CHAINS } from '../../constants/chains';
import { useWallet } from '../../hooks/useWallet';

export default function NetworkSelector() {
  const { chainId, switchChain } = useWallet();
  const [isOpen, setIsOpen] = useState(false);
  const [isSwitching, setIsSwitching] = useState(false);

  const currentChain = chainId ? SUPPORTED_CHAINS[chainId] : null;

  const handleSwitchChain = async (newChainId: string) => {
    if (newChainId === chainId) {
      setIsOpen(false);
      return;
    }

    setIsSwitching(true);
    try {
      await switchChain(newChainId);
      setIsOpen(false);
    } catch (error) {
      console.error('Failed to switch chain:', error);
    } finally {
      setIsSwitching(false);
    }
  };

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-2 px-4 py-2 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
      >
        {currentChain?.iconUrl ? (
          <img src={currentChain.iconUrl} alt={currentChain.chainName} className="w-6 h-6 rounded-full" />
        ) : (
          <span className="text-xl">🌐</span>
        )}
        <span className="font-medium text-gray-700 hidden md:inline">
          {currentChain?.chainName || 'Unknown'}
        </span>
        <svg
          className={`w-4 h-4 text-gray-500 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <>
          <div
            className="fixed inset-0 z-[85]"
            onClick={() => setIsOpen(false)}
          />
          <div className="absolute left-0 sm:right-0 sm:left-auto mt-2 w-64 bg-white rounded-lg shadow-xl border border-gray-200 z-[90] overflow-hidden">
            <div className="p-3 border-b border-gray-200">
              <h3 className="font-semibold text-gray-900">选择网络</h3>
            </div>
            <div className="max-h-80 overflow-y-auto">
              {Object.values(SUPPORTED_CHAINS).map((chain) => (
                <button
                  key={chain.chainId}
                  onClick={() => handleSwitchChain(chain.chainId)}
                  disabled={isSwitching}
                  className={`w-full flex items-center gap-3 px-4 py-3 hover:bg-gray-50 transition-colors ${
                    chain.chainId === chainId ? 'bg-indigo-50' : ''
                  } ${isSwitching ? 'opacity-50 cursor-not-allowed' : ''}`}
                >
                  <img src={chain.iconUrl} alt={chain.chainName} className="w-8 h-8 rounded-full" />
                  <div className="flex-1 text-left">
                    <div className="font-medium text-gray-900">{chain.chainName}</div>
                    <div className="text-xs text-gray-500">{chain.nativeCurrency.symbol}</div>
                  </div>
                  {chain.chainId === chainId && (
                    <svg className="w-5 h-5 text-indigo-600" fill="currentColor" viewBox="0 0 20 20">
                      <path
                        fillRule="evenodd"
                        d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                        clipRule="evenodd"
                      />
                    </svg>
                  )}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
