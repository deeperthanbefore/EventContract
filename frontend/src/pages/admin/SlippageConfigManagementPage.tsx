import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminSlippageConfigService } from '../../services/adminSlippageConfigService';
import type { SlippageConfig, CreateSlippageConfigRequest, UpdateSlippageConfigRequest } from '../../types/admin';

const ANY_MARKET_PATTERN = '[\\s\\S]*';
const EXACT_MARKET_PATTERN = /^\^(.*)\$$/;
type MarketPatternMode = 'any' | 'specific';

function parseSymbolPattern(symbolPattern: string): { mode: MarketPatternMode; symbol: string } {
  if (symbolPattern === ANY_MARKET_PATTERN) {
    return { mode: 'any', symbol: '' };
  }

  const exactMatch = symbolPattern.match(EXACT_MARKET_PATTERN);
  if (exactMatch) {
    return { mode: 'specific', symbol: exactMatch[1] };
  }

  console.warn('[SlippageConfigManagementPage] 检测到非标准市场匹配表达式，按具体市场回填', {
    symbolPattern,
  });
  return { mode: 'specific', symbol: symbolPattern };
}

function buildSymbolPattern(mode: MarketPatternMode, symbol: string): string {
  if (mode === 'any') {
    return ANY_MARKET_PATTERN;
  }
  return `^${symbol.trim()}$`;
}

function fuzzyMatchText(source: string, keyword: string): boolean {
  const normalizedSource = source.toLowerCase();
  const keywords = keyword
    .toLowerCase()
    .split(/\s+/)
    .map((item) => item.trim())
    .filter(Boolean);

  if (keywords.length === 0) {
    return true;
  }

  return keywords.every((item) => normalizedSource.includes(item));
}

/**
 * 滑点配置管理页面
 * 提供滑点配置的列表展示、创建、编辑和删除功能
 */
export default function SlippageConfigManagementPage() {
  const [configs, setConfigs] = useState<SlippageConfig[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // 过滤器状态
  const [filterType, setFilterType] = useState<number | undefined>(undefined);
  const [filterTokenSymbol, setFilterTokenSymbol] = useState('');
  const [filterSymbolPattern, setFilterSymbolPattern] = useState('');
  
  // 模态框状态
  const [showModal, setShowModal] = useState(false);
  const [editingConfig, setEditingConfig] = useState<SlippageConfig | null>(null);
  const [formData, setFormData] = useState<CreateSlippageConfigRequest>({
    type: 0,
    level: 0,
    min_amount: '0',
    max_amount: '',
    slippage_ratio: '',
    additional_step_amount: '',
    additional_step_ratio: '',
    token_symbol: 'TAKER',
    symbol_pattern: ANY_MARKET_PATTERN,
  });
  const [marketPatternMode, setMarketPatternMode] = useState<MarketPatternMode>('any');
  const [specificMarketSymbol, setSpecificMarketSymbol] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // 加载滑点配置列表
  const loadConfigs = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    const hasPatternFilter = filterSymbolPattern.trim().length > 0;
    const baseQuery = {
      type: filterType,
      token_symbol: filterTokenSymbol || undefined,
      page: 1,
      limit: 100,
    };
    console.info('[SlippageConfigManagementPage] 开始加载滑点配置列表', {
      filterType,
      filterTokenSymbol,
      filterSymbolPattern,
      page,
      limit,
      hasPatternFilter,
    });
    try {
      let response = await adminSlippageConfigService.getSlippageConfigs(
        hasPatternFilter ? baseQuery : { ...baseQuery, page, limit }
      );

      let allItems = [...response.items];
      if (hasPatternFilter) {
        const totalPages = Math.ceil(response.total / 100);
        for (let currentPage = 2; currentPage <= totalPages; currentPage += 1) {
          const pageResponse = await adminSlippageConfigService.getSlippageConfigs({
            ...baseQuery,
            page: currentPage,
          });
          allItems = allItems.concat(pageResponse.items);
        }
      }

      // 按 ID 升序排序
      const sortedItems = allItems.sort((a, b) => a.id - b.id);
      if (hasPatternFilter) {
        const filteredItems = sortedItems.filter((item) =>
          fuzzyMatchText(item.symbol_pattern, filterSymbolPattern)
        );
        const startIndex = (page - 1) * limit;
        const pageItems = filteredItems.slice(startIndex, startIndex + limit);
        setConfigs(pageItems);
        setTotal(filteredItems.length);
        console.info('[SlippageConfigManagementPage] 应用市场匹配模糊过滤', {
          filterSymbolPattern,
          source_count: sortedItems.length,
          filtered_count: filteredItems.length,
          page_items_count: pageItems.length,
        });
      } else {
        setConfigs(sortedItems);
        setTotal(response.total);
      }
      console.info('[SlippageConfigManagementPage] 滑点配置列表加载成功', {
        total: hasPatternFilter ? sortedItems.length : response.total,
        current_count: sortedItems.length,
      });
    } catch (err) {
      console.error('[SlippageConfigManagementPage] 滑点配置列表加载失败', err);
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [filterType, filterTokenSymbol, filterSymbolPattern, page, limit]);


  useEffect(() => {
    loadConfigs();
  }, [loadConfigs]);

  // 打开创建模态框
  const handleCreate = () => {
    setEditingConfig(null);
    setFormData({
      type: 0,
      level: 0,
      min_amount: '0',
      max_amount: '',
      slippage_ratio: '',
      additional_step_amount: '',
      additional_step_ratio: '',
      token_symbol: 'TAKER',
      symbol_pattern: ANY_MARKET_PATTERN,
    });
    const parsedPattern = parseSymbolPattern(ANY_MARKET_PATTERN);
    setMarketPatternMode(parsedPattern.mode);
    setSpecificMarketSymbol(parsedPattern.symbol);
    setFormError(null);
    setShowModal(true);
  };

  // 打开编辑模态框
  const handleEdit = (config: SlippageConfig) => {
    setEditingConfig(config);
    setFormData({
      type: config.type,
      level: config.level,
      min_amount: config.min_amount,
      max_amount: config.max_amount || '',
      slippage_ratio: config.slippage_ratio,
      additional_step_amount: config.additional_step_amount || '',
      additional_step_ratio: config.additional_step_ratio || '',
      token_symbol: config.token_symbol,
      symbol_pattern: config.symbol_pattern,
    });
    const parsedPattern = parseSymbolPattern(config.symbol_pattern);
    setMarketPatternMode(parsedPattern.mode);
    setSpecificMarketSymbol(parsedPattern.symbol);
    setFormError(null);
    setShowModal(true);
  };

  // 删除滑点配置
  const handleDelete = async (config: SlippageConfig) => {
    if (!confirm(`确定要删除 ID 为 ${config.id} 的滑点配置吗？`)) return;
    
    try {
      await adminSlippageConfigService.deleteSlippageConfig(config.id);
      loadConfigs();
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败');
    }
  };

  // 提交表单
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setIsSubmitting(true);

    try {
      const computedSymbolPattern = buildSymbolPattern(marketPatternMode, specificMarketSymbol);
      if (marketPatternMode === 'specific' && !specificMarketSymbol.trim()) {
        setFormError('选择具体市场时，请输入市场符号');
        console.warn('[SlippageConfigManagementPage] 提交失败：具体市场模式下市场符号为空');
        return;
      }

      // 处理空字符串为 null
      const processedFormData = {
        ...formData,
        symbol_pattern: computedSymbolPattern,
        max_amount: formData.max_amount || null,
        additional_step_amount: formData.additional_step_amount || null,
        additional_step_ratio: formData.additional_step_ratio || null,
      };
      console.info('[SlippageConfigManagementPage] 提交滑点配置', {
        is_edit: Boolean(editingConfig),
        config_id: editingConfig?.id ?? null,
        market_pattern_mode: marketPatternMode,
        specific_market_symbol: specificMarketSymbol,
        computed_symbol_pattern: computedSymbolPattern,
      });

      if (editingConfig) {
        const updateData: UpdateSlippageConfigRequest = processedFormData;
        await adminSlippageConfigService.updateSlippageConfig(editingConfig.id, updateData);
      } else {
        await adminSlippageConfigService.createSlippageConfig(processedFormData);
      }
      setShowModal(false);
      loadConfigs();
    } catch (err) {
      console.error('[SlippageConfigManagementPage] 提交滑点配置失败', err);
      setFormError(err instanceof Error ? err.message : '操作失败');
    } finally {
      setIsSubmitting(false);
    }
  };

  const totalPages = Math.ceil(total / limit);

  // 格式化类型显示
  const formatType = (type: number) => {
    return type === 0 ? '普通仓位' : 'AI预测仓位';
  };

  // 格式化数值显示（处理 null 值）
  const formatValue = (value: string | null) => {
    return value ?? '-';
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        {/* 页面标题 */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">滑点配置管理</h1>
            <p className="text-gray-400 text-sm mt-1">管理事件合约交易的滑点计算规则</p>
          </div>
          <button
            onClick={handleCreate}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            <span>新建配置</span>
          </button>
        </div>

        {/* 过滤器 */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="sm:w-40">
              <label className="block text-sm text-gray-400 mb-1">仓位类型</label>
              <select
                value={filterType === undefined ? '' : String(filterType)}
                onChange={(e) => { 
                  setFilterType(e.target.value === '' ? undefined : parseInt(e.target.value)); 
                  setPage(1); 
                }}
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">全部类型</option>
                <option value="0">普通仓位</option>
                <option value="1">AI预测仓位</option>
              </select>
            </div>
            <div className="sm:w-40">
              <label className="block text-sm text-gray-400 mb-1">代币符号</label>
              <input
                type="text"
                value={filterTokenSymbol}
                onChange={(e) => { setFilterTokenSymbol(e.target.value); setPage(1); }}
                placeholder="例如: AXI"
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="sm:w-64">
              <label className="block text-sm text-gray-400 mb-1">市场正则匹配</label>
              <input
                type="text"
                aria-label="市场匹配过滤"
                value={filterSymbolPattern}
                onChange={(e) => { setFilterSymbolPattern(e.target.value); setPage(1); }}
                placeholder="模糊搜索，例如: eur / btc"
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>
        </div>


        {/* 错误提示 */}
        {error && (
          <div className="bg-red-900/50 border border-red-700 rounded-lg p-4 text-red-300">
            {error}
          </div>
        )}

        {/* 数据表格 */}
        <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-hidden">
          {isLoading ? (
            <div className="flex items-center justify-center py-12">
              <svg className="animate-spin h-8 w-8 text-indigo-500" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
            </div>
          ) : configs.length === 0 ? (
            <div className="text-center py-12 text-gray-400">
              暂无数据
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-700/50">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">ID</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">仓位类型</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">档位</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">最小金额</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">最大金额 (不包含)</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">滑点比例</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">额外步进金额</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">额外步进比例</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">代币符号</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">市场正则匹配</th>
                    <th className="px-4 py-3 text-right text-xs font-medium text-gray-400 uppercase">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-700">
                  {configs.map((config) => (
                    <tr key={config.id} className="hover:bg-gray-700/30">
                      <td className="px-4 py-3 text-white font-medium">{config.id}</td>
                      <td className="px-4 py-3 text-gray-300">{formatType(config.type)}</td>
                      <td className="px-4 py-3 text-white">{config.level}</td>
                      <td className="px-4 py-3 text-white">{config.min_amount}</td>
                      <td className="px-4 py-3 text-gray-300">{formatValue(config.max_amount)}</td>
                      <td className="px-4 py-3 text-white">{config.slippage_ratio}</td>
                      <td className="px-4 py-3 text-gray-300">{formatValue(config.additional_step_amount)}</td>
                      <td className="px-4 py-3 text-gray-300">{formatValue(config.additional_step_ratio)}</td>
                      <td className="px-4 py-3 text-white font-medium">{config.token_symbol}</td>
                      <td className="px-4 py-3 text-gray-300 font-mono text-sm">{config.symbol_pattern}</td>
                      <td className="px-4 py-3 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => handleEdit(config)}
                            className="p-2 text-gray-400 hover:text-white"
                            title="编辑"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                            </svg>
                          </button>
                          <button
                            onClick={() => handleDelete(config)}
                            className="p-2 text-gray-400 hover:text-red-400"
                            title="删除"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                            </svg>
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>


        {/* 分页 */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between">
            <p className="text-sm text-gray-400">
              共 {total} 条记录，第 {page} / {totalPages} 页
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                上一页
              </button>
              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                下一页
              </button>
            </div>
          </div>
        )}
      </div>

      {/* 创建/编辑模态框 */}
      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-gray-800 rounded-xl w-full max-w-md border border-gray-700 overflow-y-auto max-h-[90vh]">
            <div className="flex items-center justify-between p-4 border-b border-gray-700 sticky top-0 bg-gray-800 z-10">
              <h2 className="text-lg font-semibold text-white">
                {editingConfig ? '编辑滑点配置' : '新建滑点配置'}
              </h2>
              <button onClick={() => setShowModal(false)} className="text-gray-400 hover:text-white">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            
            <form onSubmit={handleSubmit} className="p-4 space-y-4">
              {formError && (
                <div className="bg-red-900/50 border border-red-700 rounded-lg p-3 text-sm text-red-300">
                  {formError}
                </div>
              )}
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">仓位类型</label>
                  <select
                    value={formData.type}
                    onChange={(e) => setFormData(d => ({ ...d, type: parseInt(e.target.value) }))}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    <option value={0}>普通仓位</option>
                    <option value={1}>AI预测仓位</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">档位</label>
                  <input
                    type="number"
                    value={formData.level}
                    onChange={(e) => setFormData(d => ({ ...d, level: parseInt(e.target.value) }))}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">最小金额</label>
                  <input
                    type="text"
                    aria-label="最小金额"
                    value={formData.min_amount}
                    onChange={(e) => setFormData(d => ({ ...d, min_amount: e.target.value }))}
                    placeholder="例如: 0"
                    required
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">最大金额</label>
                  <input
                    type="text"
                    value={formData.max_amount || ''}
                    onChange={(e) => setFormData(d => ({ ...d, max_amount: e.target.value }))}
                    placeholder="不包含，留空即正无穷"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">滑点比例</label>
                  <input
                    type="text"
                    aria-label="滑点比例"
                    value={formData.slippage_ratio}
                    onChange={(e) => setFormData(d => ({ ...d, slippage_ratio: e.target.value }))}
                    placeholder="例如: 0.001"
                    required
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">代币符号</label>
                  <input
                    type="text"
                    value={formData.token_symbol}
                    onChange={(e) => setFormData(d => ({ ...d, token_symbol: e.target.value }))}
                    placeholder="例如: AXI"
                    required
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">市场匹配类型</label>
                  <select
                    aria-label="市场匹配类型"
                    value={marketPatternMode}
                    onChange={(e) => {
                      const nextMode = e.target.value as MarketPatternMode;
                      setMarketPatternMode(nextMode);
                      if (nextMode === 'any') {
                        setSpecificMarketSymbol('');
                      }
                    }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    <option value="any">任何市场</option>
                    <option value="specific">具体市场</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">具体市场符号</label>
                  <input
                    type="text"
                    aria-label="具体市场符号"
                    value={specificMarketSymbol}
                    onChange={(e) => setSpecificMarketSymbol(e.target.value)}
                    placeholder="例如: EURUSD"
                    disabled={marketPatternMode !== 'specific'}
                    required={marketPatternMode === 'specific'}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 disabled:opacity-60 disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">额外步进金额(进阶功能)</label>
                  <input
                    type="text"
                    value={formData.additional_step_amount || ''}
                    onChange={(e) => setFormData(d => ({ ...d, additional_step_amount: e.target.value }))}
                    placeholder="例如: 100（留空表示无额外步进）"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">额外步进比例(进阶功能)</label>
                  <input
                    type="text"
                    value={formData.additional_step_ratio || ''}
                    onChange={(e) => setFormData(d => ({ ...d, additional_step_ratio: e.target.value }))}
                    placeholder="例如: 0.001（留空表示无额外步进）"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>
              
              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="flex-1 px-4 py-2 bg-gray-700 text-gray-300 rounded-lg hover:bg-gray-600 transition-colors"
                >
                  取消
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="flex-1 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  {isSubmitting ? '提交中...' : (editingConfig ? '保存' : '创建')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AdminLayout>
  );
}
