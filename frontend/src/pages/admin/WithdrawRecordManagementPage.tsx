import { useEffect, useState, useCallback } from 'react'
import { ethers } from 'ethers'
import AdminLayout from '../../components/admin/AdminLayout'
import { adminWithdrawRecordService } from '../../services/adminWithdrawRecordService'
import { useAdmin } from '../../hooks/useAdmin'
import type { AdminWithdrawRecordItem } from '../../types/admin'

export default function WithdrawRecordManagementPage() {
  const { admin } = useAdmin()
  const formatAuditStatus = (v: number | null | undefined) => {
    if (v === 0) return '申请中'
    if (v === 1) return '通过'
    if (v === 2) return '未通过'
    return '-'
  }
  const [items, setItems] = useState<AdminWithdrawRecordItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filterWalletAddress, setFilterWalletAddress] = useState('')
  const [filterUniliveId, setFilterUniliveId] = useState('')
  const [filterAuditStatus, setFilterAuditStatus] = useState<string>('')
  const [filterTokenSymbol, setFilterTokenSymbol] = useState<string>('')

  // 审核相关状态
  const [showAuditModal, setShowAuditModal] = useState(false)
  const [currentAuditItem, setCurrentAuditItem] = useState<AdminWithdrawRecordItem | null>(null)
  const [auditStatus, setAuditStatus] = useState<number>(1)
  const [rejectReason, setRejectReason] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  // 合约信息
  const [contractAddress, setContractAddress] = useState<string>('')
  const [contractAbi, setContractAbi] = useState<unknown[]>([])

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminWithdrawRecordService.getWithdrawRecords({
        page,
        limit,
        wallet_address: filterWalletAddress || undefined,
        unilive_id: filterUniliveId || undefined,
        audit_status: filterAuditStatus !== '' ? parseInt(filterAuditStatus) : undefined,
        token_symbol: filterTokenSymbol || undefined,
      })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [page, limit, filterWalletAddress, filterUniliveId, filterAuditStatus, filterTokenSymbol])

  // 页面加载时获取合约信息
  useEffect(() => {
    const loadContractInfo = async () => {
      try {
        const info = await adminWithdrawRecordService.getWithdrawContractInfo()
        setContractAddress(info.contract_address)
        setContractAbi(info.abi)
      } catch (e: unknown) {
        console.error('获取合约信息失败:', e)
      }
    }
    loadContractInfo()
  }, [])

  useEffect(() => { load() }, [load])

  const openAuditModal = (item: AdminWithdrawRecordItem) => {
    setCurrentAuditItem(item)
    setAuditStatus(1)
    setRejectReason('')
    setShowAuditModal(true)
  }

  const closeAuditModal = () => {
    setShowAuditModal(false)
    setCurrentAuditItem(null)
  }

  const submitAudit = async () => {
    if (!currentAuditItem) return
    if (auditStatus === 2 && !rejectReason.trim()) {
      alert('请输入拒绝原因')
      return
    }

    setIsSubmitting(true)
    let txHash: string | undefined
    try {

      // 审核通过：需要调用合约转币（使用管理员登录时的钱包）
      if (auditStatus === 1) {
        if (!window.ethereum) {
          alert('未检测到钱包，请安装 MetaMask')
          setIsSubmitting(false)
          return
        }
        if (!contractAddress || contractAbi.length === 0) {
          alert('合约信息未加载，请刷新页面重试')
          setIsSubmitting(false)
          return
        }

        const provider = new ethers.BrowserProvider(window.ethereum)
        const signer = await provider.getSigner()
        const signerAddress = await signer.getAddress()

        // 验证当前钱包是否与登录管理员一致
        if (admin?.wallet_address && signerAddress.toLowerCase() !== admin.wallet_address.toLowerCase()) {
          alert(`当前钱包 (${signerAddress}) 与登录管理员钱包不一致，请切换到 ${admin.wallet_address}`)
          setIsSubmitting(false)
          return
        }

        const contract = new ethers.Contract(contractAddress, contractAbi as ethers.InterfaceAbi, signer)

        // amount → wei (×10^18)
        const amountWei = ethers.parseUnits(currentAuditItem.value, 18)
        const toAddress = currentAuditItem.address
        const orderId = currentAuditItem.id

        // 根据币种调用对应的合约方法
        const tokenSymbol = currentAuditItem.token_symbol || 'USDT'
        const methodName = tokenSymbol === 'TAKER' ? 'withdrawTaker' : 'withdrawUsdt'

        const tx = await contract[methodName](toAddress, amountWei, orderId)
        txHash = tx.hash
      }

      await adminWithdrawRecordService.auditWithdrawRecord({
        id: currentAuditItem.id,
        audit_status: auditStatus,
        reject_reason: auditStatus === 2 ? rejectReason : undefined,
        tx_hash: txHash,
      })
      closeAuditModal()
      load() // 刷新列表
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '审核失败'
      if (txHash) {
        // 合约交易已上链但后端更新失败，提示管理员 tx_hash 并重试
        alert(`链上交易已发送 (tx: ${txHash})，但后端更新失败: ${msg}\n\n请勿重复审核，点击确定将自动重试。`)
        try {
          await adminWithdrawRecordService.auditWithdrawRecord({
            id: currentAuditItem.id,
            audit_status: 1,
            tx_hash: txHash,
          })
          closeAuditModal()
          load()
          return
        } catch {
          alert(`重试仍然失败，请记录此交易哈希并联系开发处理:\n${txHash}`)
        }
      } else {
        alert(msg)
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">提现记录</h1>
          <div className="flex items-center gap-2">
            <input
              value={filterWalletAddress}
              onChange={(e) => setFilterWalletAddress(e.target.value)}
              placeholder="钱包地址"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-72"
            />
            <input
              value={filterUniliveId}
              onChange={(e) => setFilterUniliveId(e.target.value)}
              placeholder="UniLive ID"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-40"
            />
            <select
              value={filterTokenSymbol}
              onChange={(e) => setFilterTokenSymbol(e.target.value)}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
            >
              <option value="">全部币种</option>
              <option value="USDT">USDT</option>
              <option value="TAKER">TAKER</option>
            </select>
            <select
              value={filterAuditStatus}
              onChange={(e) => setFilterAuditStatus(e.target.value)}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
            >
              <option value="">全部状态</option>
              <option value="0">申请中</option>
              <option value="1">通过</option>
              <option value="2">未通过</option>
            </select>
            <button
              onClick={() => { setPage(1); load() }}
              className="px-3 py-2 rounded-md bg-indigo-600 text-white"
            >查询</button>
          </div>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">钱包地址</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">UniLive ID</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">币种</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">手续费</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">实际到账</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">审核状态</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">失败原因</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">到账时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{item.user_wallet_address || '-'}</td>
                    <td className="px-4 py-3 text-gray-200">{item.unilive_id || '-'}</td>
                    <td className="px-4 py-3 text-gray-200">{item.token_symbol || 'USDT'}</td>
                    <td className="px-4 py-3 text-gray-200">{item.value}</td>
                    <td className="px-4 py-3 text-gray-200">{item.poundage}</td>
                    <td className="px-4 py-3 text-gray-200">{item.actual_value}</td>
                    <td className="px-4 py-3 text-gray-300">{formatAuditStatus(item.audit_status ?? null)}</td>
                    <td className="px-4 py-3 text-gray-300">{item.failed_reason ?? '-'}</td>
                    <td className="px-4 py-3 text-gray-400">{item.arrived_time ? new Date(item.arrived_time).toLocaleString() : '-'}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3 text-gray-200">
                      {item.audit_status === 0 && (
                        <button
                          onClick={() => openAuditModal(item)}
                          className="text-indigo-400 hover:text-indigo-300"
                        >
                          审核
                        </button>
                      )}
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
        )}

        {/* 审核模态框 */}
        {showAuditModal && currentAuditItem && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
            <div className="bg-gray-800 rounded-lg p-6 w-96 border border-gray-700 shadow-xl">
              <h3 className="text-lg font-medium text-white mb-4">审核提现</h3>
              <div className="space-y-4">
                <div className="text-gray-300 text-sm">
                  <p className="break-all">钱包地址: {currentAuditItem.user_wallet_address}</p>
                  <p>申请金额: {currentAuditItem.value}</p>
                  <p>实际到账: {currentAuditItem.actual_value}</p>
                </div>

                <div className="flex gap-6 mt-2">
                  <label className="flex items-center text-white cursor-pointer">
                    <input
                      type="radio"
                      checked={auditStatus === 1}
                      onChange={() => setAuditStatus(1)}
                      className="mr-2"
                    />
                    通过
                  </label>
                  <label className="flex items-center text-white cursor-pointer">
                    <input
                      type="radio"
                      checked={auditStatus === 2}
                      onChange={() => setAuditStatus(2)}
                      className="mr-2"
                    />
                    拒绝
                  </label>
                </div>

                {auditStatus === 2 && (
                  <div>
                    <textarea
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder="请输入拒绝原因"
                      className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm focus:outline-none focus:border-indigo-500"
                      rows={3}
                    />
                  </div>
                )}

                <div className="flex justify-end gap-3 mt-6">
                  <button
                    onClick={closeAuditModal}
                    className="px-4 py-2 rounded bg-gray-700 text-white text-sm hover:bg-gray-600"
                    disabled={isSubmitting}
                  >
                    取消
                  </button>
                  <button
                    onClick={submitAudit}
                    className="px-4 py-2 rounded bg-indigo-600 text-white text-sm hover:bg-indigo-500 disabled:opacity-50"
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? (auditStatus === 1 ? '链上交易中...' : '提交中...') : '确定'}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  )
}
