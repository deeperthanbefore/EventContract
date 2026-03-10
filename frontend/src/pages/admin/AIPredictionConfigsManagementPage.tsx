import { useEffect, useState, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminAIPredictionConfigService } from '../../services/adminAIPredictionConfigService';
import type { AIPredictionConfigItem } from '../../types/admin';

const CONFIG_KEY_DESCRIPTION: Record<string, string> = {
  free_ai_prediction_launch_time: '免费AI预测发布时间',
  free_ai_prediction_count_per_release: '免费AI预测每次发布的预测次数',
  free_ai_prediction_interval: '免费AI预测间隔秒数',
  daily_purchase_limit: 'AI预测每日购买限次',
  privilege_prediction_count: '单次购买的预测次数',
  privilege_price: '购买AI预测的价格',
};

const TIME_OF_DAY_PATTERN = /^([01]\d|2[0-3]):([0-5]\d):([0-5]\d)$/;

type ConfigKeyType =
  | 'launch_time'
  | 'interval'
  | 'integer'
  | 'price'
  | 'raw_json';

function resolveConfigKeyType(configKey: string): ConfigKeyType {
  if (configKey === 'free_ai_prediction_launch_time') return 'launch_time';
  if (configKey === 'free_ai_prediction_interval') return 'interval';
  if (
    configKey === 'daily_purchase_limit' ||
    configKey === 'privilege_prediction_count' ||
    configKey === 'free_ai_prediction_count_per_release'
  ) {
    return 'integer';
  }
  if (configKey === 'privilege_price') return 'price';
  return 'raw_json';
}

function parseUnknownAsStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((item): item is string => typeof item === 'string')
    .map((item) => item.trim())
    .filter(Boolean);
}

function parseUnknownAsNumber(value: unknown): string {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return String(value);
  }
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value.trim());
    if (Number.isFinite(parsed)) {
      return String(parsed);
    }
  }
  return '';
}

function parseUnknownAsPrice(value: unknown): { amount: string; tokenSymbol: string } {
  if (typeof value !== 'object' || value === null) {
    return { amount: '', tokenSymbol: 'TAKER' };
  }
  const v = value as Record<string, unknown>;
  const tokenSymbol = typeof v.token_symbol === 'string' && v.token_symbol.trim()
    ? v.token_symbol.trim()
    : 'TAKER';
  return {
    amount: parseUnknownAsNumber(v.amount),
    tokenSymbol,
  };
}

function formatConfigValueForDisplay(item: AIPredictionConfigItem): string {
  const configType = resolveConfigKeyType(item.config_key);
  if (configType === 'launch_time') {
    const times = parseUnknownAsStringArray(item.config_value);
    return times.length > 0 ? `每天 ${times.join('、')}` : '未配置';
  }
  if (configType === 'interval') {
    const value = parseUnknownAsNumber(item.config_value);
    return value ? `${value} 秒` : '未配置';
  }
  if (configType === 'integer') {
    const value = parseUnknownAsNumber(item.config_value);
    return value ? `${value} 次` : '未配置';
  }
  if (configType === 'price') {
    const parsed = parseUnknownAsPrice(item.config_value);
    if (!parsed.amount) {
      return '未配置';
    }
    return `${parsed.amount} ${parsed.tokenSymbol}`;
  }
  return JSON.stringify(item.config_value, null, 2);
}

function formatUpdatedAt(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString('zh-CN', { hour12: false });
}

export default function AIPredictionConfigsManagementPage() {
  const [items, setItems] = useState<AIPredictionConfigItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showModal, setShowModal] = useState(false);
  const [editingItem, setEditingItem] = useState<AIPredictionConfigItem | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [launchTimeText, setLaunchTimeText] = useState('');
  const [intervalText, setIntervalText] = useState('');
  const [integerText, setIntegerText] = useState('');
  const [priceAmountText, setPriceAmountText] = useState('');
  const [priceTokenSymbolText, setPriceTokenSymbolText] = useState('TAKER');
  const [jsonText, setJsonText] = useState('');

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    console.info('[AIPredictionConfigs] 开始加载配置列表', { page, limit });
    try {
      const resp = await adminAIPredictionConfigService.getList(page, limit);
      setItems(resp.items);
      setTotal(resp.total);
      console.info('[AIPredictionConfigs] 配置列表加载成功', {
        page,
        limit,
        total: resp.total,
        currentCount: resp.items.length,
      });
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '加载失败';
      console.error('[AIPredictionConfigs] 配置列表加载失败', { error: msg });
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, [page, limit]);

  useEffect(() => { load(); }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const openEdit = (item: AIPredictionConfigItem) => {
    setEditingItem(item);
    setShowModal(true);
    setFormError(null);
    setIsSubmitting(false);
    const configType = resolveConfigKeyType(item.config_key);
    console.info('[AIPredictionConfigs] 打开编辑弹窗', {
      id: item.id,
      configKey: item.config_key,
      configType,
    });

    if (configType === 'launch_time') {
      const lines = parseUnknownAsStringArray(item.config_value).join('\n');
      setLaunchTimeText(lines);
    } else {
      setLaunchTimeText('');
    }

    if (configType === 'interval') {
      setIntervalText(parseUnknownAsNumber(item.config_value));
    } else {
      setIntervalText('');
    }

    if (configType === 'integer') {
      setIntegerText(parseUnknownAsNumber(item.config_value));
    } else {
      setIntegerText('');
    }

    if (configType === 'price') {
      const parsed = parseUnknownAsPrice(item.config_value);
      setPriceAmountText(parsed.amount);
      setPriceTokenSymbolText(parsed.tokenSymbol);
    } else {
      setPriceAmountText('');
      setPriceTokenSymbolText('TAKER');
    }

    setJsonText(JSON.stringify(item.config_value, null, 2));
  };

  const closeModal = () => {
    setShowModal(false);
    setEditingItem(null);
    setFormError(null);
    console.info('[AIPredictionConfigs] 关闭编辑弹窗');
  };

  const handleSubmit = async () => {
    if (!editingItem) return;
    const configType = resolveConfigKeyType(editingItem.config_key);
    let parsed: unknown;
    setFormError(null);
    setIsSubmitting(true);

    try {
      if (configType === 'launch_time') {
        const values = launchTimeText
          .split('\n')
          .map((line) => line.trim())
          .filter(Boolean);
        if (values.length === 0) {
          setFormError('请至少输入一个发布时间（格式 HH:mm:ss）');
          console.warn('[AIPredictionConfigs] 提交失败：发布时间为空', { id: editingItem.id });
          return;
        }
        const invalidTime = values.find((value) => !TIME_OF_DAY_PATTERN.test(value));
        if (invalidTime) {
          setFormError(`时间格式错误：${invalidTime}，请使用 HH:mm:ss`);
          console.warn('[AIPredictionConfigs] 提交失败：发布时间格式错误', {
            id: editingItem.id,
            invalidTime,
          });
          return;
        }
        parsed = values;
      } else if (configType === 'interval') {
        const value = Number(intervalText.trim());
        if (!Number.isFinite(value)) {
          setFormError('请输入合法的小数或整数');
          console.warn('[AIPredictionConfigs] 提交失败：间隔秒数不是数字', {
            id: editingItem.id,
            intervalText,
          });
          return;
        }
        parsed = value;
      } else if (configType === 'integer') {
        const value = Number(integerText.trim());
        if (!Number.isInteger(value)) {
          setFormError('请输入合法的整数');
          console.warn('[AIPredictionConfigs] 提交失败：整数配置不是整数', {
            id: editingItem.id,
            integerText,
          });
          return;
        }
        parsed = value;
      } else if (configType === 'price') {
        const amount = Number(priceAmountText.trim());
        const tokenSymbol = priceTokenSymbolText.trim();
        if (!Number.isFinite(amount)) {
          setFormError('请输入合法的价格数量');
          console.warn('[AIPredictionConfigs] 提交失败：价格数量不是数字', {
            id: editingItem.id,
            priceAmountText,
          });
          return;
        }
        if (!tokenSymbol) {
          setFormError('请输入代币符号');
          console.warn('[AIPredictionConfigs] 提交失败：代币符号为空', { id: editingItem.id });
          return;
        }
        parsed = {
          amount,
          token_symbol: tokenSymbol,
        };
      } else {
        try {
          parsed = JSON.parse(jsonText || 'null');
        } catch (e) {
          setFormError('JSON 格式错误');
          console.warn('[AIPredictionConfigs] 提交失败：JSON 解析错误', {
            id: editingItem.id,
            jsonText,
          });
          return;
        }
      }

      console.info('[AIPredictionConfigs] 提交配置更新', {
        id: editingItem.id,
        configKey: editingItem.config_key,
        configType,
        payload: parsed,
      });
      const updated = await adminAIPredictionConfigService.updateConfig(editingItem.id, { config_value: parsed });
      setItems((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
      closeModal();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '更新失败';
      console.error('[AIPredictionConfigs] 配置更新失败', {
        id: editingItem.id,
        configKey: editingItem.config_key,
        error: msg,
      });
      setFormError(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const renderEditor = () => {
    if (!editingItem) return null;
    const configType = resolveConfigKeyType(editingItem.config_key);

    if (configType === 'launch_time') {
      return (
        <div className="space-y-2">
          <label className="block text-sm text-gray-300">发布时间（每行一个，格式 HH:mm:ss）</label>
          <textarea
            aria-label="发布时间列表"
            value={launchTimeText}
            onChange={(e) => setLaunchTimeText(e.target.value)}
            rows={6}
            className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 text-sm"
            placeholder={`例如：\n04:30:00\n11:30:00`}
          />
        </div>
      );
    }

    if (configType === 'interval') {
      return (
        <div className="space-y-2">
          <label className="block text-sm text-gray-300">间隔秒数（可输入小数）</label>
          <input
            type="number"
            aria-label="间隔秒数"
            step="0.01"
            value={intervalText}
            onChange={(e) => setIntervalText(e.target.value)}
            className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 text-sm"
            placeholder="例如：120 或 120.5"
          />
        </div>
      );
    }

    if (configType === 'integer') {
      return (
        <div className="space-y-2">
          <label className="block text-sm text-gray-300">配置值（整数）</label>
          <input
            type="number"
            aria-label="整数配置值"
            step="1"
            value={integerText}
            onChange={(e) => setIntegerText(e.target.value)}
            className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 text-sm"
            placeholder="例如：10"
          />
        </div>
      );
    }

    if (configType === 'price') {
      return (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="space-y-2">
            <label className="block text-sm text-gray-300">价格数量</label>
            <input
              type="number"
              aria-label="价格数量"
              step="0.0001"
              value={priceAmountText}
              onChange={(e) => setPriceAmountText(e.target.value)}
              className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 text-sm"
              placeholder="例如：18"
            />
          </div>
          <div className="space-y-2">
            <label className="block text-sm text-gray-300">代币符号</label>
            <input
              type="text"
              aria-label="代币符号"
              value={priceTokenSymbolText}
              onChange={(e) => setPriceTokenSymbolText(e.target.value)}
              className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 text-sm"
              placeholder="例如：TAKER"
            />
          </div>
        </div>
      );
    }

    return (
      <div className="space-y-2">
        <label className="block text-sm text-gray-300">JSON 配置值</label>
        <textarea
          aria-label="JSON配置值"
          value={jsonText}
          onChange={(e) => setJsonText(e.target.value)}
          rows={12}
          className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700 font-mono text-sm"
        />
      </div>
    );
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">预测管理</h1>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">配置键</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">释义</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">配置值</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">更新时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">
                      <span className="font-mono text-sm">{item.config_key}</span>
                    </td>
                    <td className="px-4 py-3 text-gray-300">
                      {CONFIG_KEY_DESCRIPTION[item.config_key] ?? '未配置释义'}
                    </td>
                    <td className="px-4 py-3 text-gray-200 whitespace-pre-wrap break-words">
                      <div className="text-sm">{formatConfigValueForDisplay(item)}</div>
                    </td>
                    <td className="px-4 py-3 text-gray-400">{formatUpdatedAt(item.updated_at)}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => openEdit(item)}
                        className="px-3 py-2 rounded-md bg-indigo-600 text-white hover:bg-indigo-700 transition-colors"
                      >
                        编辑
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {totalPages > 1 && (
              <div className="flex items-center justify-between p-4">
                <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
                <div className="flex gap-2">
                  <button onClick={() => setPage((p) => Math.max(1, p - 1))} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200">上一页</button>
                  <button onClick={() => setPage((p) => Math.min(totalPages, p + 1))} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200">下一页</button>
                </div>
              </div>
            )}
          </div>
        )}

        {showModal && editingItem && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">编辑：{editingItem.config_key}</h2>
              <div className="text-sm text-gray-300">
                释义：{CONFIG_KEY_DESCRIPTION[editingItem.config_key] ?? '未配置释义'}
              </div>
              {formError && (
                <div className="bg-red-900/40 border border-red-700 rounded-lg p-3 text-sm text-red-300">
                  {formError}
                </div>
              )}
              {renderEditor()}
              <div className="flex justify-end gap-2">
                <button onClick={closeModal} className="px-4 py-2 rounded-md bg-gray-700 text-gray-200">取消</button>
                <button
                  onClick={handleSubmit}
                  disabled={isSubmitting}
                  className="px-4 py-2 rounded-md bg-indigo-600 text-white disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {isSubmitting ? '保存中...' : '保存'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}
