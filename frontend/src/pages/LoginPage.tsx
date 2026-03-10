import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import WalletSelector from '../components/wallet/WalletSelector';
import ErrorMessage from '../components/common/ErrorMessage';
import { useWallet } from '../hooks/useWallet';

export default function LoginPage() {
  const navigate = useNavigate();
  const { isConnected, error, clearError, connect } = useWallet();

  // 如果已连接，重定向到主页
  useEffect(() => {
    if (isConnected) {
      navigate('/');
    }
  }, [isConnected, navigate]);

  const handleWalletSelect = async (walletType: 'metamask' | 'tokenpocket') => {
    await connect(walletType);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        {/* Header */}
        <div className="text-center mb-8">
          <h1 className="text-3xl md:text-4xl font-bold text-gray-900 mb-2">
            连接钱包
          </h1>
          <p className="text-gray-600 text-base md:text-lg">
            选择您的钱包以登录 instantContract
          </p>
        </div>

        {/* Wallet Selector Card */}
        <div className="bg-white rounded-lg shadow-xl p-6 md:p-8">
          <WalletSelector onSelect={handleWalletSelect} isConnecting={false} />
        </div>

        {/* Error Message */}
        {error && (
          <div className="mt-6">
            <ErrorMessage
              message={error}
              onRetry={() => clearError()}
              onClose={clearError}
            />
          </div>
        )}

        {/* Back to Home */}
        <div className="text-center mt-8">
          <button
            onClick={() => navigate('/')}
            className="text-gray-600 hover:text-gray-900 transition-colors text-sm md:text-base"
          >
            ← 返回主页
          </button>
        </div>
      </div>
    </div>
  );
}
