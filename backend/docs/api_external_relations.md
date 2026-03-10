# POST /api/v1/users/external-relations

批量操作 `external_users` 表：添加 uid 或绑定上下级关系。

---

## 请求

### 基本信息

| 项目           | 内容                                 |
|--------------|------------------------------------|
| 方法           | `POST`                             |
| 路径           | `/api/v1/users/external-relations` |
| 认证           | API Key                            |
| Content-Type | `application/json`                 |

### 请求头

| Header      | 说明                  |
|-------------|---------------------|
| `X-Api-Key` | 分配给外部系统的 API Key    |

### 请求体

| 字段                       | 类型      | 必填 | 说明                               |
|--------------------------|---------|----|----------------------------------|
| `relations`              | array   | ✅  | 记录列表，最多 500 条                    |
| `relations[].uid`        | integer | ✅  | uid                              |
| `relations[].parent_uid` | integer | ❌  | 父级 uid（可选，传了则绑定关系，不传则仅确认 uid 存在） |

```json
{
  "relations": [
    { "uid": 1834532727902109697, "parent_uid": 1849350353345101825 },
    { "uid": 1834785587485802497 },
    { "uid": 1836229337055813634, "parent_uid": 1834532727902109697 }
  ]
}
```

---

## 响应

### 成功 `200 OK`

每条记录单独返回处理结果，**不会因某条失败而影响其他条**。

| 字段                          | 类型      | 说明               |
|-----------------------------|---------|------------------|
| `success`                   | boolean | 固定为 `true`       |
| `data.total`                | integer | 总条数              |
| `data.succeeded`            | integer | 成功条数             |
| `data.failed`               | integer | 失败条数             |
| `data.results[].uid`        | integer | uid              |
| `data.results[].parent_uid` | integer | 父级 uid，未传时为 null |
| `data.results[].status`     | string  | `ok / error`     |
| `data.results[].message`    | string  | 失败原因，成功时为 null   |

```json
{
  "success": true,
  "data": {
    "total": 3,
    "succeeded": 2,
    "failed": 1,
    "results": [
      { "uid": 1834532727902109697, "parent_uid": 1849350353345101825, "status": "ok", "message": null },
      { "uid": 1834785587485802497, "parent_uid": null, "status": "ok", "message": null },
      { "uid": 9999999999999999999, "parent_uid": 1849350353345101825, "status": "error", "message": "UID not found" }
    ]
  }
}
```

---

### 每条记录的失败原因

| `message`                 | 原因                     |
|---------------------------|------------------------|
| `relation already exists` | uid 已有 parent_uid，拒绝覆盖 |

---

### 整体失败响应

| HTTP 状态码 | 场景                  | `message`                             |
|----------|---------------------|---------------------------------------|
| `400`    | relations 超过 500 条  | `relations must not exceed 500 items` |
| `401`    | API Key 不匹配         | `Invalid API key`                     |

---

## 业务规则

1. 只传 `uid`：upsert uid，已存在则跳过，始终返回 `ok`
2. 传 `uid` + `parent_uid`：upsert uid，upsert parent_uid，再绑定关系
   - `uid` 已有上级 → 报错 `relation already exists`，拒绝覆盖
3. 单次最多提交 **500 条**，超出返回 400
4. 每条记录独立处理，部分失败不影响其他条

---

## 鉴权说明

所有请求需在 Header 中携带：

```
X-Api-Key: your_api_key_here
```

Key 不匹配时返回 `401 Invalid API key`。
