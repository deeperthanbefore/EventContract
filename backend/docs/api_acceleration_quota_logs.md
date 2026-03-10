# 加速配额日志接口

## GET /api/v1/assets/acceleration-quota-logs

获取当前用户的加速配额变动日志，支持分页。

### 请求头

| 参数            | 类型     | 必填 | 说明             |
|---------------|--------|----|----------------|
| Authorization | string | 是  | Bearer {token} |

### 请求参数（Query）

| 参数    | 类型  | 必填 | 默认值 | 说明              |
|-------|-----|----|-----|-----------------|
| page  | int | 否  | 1   | 页码，最小值 1        |
| limit | int | 否  | 20  | 每页数量，范围 1 ~ 100 |

### 响应结构

```json
{
  "success": true,
  "data": {
    "total": 2,
    "items": [
      {
        "trade_type": 0,
        "trade_item": 15,
        "value": "100.000000000000000000",
        "title": "Insurance compensation acceleration quota",
        "created_at": "2026-03-01T10:30:00"
      },
      {
        "trade_type": 1,
        "trade_item": 16,
        "value": "50.000000000000000000",
        "title": "Daily release deduction",
        "created_at": "2026-03-01T03:00:00"
      }
    ]
  }
}
```

### 响应字段说明

| 字段         | 类型     | 说明                 |
|------------|--------|--------------------|
| total      | int    | 总记录数               |
| items      | array  | 日志列表               |
| trade_type | int    | 交易类型：0 = 收入，1 = 支出 |
| trade_item | int    | 交易项目编号             |
| value      | string | 变动金额（高精度字符串）       |
| title      | string | 交易标题说明             |
| created_at | string | 创建时间（ISO 8601 格式）  |

### 错误响应

| HTTP 状态码 | 错误码            | 说明            |
|----------|----------------|---------------|
| 401      | UNAUTHORIZED   | 未认证或 Token 过期 |
| 500      | DATABASE_ERROR | 服务器内部错误       |
