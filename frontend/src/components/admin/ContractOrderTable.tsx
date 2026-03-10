import { useEffect, useState, useCallback, type ChangeEvent } from 'react'
import { adminPositionService } from '../../services/adminPositionService'
import type { AdminPositionItem } from '../../types/admin'

interface Props {
  fixedWalletAddress?: string
}

export default function ContractOrderTable({ fixedWalletAddress }: Props) {
  const shorten = (v: string | null | undefined) => {
    if (!v) return '-'
    const s = v.trim()
    if (s.length <= 14) return s
    return `${s.slice(0, 8)}...${s.slice(-6)}`
  }
  const formatDirection = (v: string | null | undefined) => {
    if (!v) return '-'
    if (v === 'LONG') return '看涨'
    if (v === 'SHORT') return '看跌'
    return v
  }
  const formatType = (t: number | null | undefined) => {
    if (t === 0) return '普通仓位'
    if (t === 1) return 'AI预测仓位'
    return '-'
  }
  const format4 = (v: string | null | undefined) => {
    if (v === null || v === undefined) return '-'
    const n = Number(v)
    if (Number.isNaN(n)) return v
    return n.toFixed(4)
  }

  const [items, setItems] = useState<AdminPositionItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filterWallet, setFilterWallet] = useState(fixedWalletAddress || '')
  const [filterType, setFilterType] = useState<string>('') 
  const [filterDirection, setFilterDirection] = useState<string>('')
  const [filterStart, setFilterStart] = useState<string>('')
  const [filterEnd, setFilterEnd] = useState<string>('')

  // If fixedWalletAddress changes, update filterWallet
  useEffect(() => {
    if (fixedWalletAddress) {
      setFilterWallet(fixedWalletAddress)
    }
  }, [fixedWalletAddress])

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminPositionService.getPositions({
        page,
        limit,
        wallet_address: fixedWalletAddress || filterWallet || undefined,
        type: filterType === '' ? undefined : Number(filterType),
        direction: filterDirection === '' ? undefined : filterDirection,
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
  }, [page, limit, filterWallet, fixedWalletAddress, filterType, filterDirection, filterStart, filterEnd])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <div className="space-y-6">
      {error && <div className="text-red-400">{error}</div>}
      {isLoading ? (
        <div className="text-gray-400">加载中...</div>
      ) : (
        <div className="bg-gray-800 rounded-lg border border-gray-700">
          <div className="p-4 border-b border-gray-700 space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
              {!fixedWalletAddress && (
                <div>
                  <label className="block text-sm text-gray-400 mb-1">钱包地址</label>
                  <input
                    value={filterWallet}
                    onChange={(e) => { setFilterWallet(e.target.value); setPage(1) }}
                    placeholder="支持模糊查询"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  />
                </div>
              )}
               <div>
                  <label className="block text-sm text-gray-400 mb-1">方向</label>
                  <select
                    value={filterDirection}
                    onChange={(e) => { setFilterDirection(e.target.value); setPage(1) }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="">全部</option>
                    <option value="LONG">看涨</option>
                    <option value="SHORT">看跌</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">类型</label>
                  <select
                    value={filterType}
                    onChange={(e) => { setFilterType(e.target.value); setPage(1) }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-gray-200"
                  >
                    <option value="">全部</option>
                    <option value="0">普通仓位</option>
                    <option value="1">AI预测仓位</option>
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-3">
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
                </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => { setPage(1); load() }}
                className="px-4 py-2 rounded-md bg-indigo-600 text-white"
              >查询</button>
              <button
                onClick={() => {
                  if (!fixedWalletAddress) setFilterWallet('')
                  setFilterType('')
                  setFilterDirection('')
                  setFilterStart('')
                  setFilterEnd('')
                  setPage(1)
                  load()
                }}
                className="px-4 py-2 rounded-md bg-gray-700 text-gray-200"
              >重置</button>
            </div>
          </div>
          <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">钱包地址</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">方向</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">开仓价</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">平仓价</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">盈亏</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">保险金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">周期</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">状态</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">类型</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">结算时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{shorten(item.user_wallet_address)}</td>
                    <td className="px-4 py-3 text-gray-200">{formatDirection(item.direction)}</td>
                    <td className="px-4 py-3 text-gray-200">{format4(item.open_price)}</td>
                    <td className="px-4 py-3 text-gray-200">{format4(item.close_price)}</td>
                    <td className="px-4 py-3 text-gray-200">{format4(item.amount)}</td>
                    <td className="px-4 py-3 text-gray-200">{format4(item.profit_loss)}</td>
                    <td className="px-4 py-3 text-gray-200">{format4(item.insurance_amount)}</td>
                    <td className="px-4 py-3 text-gray-200">{item.timeframe}</td>
                    <td className="px-4 py-3 text-gray-200">{item.status}</td>
                    <td className="px-4 py-3 text-gray-200">{formatType(item.type)}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.settlement_time).toLocaleString()}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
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
  )
}
