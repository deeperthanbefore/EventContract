# 汇率 API 测试总结

## 问题背景

在实现 SPEC `coingecko-redis-cache` 时，最初设计使用币安 API 获取 USDT/CNY 汇率：
```python
price = await binance_service.get_current_price("USDTCNY")
```

但实际运行时发现币安 API 返回错误：
```
Binance API returned status 400: {"code":-1121,"msg":"Invalid symbol."}
```

**根本原因**：币安 API 不支持 `USDTCNY` 交易对。

## 解决方案

改用 **CoinGecko API** 获取 USDT 的 CNY 价格：
```python
# CoinGecko API 端点
https://api.coingecko.com/api/v3/simple/price?ids=tether&vs_currencies=cny

# 响应示例
{"tether": {"cny": 7.1}}
```

## 测试改进

为了避免类似问题，添加了三类测试：

### 1. 单元测试（Mock）- `TestExchangeRateAPI`
使用 mock 测试各种场景，确保代码逻辑正确：
- ✅ 成功获取汇率
- ✅ API 失败时返回默认汇率
- ✅ 价格数据不可用时的处理
- ✅ 缓存命中/未命中
- ✅ Redis 不可用时的降级
- ✅ 响应格式验证
- ✅ 缓存 TTL 验证

### 2. 集成测试（真实 API）- `TestExchangeRateIntegration`
**关键改进**：直接调用真实的外部 API，验证 API 是否真的可用：

```python
@pytest.mark.asyncio
async def test_coingecko_api_real_call(self):
    """测试 CoinGecko API 真实调用"""
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": "tether", "vs_currencies": "cny"}
        )
        # 验证响应格式和汇率值合理性
```

**测试结果**：
```
✅ CoinGecko API 测试通过，当前 USDT/CNY 汇率: 7.1
✅ 汇率端点测试通过，当前 USDT/CNY 汇率: 7.1
```

### 3. API 验证测试 - `TestBinanceAPIValidation`
**关键改进**：验证为什么不使用币安 API，记录币安 API 的限制：

```python
@pytest.mark.asyncio
async def test_binance_usdtcny_not_supported(self):
    """验证币安 API 不支持 USDTCNY 交易对"""
    # 调用币安 API，预期返回 400 错误
```

**测试结果**：
```
✅ 确认币安 API 不支持 USDTCNY 交易对

币安 API 交易对支持情况：
  BTCUSDT: ✅ 支持（价格: 86416.17000000）
  ETHUSDT: ✅ 支持（价格: 2836.23000000）
  USDTCNY: ❌ 不支持（状态码: 400）
  BUSDUSDT: ✅ 支持（价格: 1.00030000）
```

## 测试覆盖

| 测试类型 | 测试数量 | 通过率 | 说明 |
|---------|---------|--------|------|
| 单元测试（Mock） | 8 | 100% | 测试代码逻辑 |
| 集成测试（真实 API） | 2 | 100% | 验证 CoinGecko API 可用 |
| API 验证测试 | 2 | 100% | 记录币安 API 限制 |
| **总计** | **12** | **100%** | - |

## 经验教训

### ❌ 之前的问题
- **仅使用 mock 测试**：所有测试都 mock 了外部 API，没有验证真实 API 是否支持
- **假设 API 可用**：假设币安支持 USDTCNY 交易对，但实际不支持
- **发现问题太晚**：直到生产环境运行时才发现问题

### ✅ 改进后的做法
- **添加集成测试**：直接调用真实 API，验证可用性
- **验证 API 限制**：明确记录为什么不使用某个 API
- **合理性检查**：验证返回的汇率值在合理范围内（5-10 之间）
- **文档化决策**：在测试中记录技术选型的原因

## 运行测试

```bash
# 运行所有汇率测试
docker compose exec -T backend pytest tests/test_api/test_exchange_rate.py -v

# 仅运行集成测试（真实 API）
docker compose exec -T backend pytest tests/test_api/test_exchange_rate.py::TestExchangeRateIntegration -v -s

# 仅运行 API 验证测试
docker compose exec -T backend pytest tests/test_api/test_exchange_rate.py::TestBinanceAPIValidation -v -s
```

## 未来建议

1. **对所有外部 API 添加集成测试**：不仅仅是汇率 API，所有依赖外部服务的功能都应该有真实 API 调用测试
2. **定期运行集成测试**：在 CI/CD 中定期运行，及时发现 API 变更
3. **监控 API 可用性**：在生产环境监控外部 API 的成功率和响应时间
4. **备用方案**：为关键的外部 API 准备备用数据源

## 相关文件

- `backend/api/v1/exchange_rate.py` - 汇率 API 端点实现
- `backend/tests/test_api/test_exchange_rate.py` - 汇率 API 测试
- `.kiro/specs/coingecko-redis-cache/` - SPEC 文档
