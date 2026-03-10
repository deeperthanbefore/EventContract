# 提币 API 文档

## 一、用户提币申请

### `POST /api/v1/users/withdraw/apply`

用户申请提币，支持 USDT 和 TAKER。申请后金额被冻结，等待管理员审核。

**Headers**

| 字段            | 值                     |
|---------------|-----------------------|
| Authorization | Bearer {access_token} |

**Request Body**

| 字段           | 类型     | 必填 | 说明                            |
|--------------|--------|----|-------------------------------|
| quantity     | string | 是  | 提币数量（字符串，保持精度）                |
| token_symbol | string | 否  | 币种，`USDT` 或 `TAKER`，默认 `USDT` |

**示例请求**

```json
{
  "quantity": "100",
  "token_symbol": "USDT"
}
```

**成功响应** `200`

```json
{
  "success": true,
  "data": {
    "record_id": 42
  }
}
```

**业务规则**

| 币种    | 最小提币数量    | 手续费      | 实际到账          |
|-------|-----------|----------|---------------|
| USDT  | 10 USDT   | 1 USDT   | quantity - 1  |
| TAKER | 100 TAKER | 50 TAKER | quantity - 50 |

**错误场景**

| HTTP 状态码 | 错误码                 | 说明               |
|----------|---------------------|------------------|
| 400      | INVALID_PARAMS      | 币种不支持 / 低于最小提币数量 |
| 400      | INTERNAL_ERROR      | 余额不足             |
| 429      | RATE_LIMIT_EXCEEDED | 重复提交，请稍后重试       |

---

## 二、管理员提现记录列表

### `GET /api/v1/admin/withdraw-records`

分页查询提现记录，支持按钱包地址、币种、审核状态筛选。

**Headers**

| 字段            | 值                           |
|---------------|-----------------------------|
| Authorization | Bearer {admin_access_token} |

**Query 参数**

| 字段             | 类型     | 必填 | 说明                    |
|----------------|--------|----|-----------------------|
| page           | int    | 否  | 页码，默认 1               |
| limit          | int    | 否  | 每页数量，默认 20，最大 100     |
| wallet_address | string | 否  | 钱包地址模糊搜索              |
| token_symbol   | string | 否  | 币种筛选：`USDT` 或 `TAKER` |
| audit_status   | int    | 否  | 审核状态：0=申请中 1=通过 2=未通过 |

**成功响应** `200`

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": 42,
        "user_id": 10,
        "user_wallet_address": "0xAbC...123",
        "address": "0xAbC...123",
        "token_symbol": "USDT",
        "value": "100.000000",
        "poundage": "1.000000",
        "actual_value": "99.000000",
        "audit_status": 0,
        "failed_reason": null,
        "arrived_time": null,
        "created_at": "2026-03-01T12:00:00"
      }
    ],
    "total": 1,
    "page": 1,
    "limit": 20
  }
}
```

---

## 三、管理员审核提现

### `POST /api/v1/admin/withdraw-records/audit`

审核通过后调用 WithdrawContract 合约链上转币，拒绝则退回冻结金额。

**Headers**

| 字段            | 值                           |
|---------------|-----------------------------|
| Authorization | Bearer {admin_access_token} |

**Request Body**

| 字段            | 类型     | 必填 | 说明          |
|---------------|--------|----|-------------|
| id            | int    | 是  | 提现记录 ID     |
| audit_status  | int    | 是  | 1=通过 2=拒绝   |
| reject_reason | string | 否  | 拒绝原因（拒绝时必填） |

**审核通过示例**

```json
{
  "id": 42,
  "audit_status": 1
}
```

**审核拒绝示例**

```json
{
  "id": 42,
  "audit_status": 2,
  "reject_reason": "地址格式不正确"
}
```

**成功响应** `200`

```json
{
  "success": true,
  "data": {
    "id": 42,
    "audit_status": 1
  }
}
```

**错误场景**

| HTTP 状态码 | 错误码              | 说明         |
|----------|------------------|------------|
| 200      | NOT_FOUND        | 提现记录不存在    |
| 200      | OPERATION_FAILED | 已审核，请勿重复操作 |
| 200      | INTERNAL_ERROR   | 合约调用失败     |

---

## 四、提币流程

```
用户申请提币
  │
  ├─ 校验币种 / 最小数量 / 余额
  ├─ 冻结余额（frozen_balance += quantity）
  ├─ 写入提现记录（audit_status=0）
  │
  ▼
管理员审核
  │
  ├─ 通过（audit_status=1）
  │    ├─ 调用 WithdrawContract.withdrawUsdt / withdrawTaker
  │    │   （传 record.value 总额，合约内部扣手续费后转给用户）
  │    │   （record.id 作为 orderId 防重放）
  │    ├─ 保存 tx_hash
  │    ├─ 解冻余额（frozen_balance -= value）
  │    └─ 扣减余额（balance -= value）
  │
  └─ 拒绝（audit_status=2）
       ├─ 解冻余额（frozen_balance -= value）
       └─ 记录拒绝原因
```
