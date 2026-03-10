# 开发注意事项

## React StrictMode 双重渲染

### 现象
在开发环境中，你可能会注意到某些 API 请求被调用了 2 次。例如：
- 进入 `/trade` 页面时，`/api/v3/ticker/24hr` 请求会被调用 2 次

### 原因
这是 React 18 的 `StrictMode` 的**预期行为**，不是 bug。

在 `src/main.tsx` 中，我们的应用被包裹在 `<StrictMode>` 中：

```tsx
<StrictMode>
  <WalletProvider>
    <App />
  </WalletProvider>
</StrictMode>
```

在开发模式下，StrictMode 会：
1. **双重调用** `useEffect` 和其他副作用
2. **双重调用** 组件渲染函数
3. 帮助发现不安全的副作用和潜在的内存泄漏

### 影响
- **开发环境**：API 请求会被调用 2 次
- **生产环境**：StrictMode 不会生效，API 请求只会被调用 1 次

### 验证方法
如果你想验证生产环境的行为，可以临时注释掉 StrictMode：

```tsx
// 临时移除 StrictMode 进行测试
createRoot(document.getElementById('root')!).render(
  // <StrictMode>
    <WalletProvider>
      <App />
    </WalletProvider>
  // </StrictMode>
)
```

**注意**：测试完成后记得恢复 StrictMode，它能帮助我们发现潜在问题。

## 常见的 StrictMode 问题

### 1. useEffect 双重执行

**问题代码**：
```tsx
useEffect(() => {
  fetchData(); // 会被调用 2 次
}, []);
```

**解决方案**：
这是正常的！确保你的副作用是幂等的（多次调用不会产生问题）。

### 2. 依赖项导致的无限循环

**问题代码**：
```tsx
const [data, setData] = useState(null);

const loadData = useCallback(async () => {
  const result = await fetchData();
  setData(result);
}, [data]); // ❌ 依赖 data 导致循环

useEffect(() => {
  loadData();
}, [loadData]);
```

**解决方案**：
```tsx
const loadData = useCallback(async () => {
  const result = await fetchData();
  setData(result);
}, []); // ✅ 移除不必要的依赖

// 或者使用函数式更新
const loadData = useCallback(async () => {
  const result = await fetchData();
  setData(prev => {
    // 基于 prev 进行更新
    return result;
  });
}, []);
```

## 性能优化建议

### 1. 使用 React.memo 避免不必要的重新渲染

```tsx
const ExpensiveComponent = memo(({ data }) => {
  // 只有 data 变化时才重新渲染
  return <div>{data}</div>;
});
```

### 2. 使用 useMemo 缓存计算结果

```tsx
const expensiveValue = useMemo(() => {
  return computeExpensiveValue(data);
}, [data]);
```

### 3. 使用 useCallback 缓存函数

```tsx
const handleClick = useCallback(() => {
  doSomething(id);
}, [id]);
```

## API 请求优化

### 1. 避免重复请求

使用 ref 来跟踪请求状态：

```tsx
const isLoadingRef = useRef(false);

const loadData = useCallback(async () => {
  if (isLoadingRef.current) {
    console.log('请求进行中，跳过');
    return;
  }
  
  isLoadingRef.current = true;
  try {
    const data = await fetchData();
    setData(data);
  } finally {
    isLoadingRef.current = false;
  }
}, []);
```

### 2. 请求去重

对于相同的请求，可以缓存 Promise：

```tsx
const requestCache = new Map();

async function fetchWithCache(url) {
  if (requestCache.has(url)) {
    return requestCache.get(url);
  }
  
  const promise = fetch(url).then(r => r.json());
  requestCache.set(url, promise);
  
  try {
    return await promise;
  } finally {
    // 请求完成后清除缓存
    setTimeout(() => requestCache.delete(url), 5000);
  }
}
```

### 3. 使用 AbortController 取消请求

```tsx
useEffect(() => {
  const controller = new AbortController();
  
  fetch(url, { signal: controller.signal })
    .then(r => r.json())
    .then(setData)
    .catch(err => {
      if (err.name !== 'AbortError') {
        console.error(err);
      }
    });
  
  return () => {
    controller.abort(); // 组件卸载时取消请求
  };
}, [url]);
```

## 调试技巧

### 1. 添加日志追踪渲染

```tsx
useEffect(() => {
  console.log('[ComponentName] 组件挂载');
  return () => {
    console.log('[ComponentName] 组件卸载');
  };
}, []);

useEffect(() => {
  console.log('[ComponentName] 依赖项变化:', { dep1, dep2 });
}, [dep1, dep2]);
```

### 2. 使用 React DevTools

- 安装 React DevTools 浏览器扩展
- 使用 Profiler 标签分析性能
- 使用 Components 标签查看组件树和 props

### 3. 使用 Chrome DevTools

- Network 标签：查看网络请求
- Performance 标签：分析性能瓶颈
- Memory 标签：检查内存泄漏

## 参考资料

- [React StrictMode 文档](https://react.dev/reference/react/StrictMode)
- [React Hooks 最佳实践](https://react.dev/learn/reusing-logic-with-custom-hooks)
- [性能优化指南](https://react.dev/learn/render-and-commit)
