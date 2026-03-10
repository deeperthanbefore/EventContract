import { useEffect, useState, useCallback } from 'react'
import { adminUserService } from '../../services/adminUserService'
import type { AdminUserInsuranceLogItem } from '../../types/admin'

interface Props {
  userId: number
}

export default function UserInsuranceLogTable({ userId }: Props) {
  const [items, setItems] = useState<AdminUserInsuranceLogItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit] = useState(20) // Fixed limit or make it adjustable
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminUserService.getUserInsuranceLogs(userId, { page, limit })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [userId, page, limit])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))

  const formatTradeType = (t: number) => {
    return t === 0 ? '收入' : '支出'
  }

  return (
    <div className="space-y-4">
      {error && <div className="text-red-400">{error}</div>}
      {isLoading ? (
        <div className="text-gray-400">加载中...</div>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">交易类型</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">交易项目</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">变动前</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">变动后</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{formatTradeType(item.trade_type)}</td>
                    <td className="px-4 py-3 text-gray-200">{item.trade_item}</td>
                    <td className="px-4 py-3 text-gray-200">{item.value}</td>
                    <td className="px-4 py-3 text-gray-200">{item.before_balance}</td>
                    <td className="px-4 py-3 text-gray-200">{item.after_balance}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between p-4">
            <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
             <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">上一页</button>
                  <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200 disabled:opacity-50">下一页</button>
                </div>
              </div>
          </div>
        </>
      )}
    </div>
  )
}
