# PositionList 组件使用指南

## 概述

`PositionList` 是一个用于显示用户持仓列表的组件，支持活跃持仓和历史持仓的切换显示。

## 功能特性

- ✅ 标签页切换（持仓 / 历史持仓）
- ✅ 活跃持仓显示倒计时
- ✅ 历史持仓显示盈亏
- ✅ 按创建时间倒序排列
- ✅ 自动过滤不同状态的持仓
- ✅ 响应式设计，适配移动端

## 基本使用

### 1. 在 TradePage 中集成

```tsx
import { useState } from 'react';
import { usePosition } from '../../hooks/usePosition';
import PositionList from '../../components/trading/PositionList';

export default function TradePage() {
  const [activeTab, setActiveTab] = useState<'active' | 'history'>('active');
  const { positions } = usePosition();

  return (
    <div className="container mx-auto px-4 py-4">
      {/* 其他内容 */}
      
      <PositionList
        positions={positions}
        activeTab={activeTab}
        onTabChange={setActiveTab}
      />
    </div>
  );
}
```

### 2. 使用 PositionContext

确保组件在 `PositionProvider` 内部使用：

```tsx
// App.tsx
import { PositionProvider } from './contexts/PositionContext';

function App() {
  return (
    <PositionProvider>
      {/* 你的应用组件 */}
    </PositionProvider>
  );
}
```

## Props 说明

| 属性 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `positions` | `Position[]` | 是 | 持仓列表数据 |
| `activeTab` | `'active' \| 'history'` | 是 | 当前激活的标签页 |
| `onTabChange` | `(tab: 'active' \| 'history') => void` | 是 | 标签页切换回调 |

## Position 数据结构

```typescript
interface Position {
  id: number;
  symbol: string;                    // 交易对，如 "BTC/USDT"
  direction: 'LONG' | 'SHORT';       // 交易方向
  open_price: string;                // 开仓价
  close_price: string | null;        // 平仓价（仅历史持仓）
  amount: string;                    // 持仓金额
  token_symbol: string;              // 代币符号，如 "AXI"
  timeframe: TimeFrame;              // 时间周期
  status: PositionStatus;            // 持仓状态
  created_at: string;                // 创建时间（ISO 8601 UTC）
  settlement_time: string;           // 结算时间（ISO 8601 UTC）
  settled_at: string | null;         // 实际结算时间
  profit_loss: string | null;        // 盈亏金额
  settlement_trigger: string | null; // 结算触发方式
}
```

## 状态说明

### 活跃持仓（Active Tab）

显示状态为 `ACTIVE` 或 `PENDING_SETTLEMENT` 的持仓：

- **ACTIVE**: 活跃持仓，显示倒计时和"活跃"标签
- **PENDING_SETTLEMENT**: 待结算持仓，显示倒计时和"待结算"标签

### 历史持仓（History Tab）

显示状态为 `SETTLED` 的持仓：

- 显示开仓价和平仓价
- 显示盈亏金额（绿色表示盈利，红色表示亏损）
- 显示结算时间

## 样式定制

组件使用 Tailwind CSS 类名，可以通过修改类名来定制样式：

```tsx
// 修改标签页样式
<button className="pb-3 text-sm font-medium ...">
  持仓
</button>

// 修改持仓卡片样式
<div className="p-4 hover:bg-slate-900/30 transition-colors">
  {/* 持仓内容 */}
</div>
```

## 完整示例

```tsx
import { useState } from 'react';
import { usePosition } from '../../hooks/usePosition';
import PositionList from '../../components/trading/PositionList';

export default function TradingPage() {
  const [activeTab, setActiveTab] = useState<'active' | 'history'>('active');
  const { positions, isLoading, error } = usePosition();

  if (isLoading) {
    return <div>加载中...</div>;
  }

  if (error) {
    return <div>错误: {error}</div>;
  }

  return (
    <div className="min-h-screen bg-black text-white">
      <div className="container mx-auto px-4 py-4">
        <h1 className="text-2xl font-bold mb-6">我的持仓</h1>
        
        <PositionList
          positions={positions}
          activeTab={activeTab}
          onTabChange={setActiveTab}
        />
      </div>
    </div>
  );
}
```

## 注意事项

1. **时间格式**: 所有时间字段使用 ISO 8601 UTC 格式
2. **倒计时**: 活跃持仓会自动显示倒计时组件
3. **排序**: 持仓列表自动按创建时间倒序排列
4. **过滤**: 组件内部自动过滤不同状态的持仓
5. **空状态**: 没有持仓时会显示友好的空状态提示

## 相关组件

- `PositionCountdown`: 倒计时组件
- `PositionModal`: 创建持仓弹窗
- `PositionContext`: 持仓状态管理

## 测试

组件包含完整的单元测试，覆盖以下场景：

- 标签页切换
- 持仓列表渲染
- 倒计时集成
- 排序逻辑
- 空状态显示
- 边界情况处理

运行测试：

```bash
npm run test -- src/components/trading/PositionList.test.tsx
```
