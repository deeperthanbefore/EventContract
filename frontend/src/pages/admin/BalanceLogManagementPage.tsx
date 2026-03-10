import React, { useState, useEffect } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminBalanceLogService, type AdminBalanceLogItem } from '../../services/adminBalanceLogService';

const BalanceLogManagementPage: React.FC = () => {
  const [items, setItems] = useState<AdminBalanceLogItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(20);

  // Filters
  const [walletAddress, setWalletAddress] = useState('');
  const [uniliveId, setUniliveId] = useState('');
  const [tokenSymbol, setTokenSymbol] = useState('');
  const [tradeType, setTradeType] = useState<number | undefined>(undefined);
  const [tradeItem, setTradeItem] = useState<number | undefined>(undefined);
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');

  const fetchItems = async (overrideParams: any = {}) => {
    try {
      setLoading(true);
      const response = await adminBalanceLogService.list({
        page,
        limit,
        wallet_address: walletAddress || undefined,
        unilive_id: uniliveId || undefined,
        token_symbol: tokenSymbol || undefined,
        trade_type: tradeType,
        trade_item: tradeItem,
        start_time: startTime || undefined,
        end_time: endTime || undefined,
        ...overrideParams
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      console.error('Failed to fetch balance logs:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchItems();
  }, [page, limit]);

  const handleSearch = () => {
    setPage(1);
    fetchItems();
  };

  const handleReset = () => {
    setWalletAddress('');
    setUniliveId('');
    setTokenSymbol('');
    setTradeType(undefined);
    setTradeItem(undefined);
    setStartTime('');
    setEndTime('');
    
    if (page === 1) {
      fetchItems({
        wallet_address: undefined,
        unilive_id: undefined,
        token_symbol: undefined,
        trade_type: undefined,
        trade_item: undefined,
        start_time: undefined,
        end_time: undefined
      });
    } else {
      setPage(1);
    }
  };

  const tradeTypeMap: { [key: number]: string } = {
    0: '收入',
    1: '支出'
  };

  const tradeItemMap: { [key: number]: string } = {
    0: '充值',
    1: '提现',
    2: '闪兑',
    3: '参与理财',
    4: '理财收益',
    5: '理财本金',
    6: '理财团队奖励',
    7: '理财平级奖励',
    8: '创建订单',
    9: '订单结算',
    10: '购买节点',
    11: '资金划转',
    12: '保险费用',
    13: '购买权限',
    14: '注册赠送',
    15: '保险赔付',
    16: '流水解冻',
    17: '加速释放',
    18: '邀请奖励',
    19: '管理员调节',
    20: '合约团队奖励',
    21: '合约平级奖励'
  };

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const formatAmount6 = (val: string | number | null | undefined) => {
    if (val === null || val === undefined) return '0.000000';
    const num = Number(val);
    if (isNaN(num)) return '0.000000';
    // Use toFixed(10) to expand scientific notation (e.g. 0E-18 -> 0.0000000000)
    // Then truncate to 6 decimal places to match requirement
    const s = num.toFixed(10);
    const parts = s.split('.');
    const int = parts[0];
    const frac = parts[1].slice(0, 6);
    return `${int}.${frac}`;
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-xl font-semibold text-white">余额流水管理</h1>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={walletAddress}
              onChange={(e) => setWalletAddress(e.target.value)}
              placeholder="钱包地址"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-40"
            />
            <input
              type="text"
              value={uniliveId}
              onChange={(e) => setUniliveId(e.target.value)}
              placeholder="UniLive ID"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-32"
            />
            <input
              type="text"
              value={tokenSymbol}
              onChange={(e) => setTokenSymbol(e.target.value)}
              placeholder="代币符号"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-24"
            />
            <select
              value={tradeType === undefined ? '' : tradeType}
              onChange={(e) => setTradeType(e.target.value === '' ? undefined : Number(e.target.value))}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
            >
              <option value="">全部类型</option>
              <option value="0">收入</option>
              <option value="1">支出</option>
            </select>
            <select
              value={tradeItem === undefined ? '' : tradeItem}
              onChange={(e) => setTradeItem(e.target.value === '' ? undefined : Number(e.target.value))}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
            >
              <option value="">全部项目</option>
              {Object.entries(tradeItemMap).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </select>
             <input
              type="datetime-local"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-40"
            />
            <input
              type="datetime-local"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-40"
            />
            <button
              onClick={handleSearch}
              className="px-3 py-2 rounded-md bg-indigo-600 text-white hover:bg-indigo-700"
            >
              查询
            </button>
            <button
              onClick={handleReset}
              className="px-3 py-2 rounded-md bg-gray-600 text-white hover:bg-gray-700"
            >
              重置
            </button>
          </div>
        </div>

        {/* Table */}
        <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-700">
            <thead>
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">钱包地址</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">UniLive ID</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">代币</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 min-w-[80px]">类型</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">项目</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 min-w-[300px]">备注</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">金额</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">变动前</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">变动后</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">时间</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-700">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-6 py-4 text-center text-gray-400">
                    加载中...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-6 py-4 text-center text-gray-400">
                    暂无数据
                  </td>
                </tr>
              ) : (
                items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200 font-mono text-sm">
                        {item.wallet_address}
                    </td>
                    <td className="px-4 py-3 text-gray-200">{item.unilive_id || '-'}</td>
                    <td className="px-4 py-3 text-gray-200">{item.token_symbol}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className={`px-2 py-1 text-xs rounded-full inline-block ${
                        item.trade_type === 0 
                          ? 'bg-green-900/50 text-green-400 border border-green-800' 
                          : 'bg-red-900/50 text-red-400 border border-red-800'
                      }`}>
                        {tradeTypeMap[item.trade_type] || item.trade_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 min-w-[100px] text-gray-200">{tradeItemMap[item.trade_item] || item.trade_item}</td>
                    <td className="px-4 py-3 text-gray-400 text-xs max-w-xs break-all">{item.note || '-'}</td>
                    <td className="px-4 py-3 text-gray-200 font-mono">{formatAmount6(item.value)}</td>
                    <td className="px-4 py-3 text-gray-400 font-mono text-sm">{formatAmount6(item.before_balance)}</td>
                    <td className="px-4 py-3 text-gray-400 font-mono text-sm">{formatAmount6(item.after_balance)}</td>
                    <td className="px-4 py-3 text-gray-400 text-sm">
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          
          {/* Pagination */}
          <div className="flex items-center justify-between p-4">
              <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
              <div className="flex items-center gap-3">
                <label className="text-sm text-gray-400">每页</label>
                <select
                  value={String(limit)}
                  onChange={(e) => {
                    const next = parseInt(e.target.value)
                    setPage(1)
                    setLimit(next)
                  }}
                  className="px-2 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
                >
                  {[10, 20, 50, 100].map(n => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button
                    onClick={() => setPage(1)}
                    disabled={page === 1}
                    className={`px-3 py-2 rounded-md ${page === 1 ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >首页</button>
                  <button
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className={`px-3 py-2 rounded-md ${page === 1 ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >上一页</button>
                  <button
                    onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className={`px-3 py-2 rounded-md ${page === totalPages ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >下一页</button>
                  <button
                    onClick={() => setPage(totalPages)}
                    disabled={page === totalPages}
                    className={`px-3 py-2 rounded-md ${page === totalPages ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >末页</button>
                </div>
              </div>
            </div>
        </div>
      </div>
    </AdminLayout>
  );
};

export default BalanceLogManagementPage;
