import { useEffect, useState, useCallback } from 'react'
import AdminLayout from '../../components/admin/AdminLayout'
import { adminRechargeRecordService } from '../../services/adminRechargeRecordService'
import type { AdminRechargeRecordItem } from '../../types/admin'

export default function RechargeRecordManagementPage() {
  const [items, setItems] = useState<AdminRechargeRecordItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filterWalletAddress, setFilterWalletAddress] = useState('')
  const [filterUniliveId, setFilterUniliveId] = useState('')

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminRechargeRecordService.getRechargeRecords({ 
        page, 
        limit, 
        wallet_address: filterWalletAddress || undefined,
        unilive_id: filterUniliveId || undefined
      })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [page, limit, filterWalletAddress, filterUniliveId])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">充值记录</h1>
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
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">From</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">To</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">Token</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">Hash</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{item.user_wallet_address}</td>
                    <td className="px-4 py-3 text-gray-200">{item.unilive_id || '-'}</td>
                    <td className="px-4 py-3 text-gray-300">{item.from_address}</td>
                    <td className="px-4 py-3 text-gray-300">{item.to_address}</td>
                    <td className="px-4 py-3 text-gray-300">{item.token_symbol ?? '-'}</td>
                    <td className="px-4 py-3 text-gray-200">{item.value}</td>
                    <td className="px-4 py-3 text-gray-300">{item.hash}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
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
      </div>
    </AdminLayout>
  )
}
