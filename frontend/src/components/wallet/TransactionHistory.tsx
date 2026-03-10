import { useState, useEffect } from 'react';
import { useWallet } from '../../hooks/useWallet';
import { getChainInfo } from '../../constants/chains';

interface Transaction {
  hash: string;
  from: string;
  to: string;
  value: string;
  timestamp: number;
  status: 'success' | 'pending' | 'failed';
}

export default function TransactionHistory() {
  const { address, chainId } = useWallet();
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const chainInfo = chainId ? getChainInfo(chainId) : null;

  useEffect(() => {
    // 这里应该调用实际的 API 获取交易历史
    // 目前使用模拟数据
    if (address) {
      setIsLoading(true);
      setTimeout(() => {
        setTransactions([
          {
            hash: '0x1234...5678',
            from: address,
            to: '0xabcd...efgh',
            value: '0.1',
            timestamp: Date.now() - 3600000,
            status: 'success',
          },
          {
            hash: '0x8765...4321',
            from: '0xijkl...mnop',
            to: address,
            value: '0.5',
            timestamp: Date.now() - 7200000,
            status: 'success',
          },
        ]);
        setIsLoading(false);
      }, 1000);
    }
  }, [address]);

  const formatTime = (timestamp: number) => {
    const diff = Date.now() - timestamp;
    const hours = Math.floor(diff / 3600000);
    if (hours < 1) return '不到 1 小时前';
    if (hours < 24) return `${hours} 小时前`;
    return `${Math.floor(hours / 24)} 天前`;
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'success': return 'text-green-600 bg-green-50';
      case 'pending': return 'text-yellow-600 bg-yellow-50';
      case 'failed': return 'text-red-600 bg-red-50';
      default: return 'text-gray-600 bg-gray-50';
    }
  };

  const getStatusText = (status: string) => {
    switch (status) {
      case 'success': return '成功';
      case 'pending': return '待确认';
      case 'failed': return '失败';
      default: return '未知';
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-gray-100 rounded-lg p-4 h-20" />
        ))}
      </div>
    );
  }

  if (transactions.length === 0) {
    return (
      <div className="text-center py-12">
        <svg className="w-16 h-16 text-gray-300 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
        </svg>
        <p className="text-gray-500">暂无交易记录</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {transactions.map((tx) => (
        <div
          key={tx.hash}
          className="bg-white border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow"
        >
          <div className="flex items-start justify-between mb-2">
            <div className="flex items-center gap-2">
              <div className={`px-2 py-1 rounded text-xs font-medium ${getStatusColor(tx.status)}`}>
                {getStatusText(tx.status)}
              </div>
              <span className="text-xs text-gray-500">{formatTime(tx.timestamp)}</span>
            </div>
            <a
              href={`${chainInfo?.blockExplorerUrls[0]}/tx/${tx.hash}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-indigo-600 hover:text-indigo-700"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
              </svg>
            </a>
          </div>
          <div className="flex items-center justify-between text-sm">
            <div className="flex items-center gap-2">
              <span className="text-gray-500">从</span>
              <span className="font-mono text-gray-900">{tx.from.slice(0, 6)}...{tx.from.slice(-4)}</span>
              <span className="text-gray-500">到</span>
              <span className="font-mono text-gray-900">{tx.to.slice(0, 6)}...{tx.to.slice(-4)}</span>
            </div>
            <div className="font-semibold text-gray-900">
              {tx.value} {chainInfo?.nativeCurrency.symbol}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
