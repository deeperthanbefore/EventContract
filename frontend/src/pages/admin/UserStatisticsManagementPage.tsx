import { useEffect, useState, useCallback, type ChangeEvent } from 'react'
import AdminLayout from '../../components/admin/AdminLayout'
import { adminUserStatisticsService } from '../../services/adminUserStatisticsService'
import type { AdminUserStatisticsItem } from '../../types/admin'

export default function UserStatisticsManagementPage() {
  const shorten = (v: string | null | undefined) => {
    if (!v) return '-'
    const s = v.trim()
    if (s.length <= 14) return s
    return `${s.slice(0, 8)}...${s.slice(-6)}`
  }

  const [items, setItems] = useState<AdminUserStatisticsItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminUserStatisticsService.getUserStatistics({ page, limit })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [page, limit])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">用户统计</h1>
          <div className="flex items-center gap-3">
            <button
              onClick={() => { setPage(1); load() }}
              className="px-3 py-2 rounded-md bg-indigo-600 text-white"
            >刷新</button>
          </div>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700">
            <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">钱包地址</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">直推人数</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">间推人数</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">团队人数</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">个人流水</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">团队流水</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">充值次数</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">累计充值</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">提现次数(通过)</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">累计提现(通过)</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">下单次数(已结算)</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">累计赢利金额</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{shorten(item.user_wallet_address)}</td>
                    <td className="px-4 py-3 text-gray-200">{item.direct_count}</td>
                    <td className="px-4 py-3 text-gray-200">{item.indirect_count}</td>
                    <td className="px-4 py-3 text-gray-200">{item.team_count}</td>
                  <td className="px-4 py-3 text-gray-200">{item.personal_value}</td>
                  <td className="px-4 py-3 text-gray-200">{item.team_value}</td>
                  <td className="px-4 py-3 text-gray-200">{item.recharge_count}</td>
                  <td className="px-4 py-3 text-gray-200">{item.recharge_total_value}</td>
                  <td className="px-4 py-3 text-gray-200">{item.withdraw_count}</td>
                  <td className="px-4 py-3 text-gray-200">{item.withdraw_total_value}</td>
                  <td className="px-4 py-3 text-gray-200">{item.order_count}</td>
                  <td className="px-4 py-3 text-gray-200">{item.total_profit_loss}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex items-center justify-between p-4">
              <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
              <div className="flex items-center gap-3">
                <label className="text-sm text-gray-400">每页</label>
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
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  )
}
