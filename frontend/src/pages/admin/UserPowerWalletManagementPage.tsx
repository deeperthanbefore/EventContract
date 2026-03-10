import { useState, useEffect, useCallback, type ChangeEvent } from 'react'
import AdminLayout from '../../components/admin/AdminLayout'
import { adminUserPowerWalletService } from '../../services/adminUserPowerWalletService'
import type { AdminUserPowerWalletItem } from '../../types/admin'

export default function UserPowerWalletManagementPage() {
  const [items, setItems] = useState<AdminUserPowerWalletItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filterWallet, setFilterWallet] = useState('')
  const [filterUniliveId, setFilterUniliveId] = useState('')
  const [filterStart, setFilterStart] = useState<string>('')
  const [filterEnd, setFilterEnd] = useState<string>('')

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminUserPowerWalletService.getUserPowerWallets({
        page,
        limit,
        wallet_address: filterWallet || undefined,
        unilive_id: filterUniliveId || undefined,
        created_at_start: filterStart || undefined,
        created_at_end: filterEnd || undefined,
      })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [page, limit, filterWallet, filterUniliveId, filterStart, filterEnd])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-white">用户算力</h1>
          <p className="text-sm text-gray-400 mt-1">显示用户算力钱包的当前状态</p>
        </div>

        <div className="bg-gray-800 rounded-xl border border-gray-700 p-4 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <div>
              <label className="block text-sm text-gray-400 mb-1">钱包地址</label>
              <input
                value={filterWallet}
                onChange={(e) => { setFilterWallet(e.target.value); setPage(1) }}
                placeholder="0x..."
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200 placeholder-gray-500"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">UniLive ID</label>
              <input
                value={filterUniliveId}
                onChange={(e) => { setFilterUniliveId(e.target.value); setPage(1) }}
                placeholder="ID..."
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200 placeholder-gray-500"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">开始时间</label>
              <input
                type="datetime-local"
                value={filterStart ? new Date(filterStart).toISOString().slice(0, 16) : ''}
                onChange={(e) => {
                  const v = e.target.value
                  setFilterStart(v ? new Date(v).toISOString() : '')
                  setPage(1)
                }}
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">结束时间</label>
              <input
                type="datetime-local"
                value={filterEnd ? new Date(filterEnd).toISOString().slice(0, 16) : ''}
                onChange={(e) => {
                  const v = e.target.value
                  setFilterEnd(v ? new Date(v).toISOString() : '')
                  setPage(1)
                }}
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
              />
            </div>
            <div className="flex items-end">
              <button
                onClick={() => { setPage(1); load() }}
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg"
              >
                查询
              </button>
            </div>
          </div>
        </div>

        <div className="bg-gray-800 rounded-xl border border-gray-700">
          {isLoading ? (
            <div className="p-8 text-center text-gray-400">加载中...</div>
          ) : error ? (
            <div className="p-8 text-center text-red-400">{error}</div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-700">
                  <thead className="bg-gray-700/50">
                    <tr>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">钱包地址</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">UniLive ID</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">算力值</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">算力等级</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">级别类型</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">有效状态</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-700">
                    {items.map((item, idx) => (
                      <tr key={idx} className="hover:bg-gray-700/30">
                        <td className="px-4 py-3 text-gray-200 font-mono">{item.wallet_address || '-'}</td>
                        <td className="px-4 py-3 text-gray-200">{item.unilive_id || '-'}</td>
                        <td className="px-4 py-3 text-gray-200">{item.value}</td>
                        <td className="px-4 py-3 text-gray-200">{item.level}</td>
                        <td className="px-4 py-3 text-gray-200">{item.level_type}</td>
                        <td className="px-4 py-3 text-gray-200">{item.effective_status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between p-4">
                <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-2">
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
                  <select
                    value={String(limit)}
                    onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                      const next = parseInt(e.target.value, 10)
                      setPage(1)
                      setLimit(next)
                    }}
                    className="px-2 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
                  >
                    {[10, 20, 50, 100].map(n => (
                      <option key={n} value={n}>{n}</option>
                    ))}
                  </select>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </AdminLayout>
  )
}

