# EventContract Backend 架构文档

## 一、项目概述

EventContract 是一个 DeFi 混合交易平台，集合约交易、多级分销奖励、算力收益、保险赔付于一体。

**技术栈**：FastAPI + SQLAlchemy (async) + PostgreSQL + Celery + Redis

---

## 二、目录结构

```
backend/
├── main.py                  # FastAPI 应用入口，lifespan 管理
├── config.py                # 环境变量配置
├── database.py              # 异步数据库引擎与会话工厂
├── celery_app.py            # Celery 配置 + 定时任务调度
├── redis_client.py          # Redis 客户端
│
├── api/v1/                  # API 路由层
│   ├── auth.py              # 登录/注册/Token
│   ├── users.py             # 用户管理、邀请、投资
│   ├── assets.py            # 余额、充提、闪兑
│   ├── positions.py         # 下单、持仓查询
│   ├── market.py            # 行情、K 线、实时价格流
│   ├── financing.py         # 理财产品
│   ├── insurance_wallet.py  # 保险钱包
│   ├── ai_prediction.py     # AI 预测
│   ├── messages.py          # 站内消息
│   ├── coin_info.py         # 币种信息
│   ├── data_dictionary.py   # 动态配置
│   ├── price_targets.py     # 价格目标
│   ├── exchange_rate.py     # 汇率
│   └── admin_*.py           # 21 个管理后台路由
│
├── models/                  # SQLAlchemy ORM 模型（37 个）
├── services/                # 业务逻辑层（26 个）
├── tasks/                   # Celery 异步任务（7 个模块）
├── schemas/                 # Pydantic 数据验证模型
├── middleware/              # 中间件（CORS / 异常 / 限流）
├── utils/                   # 工具函数（常量、JWT、加密、日志）
├── alembic/versions/        # 数据库迁移脚本（47 个版本）
├── scripts/                 # 运维脚本
├── tests/                   # 单元测试与集成测试
└── docs/                    # 文档
```

---

## 三、分层架构

```
┌───────────────────────────────┐
│  API 层 (FastAPI Routers)     │  ← HTTP 请求入口
├───────────────────────────────┤
│  Schema 层 (Pydantic)         │  ← 请求/响应数据验证
├───────────────────────────────┤
│  Service 层 (Business Logic)  │  ← 业务逻辑
├───────────────────────────────┤
│  Model 层 (SQLAlchemy ORM)    │  ← 数据库访问
├───────────────────────────────┤
│  Database (PostgreSQL 16)     │  ← 数据持久化
└───────────────────────────────┘

异步任务层
├── Celery Beat    → 定时调度（RedBeat 存储状态到 Redis DB3）
├── Celery Worker  → 任务执行（3 个专用队列）
└── Redis          → 任务队列 + 缓存 + Pub/Sub
```

---

## 四、Redis 多库分配

| DB | 用途                      |
|----|-------------------------|
| 0  | Celery Broker（任务队列）     |
| 1  | 通用缓存（TTL 86400s）        |
| 2  | Price Engine 交互（价格订阅计数） |
| 3  | RedBeat 调度状态            |

---

## 五、数据库模型（37 个）

### 用户相关

| 模型                  | 表名                     | 说明                               |
|---------------------|------------------------|----------------------------------|
| User                | users                  | 用户核心，支持多级邀请                      |
| UserBalance         | user_balances          | 多链多币种余额，含 release_frozen_balance |
| UserBalanceLog      | user_balance_logs      | 余额变动流水                           |
| UserStatistics      | user_statistics        | 个人/团队业绩统计                        |
| UserPowerWallet     | user_power_wallet      | 算力钱包（等级、收益、加速额度）                 |
| UserPowerWalletLog  | user_power_wallet_logs | 算力变动日志                           |
| UserInsuranceWallet | user_insurance_wallet  | 保险钱包                             |

### 团队与分销

| 模型                      | 表名                        | 说明                        |
|-------------------------|---------------------------|---------------------------|
| TeamPath                | team_paths                | 祖先链路径（`/1/5/10/` 格式）      |
| TeamRelation            | team_relations            | 多对多关系快照（level=1 直推，2 间推…） |
| TeamLevelParam          | team_level_params         | 团队等级升级条件与奖励比例             |
| DistributionHandleQueue | distribution_handle_queue | 分销处理队列                    |

### 交易与持仓

| 模型              | 表名                 | 说明                               |
|-----------------|--------------------|----------------------------------|
| Position        | positions          | 持仓（LONG/SHORT，状态：ACTIVE/SETTLED） |
| PriceSnapshot   | price_snapshots    | 开仓时点价格快照                         |
| PriceTarget     | price_targets      | 用户设置的价格目标                        |
| FlashSwapRecord | flash_swap_records | 闪兑记录                             |
| CoinInfo        | coin_info          | 币种基础信息                           |

### 理财与投资

| 模型               | 表名                 | 说明        |
|------------------|--------------------|-----------|
| FinancingProduct | financing_products | 理财产品定义    |
| MemberFinancing  | member_financing   | 用户持有的理财记录 |
| UserInvestment   | user_investments   | 用户算力投资记录  |

### 保险

| 模型               | 表名                  | 说明      |
|------------------|---------------------|---------|
| InsurancePool    | insurance_pool      | 保险资金池   |
| InsurancePoolLog | insurance_pool_logs | 保险池变动日志 |

### 参数配置

| 模型                 | 表名                    | 说明       |
|--------------------|-----------------------|----------|
| PowerParams        | power_params          | 算力产出参数   |
| PowerLevelParams   | power_level_params    | 算力等级升级条件 |
| PowerReleaseParams | power_release_params  | 算力释放比例参数 |
| SlippageConfig     | slippage_configs      | 滑点配置     |
| DataDictionary     | data_dictionary       | 动态配置键值对  |
| AIPredictionConfig | ai_prediction_configs | AI 预测配置  |

### 其他

| 模型                            | 表名               | 说明          |
|-------------------------------|------------------|-------------|
| Admin                         | admins           | 后台管理员       |
| RechargeRecord                | recharge_records | 充值记录        |
| WithdrawRecord                | withdraw_records | 提现记录        |
| Message / MessageCategory     | messages         | 站内消息        |
| AIPredictionPrivilegePurchase | -                | AI 特权购买记录   |
| AIPredictionAPICall           | -                | AI API 调用日志 |

---

## 六、Service 服务层（26 个）

### 核心业务

| Service                   | 职责                      |
|---------------------------|-------------------------|
| BalanceService            | 余额增减、冻结/解冻，所有操作写流水日志    |
| PositionService           | 持仓创建、验证、结算时间计算          |
| SettlementService         | 持仓结算、盈亏计算、触发分销队列        |
| DistributionHandleService | 分销队列处理、等级奖励、流水解冻        |
| InsuranceWalletService    | 保险钱包赔付逻辑                |
| UserService               | 用户创建、邀请关系绑定、TeamPath 构建 |
| AuthService               | 钱包签名验证、JWT 生成/验证        |

### 价格数据（多源路由）

| Service                   | 数据源                     |
|---------------------------|-------------------------|
| PriceService              | 聚合路由，缓存优先（Redis 2s TTL） |
| BinanceService            | 加密货币现货/合约价格             |
| CoinGeckoService          | 通用加密货币（24h 缓存）          |
| TiingoService             | 贵金属、原油、外汇               |
| TradingViewService        | 全球股票指数（日经、恒生）           |
| KlineMixingService        | K 线多源混合                 |
| MarketSubscriptionService | Redis Pub/Sub 市场订阅管理    |

### 配置与工具

| Service                 | 职责             |
|-------------------------|----------------|
| DataDictionaryService   | 动态配置读写（无需重启生效） |
| SlippageService         | 按仓位类型和金额计算滑点   |
| PrecisionService        | Decimal 精度标准化  |
| PowerParamsService      | 算力产出参数管理       |
| PowerLevelParamsService | 算力等级参数管理       |
| AIPredictionService     | AI 预测配置与特权管理   |
| PriceTargetService      | 用户价格目标管理       |
| AdminAuthService        | 管理员认证          |

---

## 七、Celery 任务（7 个模块）

| 任务                                  | 触发时机                      | 队列           | 说明           |
|-------------------------------------|---------------------------|--------------|--------------|
| `settle_position_task`              | 下单时调度（延迟执行）               | settlement   | 持仓到期结算       |
| `scan_pending_settlements_task`     | 启动时 + 定期                  | settlement   | 扫描兜底未结算持仓    |
| `distribution_handle_task`          | 每 10 秒                    | distribution | 批量处理分销奖励队列   |
| `block_interval_scan_task`          | 每 10 秒                    | default      | 区块链事件扫描      |
| `settle_member_financing_daily`     | 每天 3 次（UTC+8: 0/8/16 点）   | default      | 理财每日收益结算     |
| `increase_insurance_pool_task`      | 每小时整点                     | default      | 保险池随机递增      |
| `schedule_free_ai_prediction_tasks` | 每天 00:00 UTC              | default      | 调度免费 AI 预测发布 |
| `power_yield_task`                  | 每天 00:00 UTC+8（UTC 16:00） | default      | 算力钱包每日产出     |
| `update_unx_price_task`             | 每 5 秒                     | default      | TAKER 价格更新   |

### Celery 队列配置

| 队列           | 用途          | 优先级支持     |
|--------------|-------------|-----------|
| default      | 普通任务        | 否         |
| settlement   | 持仓结算（时效要求高） | 是（max=10） |
| distribution | 分销奖励处理      | 是（max=10） |

---

## 八、中间件

| 中间件                    | 功能                              |
|------------------------|---------------------------------|
| CORSMiddleware         | 跨域处理，支持凭证                       |
| ErrorHandlerMiddleware | 全局异常捕获，统一错误响应格式                 |
| RateLimitMiddleware    | 基于 Redis 的 IP 级速率限制（默认 60 次/分钟） |

---

## 九、核心业务流程

### 9.1 用户注册/登录

```
1. 前端钱包签名（eth_account）
2. POST /auth/login（wallet_address + signature + message）
3. 后端验证签名 → 查询或创建用户
4. 新用户：创建 TeamPath、UserStatistics、UserPowerWallet
5. 有邀请码：建立 TeamPath 祖先链，写入 DistributionHandleQueue（type=0）
6. 返回 JWT Token（HS256，24h）
```

### 9.2 持仓结算

```
1. POST /positions（下单）
   → 冻结金额 → 创建快照 → 调度 settle_position_task
2. 到达结算时间：settle_position_task 执行
   → 获取平仓价格 → 计算盈亏 → 解冻余额
   → 写入 DistributionHandleQueue（type=1）
   → 保险赔付（如启用）
3. distribution_handle_task（10s 内）
   → 更新业绩统计 → 更新团队等级
   → 计算并发放级差奖励
```

### 9.3 分销奖励

```
队列类型：注册(0) / 下单(1) / 充值(2) / 申购基金(3)

处理流程：
1. 解析 all_parent_id 祖先链
2. 更新各级 direct_count / indirect_count / team_count
3. 遍历祖先，按 team_level / power_level 计算差值奖励
4. L4+ 触发平级/超越奖励（3 代：5% / 3% / 2%）
5. 写入 UserBalanceLog，更新余额
```

### 9.4 算力产出

```
每天 00:00 UTC+8 触发 power_yield_task：
1. 遍历所有 effective_status=1 的算力钱包
2. 按 PowerReleaseParams 计算日产出
3. AMA 产出 = 算力值 × 日释放比例 ÷ AMA 当前价格
4. 70% 可用余额 + 30% 冻结余额
5. 累计收益 >= 总投资 × 3 时 effective_status → 0（出局）
6. 触发上级算力奖励（compute_power_team_reward）
```

---

## 十、数据精度规范

| 类型   | 精度              | 字段示例                    |
|------|-----------------|-------------------------|
| 余额   | DECIMAL(36, 18) | balance, frozen_balance |
| 价格   | DECIMAL(20, 8)  | open_price, close_price |
| 比例   | DECIMAL(10, 10) | slippage_ratio          |
| 奖励比例 | DECIMAL(15, 2)  | reward_ratio            |

所有金额计算均使用 `ROUND_DOWN`（向下取整），防止超发。

---

## 十一、安全机制

| 机制     | 实现                               |
|--------|----------------------------------|
| 身份认证   | 钱包签名（eth-account）+ JWT HS256     |
| 接口鉴权   | `Depends(get_current_user)` 依赖注入 |
| 并发安全   | 余额操作使用行级锁（`for_update=True`）     |
| 幂等性    | 结算任务使用 Redis 分布式锁                |
| SQL 注入 | SQLAlchemy 参数化查询                 |
| 速率限制   | RateLimitMiddleware（Redis 计数）    |
| 数据加密   | AES 加密（aes_encryption.py）        |

---

## 十二、动态配置（DataDictionary）

关键配置项（无需重启即可修改）：

| 配置键                             | 说明                  |
|---------------------------------|---------------------|
| AMA_CURRENT_PRICE               | AMA 当前价格（算力产出计算用）   |
| POWER_OUTPUT_INTO_BALANCE_RATIO | 算力产出中可用余额比例（默认 0.7） |
| REGISTER_GIFT_AMOUNT            | 注册赠送 AMA 数量（默认 6）   |
| INSURANCE_COMPENSATE_RATIO      | 保险赔付比例（默认 0.9）      |
| INSURANCE_INVESTMENT_RATIO      | 赔付转投资比例（默认 0.2）     |

---

## 十三、相关文档

- [上下级关系与级差奖励设计](./team_reward_design.md)
