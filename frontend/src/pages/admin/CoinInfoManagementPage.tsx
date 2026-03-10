import { useCallback, useEffect, useState } from 'react'
import AdminLayout from '../../components/admin/AdminLayout'
import { adminCoinInfoService } from '../../services/adminCoinInfoService'
import type { AdminCoinInfoItem } from '../../services/adminCoinInfoService'

export default function CoinInfoManagementPage() {
  const [items, setItems] = useState<AdminCoinInfoItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [limit, setLimit] = useState(20)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filterName, setFilterName] = useState('')
  const [filterType, setFilterType] = useState<number | ''>('')

  const [showModal, setShowModal] = useState(false)
  const [editingItem, setEditingItem] = useState<AdminCoinInfoItem | null>(null)
  const [formName, setFormName] = useState('')
  const [formSymbol, setFormSymbol] = useState('')
  const [formIconUrl, setFormIconUrl] = useState('')
  const [formSort, setFormSort] = useState<number | ''>('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const load = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const resp = await adminCoinInfoService.list({
        page,
        limit,
        name: filterName || undefined,
        type: filterType === '' ? undefined : Number(filterType)
      })
      setItems(resp.items)
      setTotal(resp.total)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setIsLoading(false)
    }
  }, [page, limit, filterName, filterType])

  useEffect(() => { load() }, [load])

  const totalPages = Math.max(1, Math.ceil(total / limit))
  const formatType = (t: number | null | undefined) => {
    if (t === 0) return '加密货币'
    if (t === 1) return '外汇'
    if (t === 2) return '大宗商品'
    return '-'
  }

  const openCreate = () => {
    setEditingItem(null)
    setFormName('')
    setFormSymbol('')
    setFormIconUrl('')
    setFormSort('')
    setFormType(0)
    setShowModal(true)
  }
  const openEdit = (item: AdminCoinInfoItem) => {
    setEditingItem(item)
    setFormName(item.name || '')
    setFormSymbol(item.symbol || '')
    setFormIconUrl(item.icon_url || '')
    setFormSort(item.sort ?? '')
    setFormType(item.type ?? 0)
    setShowModal(true)
  }
  const closeModal = () => {
    setShowModal(false)
  }

  const [formType, setFormType] = useState<number>(0)
  const submitForm = async () => {
    if (!formName.trim() || !formSymbol.trim()) {
      alert('请输入 name 与 symbol')
      return
    }
    setIsSubmitting(true)
    try {
      if (editingItem) {
        await adminCoinInfoService.update(editingItem.id, {
          name: formName.trim(),
          symbol: formSymbol.trim(),
          icon_url: formIconUrl.trim() || undefined,
          sort: formSort === '' ? undefined : Number(formSort),
          type: formType
        })
      } else {
        await adminCoinInfoService.create({
          name: formName.trim(),
          symbol: formSymbol.trim(),
          icon_url: formIconUrl.trim() || undefined,
          sort: formSort === '' ? undefined : Number(formSort),
          type: formType
        })
      }
      closeModal()
      load()
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : '提交失败')
    } finally {
      setIsSubmitting(false)
    }
  }

  const removeItem = async (id: number) => {
    if (!confirm('确认删除该记录？')) return
    try {
      await adminCoinInfoService.remove(id)
      load()
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : '删除失败')
    }
  }

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">市场管理</h1>
          <div className="flex items-center gap-2">
            <input
              value={filterName}
              onChange={(e) => setFilterName(e.target.value)}
              placeholder="名称"
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white w-72"
            />
            <select
              value={filterType === '' ? '' : String(filterType)}
              onChange={(e) => { const v = e.target.value; setFilterType(v === '' ? '' : Number(v)); setPage(1) }}
              className="px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
            >
              <option value="">全部类型</option>
              <option value="0">加密货币</option>
              <option value="1">外汇</option>
              <option value="2">大宗商品</option>
            </select>
            <button
              onClick={() => { setPage(1); load() }}
              className="px-3 py-2 rounded-md bg-indigo-600 text-white"
            >查询</button>
            <button
              onClick={openCreate}
              className="px-3 py-2 rounded-md bg-green-600 text-white"
            >新增</button>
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
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">名称</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">市场符号</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">类型</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">图标</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">排序</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">创建时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{item.name}</td>
                    <td className="px-4 py-3 text-gray-200">{item.symbol}</td>
                    <td className="px-4 py-3 text-gray-200">{formatType(item.type)}</td>
                    <td className="px-4 py-3 text-gray-200">
                      {item.icon_url ? (
                        <img src={item.icon_url} alt={item.name} className="w-8 h-8 rounded object-cover border border-gray-700" />
                      ) : '-'}
                    </td>
                    <td className="px-4 py-3 text-gray-200">{item.sort ?? '-'}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3 text-gray-200 flex gap-3">
                      <button
                        onClick={() => openEdit(item)}
                        className="text-indigo-400 hover:text-indigo-300"
                      >
                        编辑
                      </button>
                      <button
                        onClick={() => removeItem(item.id)}
                        className="text-red-400 hover:text-red-300"
                      >
                        删除
                      </button>
                    </td>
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

        {showModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
            <div className="bg-gray-800 rounded-lg p-6 w-96 border border-gray-700 shadow-xl">
              <h3 className="text-lg font-medium text-white mb-4">{editingItem ? '编辑市场' : '新增市场'}</h3>
              <div className="space-y-4">
                <div className="space-y-2">
                  <label className="text-sm text-gray-300">名称</label>
                  <input
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm"
                    placeholder="如 Bitcoin"
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm text-gray-300">市场符号</label>
                  <input
                    value={formSymbol}
                    onChange={(e) => setFormSymbol(e.target.value)}
                    className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm"
                    placeholder="如 BTCUSDT"
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm text-gray-300">图标URL</label>
                  <input
                    value={formIconUrl}
                    onChange={(e) => setFormIconUrl(e.target.value)}
                    className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm"
                    placeholder="https://..."
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm text-gray-300">排序</label>
                  <input
                    value={formSort}
                    onChange={(e) => setFormSort(e.target.value ? Number(e.target.value) : '')}
                    className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm"
                    placeholder="数字越小越靠前"
                    type="number"
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm text-gray-300">类型</label>
                  <select
                    value={String(formType)}
                    onChange={(e) => setFormType(Number(e.target.value))}
                    className="w-full bg-gray-700 border border-gray-600 rounded p-2 text-white text-sm"
                  >
                    <option value="0">加密货币</option>
                    <option value="1">外汇</option>
                    <option value="2">大宗商品</option>
                  </select>
                </div>
                <div className="flex justify-end gap-3 mt-6">
                  <button
                    onClick={closeModal}
                    className="px-4 py-2 rounded bg-gray-700 text-white text-sm hover:bg-gray-600"
                    disabled={isSubmitting}
                  >
                    取消
                  </button>
                  <button
                    onClick={submitForm}
                    className="px-4 py-2 rounded bg-indigo-600 text-white text-sm hover:bg-indigo-500 disabled:opacity-50"
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? '提交中...' : '确定'}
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
