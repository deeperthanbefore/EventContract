import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminUserService } from '../../services/adminUserService';
import type { AdminUserItem, AdminUserBalanceItem } from '../../types/admin';
import ContractOrderTable from '../../components/admin/ContractOrderTable';
import UserInsuranceLogTable from '../../components/admin/UserInsuranceLogTable';

export default function UserManagementPage() {
  const [items, setItems] = useState<AdminUserItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showBalancesModal, setShowBalancesModal] = useState(false);
  const [balances, setBalances] = useState<AdminUserBalanceItem[]>([]);
  const [balancesUser, setBalancesUser] = useState<AdminUserItem | null>(null);
  const [balancesError, setBalancesError] = useState<string | null>(null);
  const [filterWallet, setFilterWallet] = useState('');
  const [filterUniliveId, setFilterUniliveId] = useState('');
  const [filterReferrerWallet, setFilterReferrerWallet] = useState('');
  const [filterLevelType, setFilterLevelType] = useState<number | undefined>(undefined);
  const [filterInsuranceSwitch, setFilterInsuranceSwitch] = useState<number | undefined>(undefined);

  const [showContractModal, setShowContractModal] = useState(false);
  const [contractUser, setContractUser] = useState<AdminUserItem | null>(null);

  const [showInsuranceLogModal, setShowInsuranceLogModal] = useState(false);
  const [insuranceLogUser, setInsuranceLogUser] = useState<AdminUserItem | null>(null);

  const [showAdjustBalanceModal, setShowAdjustBalanceModal] = useState(false);
  const [adjustBalanceUser, setAdjustBalanceUser] = useState<AdminUserItem | null>(null);
  const [adjustTokenSymbol, setAdjustTokenSymbol] = useState('USDT');
  const [adjustAmount, setAdjustAmount] = useState('');
  const [adjustRemark, setAdjustRemark] = useState('');
  const [adjustError, setAdjustError] = useState<string | null>(null);
  const [adjustSuccess, setAdjustSuccess] = useState<string | null>(null);
  const [isAdjusting, setIsAdjusting] = useState(false);

  const [showDepositModal, setShowDepositModal] = useState(false);
  const [depositUser, setDepositUser] = useState<AdminUserItem | null>(null);
  const [depositTokenSymbol, setDepositTokenSymbol] = useState('USDT');
  const [depositAmount, setDepositAmount] = useState('');
  const [depositTxHash, setDepositTxHash] = useState('');
  const [depositRemark, setDepositRemark] = useState('');
  const [depositError, setDepositError] = useState<string | null>(null);
  const [depositSuccess, setDepositSuccess] = useState<string | null>(null);
  const [isDepositing, setIsDepositing] = useState(false);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await adminUserService.getUsers({
        page,
        limit,
        wallet_address: filterWallet.trim() || undefined,
        unilive_id: filterUniliveId.trim() || undefined,
        referrer_wallet_address: filterReferrerWallet.trim() || undefined,
        user_level_type: filterLevelType,
        insurance_switch: filterInsuranceSwitch,
      });
      setItems(resp.items);
      setTotal(resp.total);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [page, limit, filterWallet, filterUniliveId, filterReferrerWallet, filterLevelType, filterInsuranceSwitch]);

  useEffect(() => { load(); }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const shorten = (addr: string | null) => {
    if (!addr) return '-';
    const a = addr.trim();
    if (a.length <= 14) return a;
    return `${a.slice(0, 8)}...${a.slice(-6)}`;
  };

  const formatLevelType = (t: number) => (t === 1 ? '手动' : '自动');

  const formatAmount6 = (val: string | null) => {
    if (!val) return '0.000000';
    const s = String(val);
    const parts = s.split('.');
    const int = parts[0] || '0';
    const fracRaw = parts[1] || '';
    const frac = (fracRaw + '000000').slice(0, 6);
    return `${int}.${frac}`;
  };

  const openBalances = async (item: AdminUserItem) => {
    setBalancesUser(item);
    setBalancesError(null);
    try {
      const list = await adminUserService.getUserBalances(item.id);
      setBalances(list);
      setShowBalancesModal(true);
    } catch (e: unknown) {
      setBalancesError(e instanceof Error ? e.message : '查询失败');
      setShowBalancesModal(true);
    }
  };

  const openContractOrders = (item: AdminUserItem) => {
    setContractUser(item);
    setShowContractModal(true);
  };

  const openInsuranceLogs = (item: AdminUserItem) => {
    setInsuranceLogUser(item);
    setShowInsuranceLogModal(true);
  };

  const openAdjustBalance = (item: AdminUserItem) => {
    setAdjustBalanceUser(item);
    setAdjustTokenSymbol('USDT');
    setAdjustAmount('');
    setAdjustRemark('');
    setAdjustError(null);
    setAdjustSuccess(null);
    setIsAdjusting(false);
    setShowAdjustBalanceModal(true);
  };

  const openDepositModal = (item: AdminUserItem) => {
    setDepositUser(item);
    setDepositTokenSymbol('USDT');
    setDepositAmount('');
    setDepositTxHash('');
    setDepositRemark('');
    setDepositError(null);
    setDepositSuccess(null);
    setIsDepositing(false);
    setShowDepositModal(true);
  };

  const handleAdjustBalanceSubmit = async () => {
    if (!adjustBalanceUser || isAdjusting) return;
    setAdjustError(null);
    setAdjustSuccess(null);
    
    if (!adjustAmount || isNaN(Number(adjustAmount)) || Number(adjustAmount) === 0) {
      setAdjustError('请输入有效的变更金额');
      return;
    }

    setIsAdjusting(true);
    try {
      await adminUserService.adjustUserBalance(adjustBalanceUser.id, {
        token_symbol: adjustTokenSymbol,
        amount: adjustAmount,
        remark: adjustRemark.trim() || undefined
      });
      setAdjustSuccess('余额调节成功');
      setTimeout(() => {
        setShowAdjustBalanceModal(false);
        setIsAdjusting(false);
      }, 1500);
    } catch (e: unknown) {
      setAdjustError(e instanceof Error ? e.message : '操作失败');
      setIsAdjusting(false);
    }
  };

  const handleDepositSubmit = async () => {
    if (!depositUser || isDepositing) return;
    setDepositError(null);
    setDepositSuccess(null);
    
    if (!depositAmount || isNaN(Number(depositAmount)) || Number(depositAmount) <= 0) {
      setDepositError('请输入有效的正数金额');
      return;
    }
    if (!depositTxHash.trim()) {
      setDepositError('请输入交易哈希');
      return;
    }

    setIsDepositing(true);
    try {
      await adminUserService.depositUserBalance(depositUser.id, {
        token_symbol: depositTokenSymbol,
        amount: depositAmount,
        tx_hash: depositTxHash,
        remark: depositRemark.trim() || undefined
      });
      setDepositSuccess('充值成功');
      setTimeout(() => {
        setShowDepositModal(false);
        setIsDepositing(false);
      }, 1500);
    } catch (e: unknown) {
      setDepositError(e instanceof Error ? e.message : '操作失败');
      setIsDepositing(false);
    }
  };


  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">用户管理</h1>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700">
            <div className="p-4 border-b border-gray-700 space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">钱包地址</label>
                  <input
                    value={filterWallet}
                    onChange={(e) => { setFilterWallet(e.target.value); setPage(1); }}
                    placeholder="支持模糊查询"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">UniLive ID</label>
                  <input
                    value={filterUniliveId}
                    onChange={(e) => { setFilterUniliveId(e.target.value); setPage(1); }}
                    placeholder="精准查询"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">推荐人钱包</label>
                  <input
                    value={filterReferrerWallet}
                    onChange={(e) => { setFilterReferrerWallet(e.target.value); setPage(1); }}
                    placeholder="支持模糊查询"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">等级类型</label>
                  <select
                    value={filterLevelType === undefined ? '' : String(filterLevelType)}
                    onChange={(e) => { const v = e.target.value; setFilterLevelType(v === '' ? undefined : parseInt(v)); setPage(1); }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="">全部</option>
                    <option value={0}>自动</option>
                    <option value={1}>手动</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">保险开关</label>
                  <select
                    value={filterInsuranceSwitch === undefined ? '' : String(filterInsuranceSwitch)}
                    onChange={(e) => { const v = e.target.value; setFilterInsuranceSwitch(v === '' ? undefined : parseInt(v)); setPage(1); }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="">全部</option>
                    <option value={0}>关闭</option>
                    <option value={1}>开启</option>
                  </select>
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => { setPage(1); load(); }}
                  className="px-4 py-2 rounded-md bg-indigo-600 text-white"
                >查询</button>
                <button
                  onClick={() => { setFilterWallet(''); setFilterReferrerWallet(''); setFilterLevelType(undefined); setFilterInsuranceSwitch(undefined); setPage(1); }}
                  className="px-4 py-2 rounded-md bg-gray-700 text-gray-200"
                >重置</button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-700">
                <thead>
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">钱包地址</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">UniLive ID</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">等级</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">等级类型</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">推荐人钱包</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">推荐码</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">保险钱包余额</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">保险开关</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-700">
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-4 py-3 text-gray-200">{item.wallet_address}</td>
                      <td className="px-4 py-3 text-gray-200">{item.unilive_id || '-'}</td>
                      <td className="px-4 py-3 text-gray-300">{item.user_level}</td>
                      <td className="px-4 py-3 text-gray-300">{formatLevelType(item.user_level_type)}</td>
                      <td className="px-4 py-3 text-gray-300">{item.referrer_wallet_address || '-'}</td>
                      <td className="px-4 py-3 text-gray-300">{item.referrer_code || '-'}</td>
                      <td className="px-4 py-3 text-gray-300">{formatAmount6(item.insurance_balance)}</td>
                      <td className="px-4 py-3 text-gray-300">{item.insurance_switch ? '开启' : '关闭'}</td>
                      <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
                      <td className="px-4 py-3 flex items-center gap-2">
                        <button onClick={() => openBalances(item)} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 hover:bg-gray-600">余额</button>
                        <button onClick={() => openDepositModal(item)} className="px-3 py-2 rounded-md bg-green-700 text-gray-200 hover:bg-green-600">充值</button>
                        <button onClick={() => openAdjustBalance(item)} className="px-3 py-2 rounded-md bg-indigo-700 text-gray-200 hover:bg-indigo-600">余额管理</button>
                        <button onClick={() => openContractOrders(item)} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 hover:bg-gray-600">订单</button>
                        <button onClick={() => openInsuranceLogs(item)} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 hover:bg-gray-600">保险流水</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between p-4">
              <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
              <div className="flex items-center gap-3">
                <label className="text-sm text-gray-400">每页</label>
                <select
                  value={limit}
                  onChange={(e) => { setLimit(parseInt(e.target.value || '10')); setPage(1); }}
                  className="px-2 py-1 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                >
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                  <option value={100}>100</option>
                </select>
                <div className="flex items-center gap-2 ml-2">
                  <button onClick={() => setPage(1)} disabled={page === 1} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">首页</button>
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">上一页</button>
                  <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">下一页</button>
                  <button onClick={() => setPage(totalPages)} disabled={page === totalPages} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">末页</button>
                </div>
              </div>
            </div>
          </div>
        )}

        {showBalancesModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">余额明细</h2>
                <button onClick={() => setShowBalancesModal(false)} className="px-3 py-1 rounded-md bg-gray-700 text-gray-200">关闭</button>
              </div>
              {balancesUser && (
                <div className="text-sm text-gray-400">{shorten(balancesUser.wallet_address)}</div>
              )}
              {balancesError && <div className="text-red-400 text-sm">{balancesError}</div>}
              {!balancesError && (
                <div className="bg-gray-800 rounded-lg border border-gray-700">
                  <table className="min-w-full divide-y divide-gray-700">
                    <thead>
                      <tr>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">链ID</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">符号</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">余额</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">冻结</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">可用</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-700">
                      {balances.map((b, idx) => (
                        <tr key={idx}>
                          <td className="px-4 py-3 text-gray-300">{b.chain_id}</td>
                          <td className="px-4 py-3 text-gray-300">{b.token_symbol}</td>
                          <td className="px-4 py-3 text-gray-300">{formatAmount6(b.balance)}</td>
                          <td className="px-4 py-3 text-gray-300">{formatAmount6(b.frozen_balance)}</td>
                          <td className="px-4 py-3 text-gray-300">{formatAmount6(b.available_balance)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {showContractModal && contractUser && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-6xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">合约订单 - {contractUser.wallet_address}</h2>
                <button onClick={() => setShowContractModal(false)} className="px-3 py-1 rounded-md bg-gray-700 text-gray-200">关闭</button>
              </div>
              <ContractOrderTable fixedWalletAddress={contractUser.wallet_address} />
            </div>
          </div>
        )}

        {showInsuranceLogModal && insuranceLogUser && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-5xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">保险流水 - {insuranceLogUser.wallet_address}</h2>
                <button onClick={() => setShowInsuranceLogModal(false)} className="px-3 py-1 rounded-md bg-gray-700 text-gray-200">关闭</button>
              </div>
              <UserInsuranceLogTable userId={insuranceLogUser.id} />
            </div>
          </div>
        )}

        {showAdjustBalanceModal && adjustBalanceUser && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-md p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">余额管理 - {shorten(adjustBalanceUser.wallet_address)}</h2>
                <button onClick={() => setShowAdjustBalanceModal(false)} className="px-3 py-1 rounded-md bg-gray-700 text-gray-200">关闭</button>
              </div>

              {adjustError && <div className="p-3 rounded bg-red-900/30 text-red-400 text-sm">{adjustError}</div>}
              {adjustSuccess && <div className="p-3 rounded bg-green-900/30 text-green-400 text-sm">{adjustSuccess}</div>}

              <div className="space-y-3">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">Token Symbol</label>
                  <select
                    value={adjustTokenSymbol}
                    onChange={(e) => setAdjustTokenSymbol(e.target.value)}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="USDT">USDT</option>
                    <option value="TAKER">TAKER</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">变更金额 (正数增加，负数减少)</label>
                  <input
                    type="text"
                    value={adjustAmount}
                    onChange={(e) => setAdjustAmount(e.target.value)}
                    placeholder="例如: 100 或 -50"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">备注</label>
                  <textarea
                    value={adjustRemark}
                    onChange={(e) => setAdjustRemark(e.target.value)}
                    placeholder="请输入备注信息"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                    rows={3}
                  />
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  onClick={() => setShowAdjustBalanceModal(false)}
                  className="px-4 py-2 rounded-md bg-gray-700 text-gray-200 hover:bg-gray-600"
                >取消</button>
                <button
                  onClick={handleAdjustBalanceSubmit}
                  disabled={isAdjusting}
                  className={`px-4 py-2 rounded-md bg-indigo-600 text-white hover:bg-indigo-500 ${isAdjusting ? 'opacity-50 cursor-not-allowed' : ''}`}
                >
                  {isAdjusting ? '提交中...' : '确认调整'}
                </button>
              </div>
            </div>
          </div>
        )}

        {showDepositModal && depositUser && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-md p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">用户充值 - {shorten(depositUser.wallet_address)}</h2>
                <button onClick={() => setShowDepositModal(false)} className="px-3 py-1 rounded-md bg-gray-700 text-gray-200">关闭</button>
              </div>

              {depositError && <div className="p-3 rounded bg-red-900/30 text-red-400 text-sm">{depositError}</div>}
              {depositSuccess && <div className="p-3 rounded bg-green-900/30 text-green-400 text-sm">{depositSuccess}</div>}

              <div className="space-y-3">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">Token Symbol</label>
                  <select
                    value={depositTokenSymbol}
                    onChange={(e) => setDepositTokenSymbol(e.target.value)}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="USDT">USDT</option>
                    <option value="TAKER">TAKER</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">充值金额 (必须为正数)</label>
                  <input
                    type="text"
                    value={depositAmount}
                    onChange={(e) => setDepositAmount(e.target.value)}
                    placeholder="例如: 100"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">交易哈希 (Hash)</label>
                  <input
                    type="text"
                    value={depositTxHash}
                    onChange={(e) => setDepositTxHash(e.target.value)}
                    placeholder="0x..."
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">备注</label>
                  <textarea
                    value={depositRemark}
                    onChange={(e) => setDepositRemark(e.target.value)}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                    rows={3}
                  />
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button
                  onClick={handleDepositSubmit}
                  disabled={isDepositing}
                  className="px-4 py-2 rounded-md bg-green-600 text-white disabled:opacity-50"
                >
                  {isDepositing ? '提交中...' : '确认充值'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}
