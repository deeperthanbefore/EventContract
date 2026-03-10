# 错误处理指南

本指南说明如何使用项目中的统一错误处理系统。

## 概述

项目实现了三个核心工具模块来处理错误和资源管理：

1. **errorHandler.ts** - 统一错误处理和友好错误提示
2. **dataValidator.ts** - 数据验证和安全解析
3. **resourceCleanup.ts** - 资源清理工具

## 错误处理 (errorHandler.ts)

### BinanceError 类

自定义错误类，提供结构化的错误信息：

```typescript
import { BinanceError, BinanceErrorType } from '../utils/errorHandler';

// 创建错误
const error = new BinanceError(
  BinanceErrorType.RATE_LIMIT,
  '请求过于频繁，请稍后再试',
  429
);

// 记录错误
error.logError();

// 获取用户友好的消息
const message = error.getUserMessage();
```

### 错误类型

- `RATE_LIMIT` - 429 限流错误
- `SERVER_ERROR` - 5xx 服务器错误
- `NETWORK_ERROR` - 网络连接错误
- `TIMEOUT_ERROR` - 请求超时
- `PARSE_ERROR` - 数据解析错误
- `VALIDATION_ERROR` - 数据验证错误
- `WEBSOCKET_ERROR` - WebSocket 错误
- `UNKNOWN_ERROR` - 未知错误

### 错误处理函数

```typescript
import {
  handleHTTPError,
  handleNetworkError,
  handleParseError,
  handleValidationError,
  handleWebSocketError,
} from '../utils/errorHandler';

// 处理 HTTP 响应错误
try {
  const response = await fetch(url);
  if (!response.ok) {
    handleHTTPError(response, '获取数据');
  }
} catch (error) {
  handleNetworkError(error, '网络请求');
}

// 处理数据解析错误
try {
  const data = JSON.parse(jsonString);
} catch (error) {
  handleParseError(error, '解析JSON');
}

// 处理数据验证错误
if (!data || !data.symbol) {
  handleValidationError('symbol', '交易对符号为空');
}
```

### 格式化错误显示

```typescript
import { formatErrorForDisplay } from '../utils/errorHandler';

try {
  // 某些操作
} catch (error) {
  const message = formatErrorForDisplay(error);
  setError(message); // 显示给用户
}
```

### 重试逻辑

```typescript
import { isRetryableError, getRetryDelay } from '../utils/errorHandler';

async function fetchWithRetry(url: string, maxAttempts = 3) {
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      return await fetch(url);
    } catch (error) {
      if (isRetryableError(error) && attempt < maxAttempts - 1) {
        const delay = getRetryDelay(attempt);
        await new Promise(resolve => setTimeout(resolve, delay));
        continue;
      }
      throw error;
    }
  }
}
```

## 数据验证 (dataValidator.ts)

### 安全解析数字

```typescript
import { safeParseNumber, safeParseInt } from '../utils/dataValidator';

// 安全解析浮点数
const price = safeParseNumber(data.price, 0); // 失败时返回 0

// 安全解析整数
const count = safeParseInt(data.count, 1); // 失败时返回 1
```

### 验证数据类型

```typescript
import {
  validateArray,
  validateString,
  validateNumber,
  validateExists,
} from '../utils/dataValidator';

// 验证数组
const items = validateArray(data, '商品列表', 1); // 至少 1 个元素

// 验证字符串
const name = validateString(data.name, '名称'); // 不允许空字符串
const desc = validateString(data.desc, '描述', true); // 允许空字符串

// 验证数字
const price = validateNumber(data.price, '价格', {
  min: 0,
  max: 1000000,
});

// 验证存在性
const user = validateExists(data.user, '用户信息');
```

### 验证 API 响应

```typescript
import {
  validateTicker24h,
  validateKlineArray,
  validateTickerMessage,
  validateKlineMessage,
} from '../utils/dataValidator';

// 验证 24 小时行情数据
const ticker = validateTicker24h(apiResponse);

// 验证 K 线数据
const kline = validateKlineArray(klineData);

// 验证 WebSocket 消息
const tickerMsg = validateTickerMessage(wsMessage);
const klineMsg = validateKlineMessage(wsMessage);
```

### 记录验证警告

```typescript
import { logValidationWarning, logValidationError } from '../utils/dataValidator';

// 记录警告（不中断执行）
if (!data.optionalField) {
  logValidationWarning('optionalField', data, '可选字段缺失');
}

// 记录错误
if (!data.requiredField) {
  logValidationError('requiredField', data, '必需字段缺失');
}
```

## 资源清理 (resourceCleanup.ts)

### 清理定时器

```typescript
import { clearTimer } from '../utils/resourceCleanup';

const timerId = setTimeout(() => {}, 1000);

// 组件卸载时清理
useEffect(() => {
  return () => {
    clearTimer(timerId);
  };
}, []);
```

### 关闭 WebSocket

```typescript
import { closeWebSocket } from '../utils/resourceCleanup';

const ws = new WebSocket(url);

// 组件卸载时清理
useEffect(() => {
  return () => {
    closeWebSocket(ws);
  };
}, []);
```

### 取消防抖/节流函数

```typescript
import { cancelDebouncedFunction } from '../utils/resourceCleanup';
import { debounce } from 'lodash';

const debouncedFn = debounce(() => {}, 300);

// 组件卸载时清理
useEffect(() => {
  return () => {
    cancelDebouncedFunction(debouncedFn);
  };
}, []);
```

### 销毁图表实例

```typescript
import { destroyChart } from '../utils/resourceCleanup';

const chart = createChart(container, options);

// 组件卸载时清理
useEffect(() => {
  return () => {
    destroyChart(chart);
  };
}, []);
```

## 最佳实践

### 1. 在服务层统一处理错误

```typescript
// binanceService.ts
async getMarkets(): Promise<MarketPair[]> {
  try {
    const response = await this.fetchWithTimeout(url);
    const data = await this.parseJSONResponse(response, '解析市场数据');
    const validated = validateArray(data, '市场数据', 1);
    return validated.map(this.transformData);
  } catch (error) {
    if (error instanceof BinanceError) {
      throw error;
    }
    handleNetworkError(error, '获取市场数据');
  }
}
```

### 2. 在组件中显示友好错误

```typescript
// Component.tsx
const [error, setError] = useState<string | null>(null);

useEffect(() => {
  async function loadData() {
    try {
      const data = await service.getData();
      setData(data);
    } catch (err) {
      const message = formatErrorForDisplay(err);
      setError(message);
    }
  }
  loadData();
}, []);
```

### 3. 组件卸载时清理资源

```typescript
useEffect(() => {
  const ws = createWebSocket();
  const timerId = setInterval(() => {}, 1000);
  const debouncedFn = debounce(() => {}, 300);

  return () => {
    closeWebSocket(ws);
    clearTimer(timerId);
    cancelDebouncedFunction(debouncedFn);
  };
}, []);
```

### 4. 验证所有外部数据

```typescript
// 验证 API 响应
const data = await response.json();
const validated = validateArray(data, 'API响应');

// 安全解析数字
validated.forEach(item => {
  const price = safeParseNumber(item.price, 0);
  const volume = safeParseNumber(item.volume, 0);
});
```

### 5. 记录错误日志

```typescript
try {
  // 操作
} catch (error) {
  if (error instanceof BinanceError) {
    error.logError(); // 自动记录详细信息
  } else {
    console.error('未预期的错误:', error);
  }
  throw error;
}
```

## 实际应用示例

查看以下文件了解完整的实现示例：

- `services/binanceService.ts` - API 错误处理
- `hooks/useBinanceMarket.ts` - Hook 错误处理
- `hooks/useBinanceWebSocket.ts` - WebSocket 错误处理和资源清理
- `components/trading/TradingChart.tsx` - 组件资源清理
