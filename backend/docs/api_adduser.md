# POST /api/v1/users/adduser

通过 UniLive authCode 验证用户身份，绑定钱包地址。

---

## 请求

### 基本信息

| 项目           | 内容                      |
|--------------|-------------------------|
| 方法           | `POST`                  |
| 路径           | `/api/v1/users/adduser` |
| 认证           | API Key                 |
| Content-Type | `application/json`      |

### 请求头

| Header      | 说明               |
|-------------|------------------|
| `X-Api-Key` | 分配给外部系统的 API Key |

### 请求体

| 字段        | 类型     | 必填 | 说明                            |
|-----------|--------|----|-------------------------------|
| `token`   | string | ✅  | 用户 authCode（由 UniLive APP 提供） |
| `address` | string | ✅  | 钱包地址                          |

```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "address": "0xAbC1234567890dEF1234567890abcdef12345678"
}
```

---

## 响应

### 成功 `200 OK`

| 字段                    | 类型      | 说明              |
|-----------------------|---------|-----------------|
| `success`             | boolean | 固定为 `true`      |
| `data.uid`            | integer | UniLive 用户 UID  |
| `data.wallet_address` | string  | 已绑定的钱包地址        |

```json
{
  "success": true,
  "data": {
    "uid": 1834532727902109697,
    "wallet_address": "0xAbC1234567890dEF1234567890abcdef12345678"
  }
}
```

---

### 失败响应

所有失败响应体格式统一如下：

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "<错误信息>",
    "details": null
  }
}
```

| HTTP 状态码 | 场景              | `message`                                      |
|----------|-----------------|------------------------------------------------|
| `400`    | authCode 无效或已过期 | `Invalid or expired token`                     |
| `400`    | UID 不在系统中（未预导入） | `UID not found`                                |
| `400`    | 钱包地址已被其他用户绑定    | `Address already registered`                   |
| `502`    | UniLive 上游接口异常  | `Failed to verify token with upstream service` |

---

## 业务流程

```
传入 token + address
        │
        ▼
调用 UniLive GET /uc/applet/user/info
Header: X-Token: <token>
        │
        ├─ 失败 / uid 为空 ──────────────► 400 Invalid or expired token
        │
        ▼
查询 external_users WHERE uid = <uid>
        │
        ├─ 不存在 ───────────────────────► 400 UID not found
        │
        ▼
检查 address 是否被其他 uid 绑定
        │
        ├─ 已绑定 ───────────────────────► 400 Address already registered
        │
        ▼
更新 wallet_address，返回 { uid, wallet_address }
```
