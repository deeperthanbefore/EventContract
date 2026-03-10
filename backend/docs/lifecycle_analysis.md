# 用户生命周期完整分析

> 基于代码：`services/user_service.py`、`services/distribution_handle_service.py`、
> `tasks/power_yield_tasks.py` 及相关 models。
> 当前日期：2026-03-04

---

## 目录

1. [用户注册与关系绑定](#一用户注册与关系绑定)
2. [注册后的异步处理](#二注册后的异步处理)
3. [两套等级体系概览](#三两套等级体系概览)
4. [交易（下单）后的完整流程](#四交易下单后的完整流程)
5. [购买算力后的完整流程](#五购买算力后的完整流程)
6. [算力每日产出（出矿）流程](#六算力每日产出出矿流程)
7. [等级升降规则详解](#七等级升降规则详解)
8. [奖励分配总览](#八奖励分配总览)
9. [数据状态变化速查表](#九数据状态变化速查表)

---

## 一、用户注册与关系绑定

### 1.1 同步部分（HTTP 请求内完成）

```
用户提交钱包签名
      │
      ▼
① 验证签名有效性
      │
      ▼
② 创建 User 记录
   - wallet_address（强制小写）
   - user_level = 0
   - user_level_type = 0
   - referrer_id = NULL（暂时）
      │
      ▼
③ 发放注册奖励（REGISTER_GIFT）
   - 默认 6 TAKER token 写入余额
      │
      ▼
④ 创建 UserStatistics（全零）
   - personal_value = "0.000000"
   - team_value     = "0.000000"
   - direct_count   = 0
   - indirect_count = 0
   - team_count     = 0
      │
      ▼
⑤ 创建 UserPowerWallet（全零）
   - value             = 0
   - level             = 0
   - effective_status  = 0    ← 未激活
   - total_income      = 0
   - acceleration_quota= 0
      │
      ▼
⑥ 有邀请码？
   ├─ 是 →
   │    a. 验证邀请人存在
   │    b. 设置 user.referrer_id = inviter_id
   │    c. 构建祖先链：
   │         若邀请人无 TeamPath：
   │           all_parent_id = "/" + inviter_id + "/"
   │         若邀请人有 TeamPath（路径="/5/1/"）：
   │           all_parent_id = "/" + inviter_id + "/5/1/"
   │           → 例："/10/5/1/"（直接父在最前）
   │    d. 创建 TeamPath（user_id, parent_id, all_parent_id）
   │    e. 入队 DistributionHandleQueue(type=REGISTER, source_id=new_user.id)
   │
   └─ 否 → 无 TeamPath，无分销关系，用户独立存在
```

### 1.2 关系绑定数据示意

```
注册前：A(id=1) → B(id=5) → C(id=10)

新用户 D(id=20) 使用 C 的邀请码注册：

TeamPath:
  D.parent_id     = 10
  D.all_parent_id = "/10/5/1/"
                     ↑  ↑  ↑
                   直接父 祖父 曾祖父

User:
  D.referrer_id = 10
```

---

## 二、注册后的异步处理

Celery Beat 每 **10 秒**扫描 `distribution_handle_queue` 中 `handle_status=0` 的记录。

### 2.1 REGISTER 队列处理

```python
# 解析 all_parent_id = "/10/5/1/"
ids = ["10", "5", "1"]   # i=0 直接父, i=1 祖父, i=2 曾祖父

for i, parent_id in enumerate(ids):
    ① 更新该上级的 UserStatistics
       if i == 0:  parent.direct_count  += 1   ← C 的直推 +1
       if i == 1:  parent.indirect_count += 1   ← B 的间推 +1
       parent.team_count += 1                   ← 所有上级 team_count +1

    ② 创建 TeamRelation
       TeamRelation(user_id=parent_id, subordinate_id=D.id, level=i+1)
       # C↔D: level=1  B↔D: level=2  A↔D: level=3
```

### 2.2 处理后状态

| 字段                      | A(id=1) | B(id=5) | C(id=10) |
|-------------------------|---------|---------|----------|
| `direct_count` 变化       | +0      | +0      | **+1**   |
| `indirect_count` 变化     | +0      | **+1**  | +0       |
| `team_count` 变化         | **+1**  | **+1**  | **+1**   |
| `TeamRelation.level` (与D) | 3       | 2       | 1        |

---

## 三、两套等级体系概览

```
┌────────────────────────────────────────────────────────────┐
│            团队等级（user_level）                              │
│  触发：订单结算                                                 │
│  依据：personal_value（个人业绩）+ team_value（团队业绩）           │
│  奖励：极差奖励 TEAM_REWARD + 平级奖励 FLAT_REWARD               │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│            算力等级（power.level）                              │
│  触发：算力每日产出时                                             │
│  依据：personal_power + team_power + 直推合格分支数              │
│  奖励：算力极差奖励 TEAM_REWARD + 算力平级/超越 FLAT_REWARD        │
│  特有：出局机制（total_income >= deposit × 3）                  │
└────────────────────────────────────────────────────────────┘

两套体系完全独立，互不影响。
```

---

## 四、交易（下单）后的完整流程

订单结算时，写入 `DistributionHandleQueue(type=CREATE_ORDER, source_id=position.id)`，
异步由 `handle_order()` 处理。

### 4.1 完整时序图

```
订单结算写入队列
      │
      ▼
handle_order(position_id)
      │
      ├─① update_user_statistics(user_id, position.amount)
      │      ├─ user.personal_value += amount   （个人业绩）
      │      ├─ _release_frozen_by_flow()         （流水解冻）
      │      └─ 遍历 all_parent_id：
      │           parent.team_value += amount    （团队业绩）
      │
      ├─② update_team_level(user)
      │      重新评估 user 自己的团队等级
      │
      ├─③ update_team_level_recursive(user_id)
      │      遍历 all_parent_id，逐一重新评估每个上级的团队等级
      │
      └─④ compute_team_reward(user_id, amount, order_id)
             查找第一个 user_level >= 1 的上级
             → compute_level_reward() 递归计算极差+平级奖励
```

### 4.2 个人业绩 & 流水解冻

**个人业绩**累加后，立即触发流水解冻：

```
已解冻累计 = SUM(UserBalanceLog WHERE trade_item=FLOW_UNFREEZE)
剩余可用流水 = personal_value - 已解冻 × 3
本次可解冻 = 剩余可用流水 / 3
实际解冻 = min(本次可解冻, release_frozen_balance)

效果：release_frozen_balance 减少，balance 增加
```

> 保险赔付的冻结金额（`release_frozen_balance`）随用户交易量逐步解冻。
> 用 1 元交易流水可解冻 1/3 元保险赔付。

### 4.3 团队等级重新评估

**step②**：`update_team_level(user)` 重置为 0，重新从 L1 遍历到 L9：

```python
user.user_level = 0
for param in level_params:  # 按 level 升序
    p_cond, t_cond = param.requisite.split(",")
    if personal_value >= p_cond AND team_value >= t_cond:
        user.user_level = param.level  # 取最高满足等级

# 保护：user_level_type=1 且新等级 < 原等级 → 不降级
if user.user_level_type == 1 and user.user_level < old_level:
    user.user_level = old_level
```

**step③**：`update_team_level_recursive(user_id)` 遍历 all_parent_id 的每一个上级，
对每个上级同样执行 `update_team_level()`。

> 每次有人下单，**整条祖先链上的所有人**都会重新评估团队等级。
> 这是本次下单的业绩可能让上级刚好达到升级门槛的原因。

### 4.4 等级升级示例

```
下单前状态：
  C(id=10): personal=3000, team=145000 → 尚未达到 L4（team < 150000）

D(id=20, 下 5000 USDT 订单)：
  → update_user_statistics: D.personal += 5000, C.team += 5000
  → C.team 变为 150000，达到 L4 升级条件
  → update_team_level_recursive 重新评估 C → C 升为 L4

同时：
  B.team += 5000（继续累加）
  A.team += 5000（继续累加）
  B、A 也可能因此满足升级条件
```

### 4.5 极差奖励（TEAM_REWARD）分配

`compute_team_reward` 从下单用户出发沿祖先链向上扫描：

```
寻找第一个 user_level >= 1 的上级（忽略 L0）：
  第一个 Lx（奖励比 Rx%）：team_reward = Rx% × order_amount
  下一个更高 Ly（奖励比 Ry%）：team_reward = (Ry%-Rx%) × order_amount
  再上一个 Lz（奖励比 Rz%）：team_reward = (Rz%-Ry%) × order_amount
  以此类推直到 L9 或无更高等级
```

**级差比例表**（来自 `team_level_params.reward_ratio`）：

| 等级 | 奖励比 | 差值（与上一级）|
|-----|------|-------------|
| L1  | 10%  | 10%         |
| L2  | 18%  | 8%          |
| L3  | 25%  | 7%          |
| L4  | 35%  | 10%         |
| L5  | 42%  | 7%          |
| L6  | 50%  | 8%          |
| L7  | 56%  | 6%          |
| L8  | 66%  | 10%         |
| L9  | 75%  | 9%          |

### 4.6 平级奖励（FLAT_REWARD）

当某 L4+ 节点获得极差奖励后，检查其**直接邀请人**：

```python
inviter = get_user(team_level_user.referrer_id)
if inviter and inviter.user_level == team_level_user.user_level:
    flat_reward = team_reward × TRADE_FLAT_REWARD_RATIO（动态配置）
    add_balance(inviter, FLAT_REWARD, flat_reward)
```

- 仅检查**一跳**（直接邀请人）
- 仅等级**完全相同**时触发
- 奖励基数是该节点收到的**极差金额**，不是订单金额

---

## 五、购买算力后的完整流程

用户申购基金（购买算力）时，写入 `DistributionHandleQueue(type=PURCHASE_FUND)`。

### 5.1 完整时序图

```
用户提交申购
      │
      ▼
handle_purchase_fund(investment_id)
      │
      ├─① 验证链上交易（source_type=0 时）
      │     eth_getTransactionReceipt → status=0x1 才继续
      │
      ├─② 计算算力
      │     power_discount_ratio（DataDictionary，默认 0.8）
      │     effective_amount = investment.amount × 0.8
      │     power_param = 从 PowerParams 按金额区间匹配倍率
      │     power_value = effective_amount × power_param.ratio
      │     investment.power_value = power_value
      │
      ├─③ 锁定保险金（仅链上购买）
      │     insurance_amount = investment.amount × (1 - 0.8) = amount × 0.2
      │     insurance_wallet.locked_balance += insurance_amount
      │
      ├─④ 写入算力钱包
      │     UserPowerWallet.value += power_value
      │     UserPowerWallet.effective_status = 1   ← 激活
      │     写入 UserPowerWalletLog
      │
      ├─⑤ update_power_level(user_id)
      │     重新评估当前用户的算力等级
      │
      └─⑥ update_power_level_recursive(user_id)
             遍历 all_parent_id，逐一重新评估每个上级的算力等级
```

> **注意**：算力奖励（`compute_power_team_reward`）**不在购买时**触发，
> 而是在**每日产出（出矿）时**触发。

### 5.2 算力等级评估逻辑

`update_power_level(user_id)`：

```python
wallet.level = 0   # 重置
for param in power_level_params:  # 升序
    # 条件1：个人算力
    if wallet.value < param.requisite_one: continue

    # 条件2：直推合格分支数
    if param.level == 1:
        # 直推中 effective_status=1 的人数 >= requisite_two
        count = count_effective_direct_referrals(user_id)
    else:
        # 直推中 power.level >= (param.level - 1) 的分支数 >= requisite_two
        # 通过 LIKE "/%/{user_id}/%" 找后代，解析路径确认直推节点
        count = count_direct_branches_with_sub_level(user_id, param.level - 1)
    if count < param.requisite_two: continue

    # 条件3：团队算力
    # SELECT SUM(power) FROM wallets WHERE user_id IN (后代们)
    if team_power < param.requisite_three: continue

    wallet.level = param.level   # 取最高满足等级

# 保护：level_type=1 且新等级 < 原等级 → 不降级
if wallet.level_type == 1 and wallet.level < old_level:
    wallet.level = old_level
```

### 5.3 算力等级升级示例

```
初始状态：
  用户 A：personal_power=800, 3个有效直推, team_power=1500 → L0（personal < 1000）

A 追加购买 300 算力（power_value=240，折后）：
  A.personal_power → 1040
  update_power_level(A):
    L1 条件：1040 >= 100 ✓，有效直推数=3 >= 需求数 ✓，team_power=1500 < 2000 ✗
    → 仍然 L0（team_power 不足）

  update_power_level_recursive → 上级们的 team_power 也加了 240
  假设上级 B 的 team_power 跨越了门槛 → B 升级
```

### 5.4 购买后各级受影响字段

| 字段                         | 当前用户 | 直接父 | 所有祖先 |
|----------------------------|------|------|------|
| `user_power_wallet.value`  | **+** | —    | —    |
| `user_power_wallet.level`  | 重算  | 重算  | 重算  |
| `user_power_wallet.effective_status` | →1 | — | — |
| `user_statistics.team_power`（聚合查询）| — | 自动包含 | 自动包含 |

---

## 六、算力每日产出（出矿）流程

Celery Beat 定时触发 `power_yield_task`，对所有 `effective_status=1` 的算力钱包执行产出。

### 6.1 完整产出流程

```
power_yield_task 触发
      │
      ▼
查询所有 effective_status=1 且 value>0 的 UserPowerWallet
      │
      ▼
对每个 wallet：

① 查找产出比例
   PowerReleaseParams 按 power_value 范围匹配 release_ratio
   yield_value = wallet.value × release_ratio%
   taker_amount = yield_value / TAKER_CURRENT_PRICE

② 加速释放（可选）
   if wallet.acceleration_quota > 0:
     extra = min(taker_amount, acceleration_quota)
     taker_amount += extra
     wallet.acceleration_quota -= extra

③ 写入余额
   available = taker_amount × POWER_OUTPUT_INTO_BALANCE_RATIO（默认 70%）
   frozen    = taker_amount × (1 - 70%)（30% 进入 release_frozen_balance）
   balance.balance += available
   balance.release_frozen_balance += frozen
   写入 UserBalanceLog（FINANCING_INCOME）+ UserReleaseFrozenBalanceLog

④ 更新总收益 & 出局判断
   wallet.total_income += taker_amount × taker_price（换算 USDT）
   if wallet.total_income >= total_deposit × 3:
     wallet.effective_status = 0    ← 出局，停止产出

⑤ 触发算力奖励分配
   compute_power_team_reward(user_id, base=taker_amount)
      → find_power_team_user_by_level(user_id, 1)    找第一个 L1+ 算力上级
      → compute_power_level_reward(first_wallet, None, taker_amount)
           递归发放极差奖励（TEAM_REWARD）
      → compute_power_same_level_bonus(user_id, level_reward)
           发放平级/超越奖励（FLAT_REWARD）
```

### 6.2 产出金额拆分

```
每日产出 100 TAKER（示例）：

  70 TAKER → balance（可立即提现）
  30 TAKER → release_frozen_balance（随流水逐步解冻）

注意：release_frozen_balance 是保险赔付的暂存区，
     不是直接可用余额。需要通过下单业绩来解冻。
```

### 6.3 出局机制

```
total_deposit = SUM(UserInvestment.amount WHERE status=1)
total_income（USDT 计）= 每日产出折算 USDT 累计

当 total_income >= total_deposit × 3 时：
  → effective_status = 0（出局）
  → 停止每日产出
  → 停止计入算力等级分支统计（L2+ 升级时检查 effective_status=1）
```

### 6.4 算力极差奖励分配

```
compute_power_level_reward(wallet, range_reward, base=taker_amount):
  level_param = power_level_params WHERE level = wallet.level
  if range_reward is None:
    reward = reward_ratio% × taker_amount
  else:
    reward = (reward_ratio% - range_reward%) × taker_amount

  if wallet.effective_status == 1:
    add_balance(wallet.user_id, TEAM_REWARD, reward)
    wallet.total_income += reward 换算 USDT

  if wallet.level < MAX_LEVEL:
    higher = find_power_team_user_by_level(wallet.user_id, wallet.level + 1)
    if higher: compute_power_level_reward(higher, level_param.ratio, taker_amount)
```

---

## 七、等级升降规则详解

### 7.1 升级触发时机对比

| 时机           | 触发函数                           | 影响范围           |
|--------------|--------------------------------|----------------|
| 下单结算        | `update_team_level(user)`       | 下单者本人          |
| 下单结算（递归）   | `update_team_level_recursive`   | 下单者全部祖先        |
| 购买算力        | `update_power_level(user_id)`   | 购买者本人（算力等级）    |
| 购买算力（递归）   | `update_power_level_recursive`  | 购买者全部祖先（算力等级）  |

### 7.2 团队等级升降条件

```
升级：个人业绩 AND 团队业绩 同时满足某等级门槛
降级：业绩下降（如无此机制，注意历史订单不会撤销，业绩只增不减）
     → 实际上团队业绩/个人业绩是累计值，不会减少
     → 因此团队等级只会升级，不会自然降级

保护（user_level_type=1）：即使重新计算后满足更低等级，也维持现有等级。
```

### 7.3 算力等级升降条件

```
升级：个人算力 AND 合格直推分支数 AND 团队算力 同时满足
降级：
  - 直推分支出局（effective_status=0），该分支不再计入 requisite_two
  - 某分支的 power.level 降低
  → 可能触发算力等级下降

保护（level_type=1）：维持现有算力等级。
```

### 7.4 等级差异导致的奖励变化

```
场景：A(L3) → B(L2) → 下单者

下单 1000 USDT：
  B 拿极差：10%（L2 是第一个满足 L1+ 的，range=None → 按 L2 的 18%）
  ↑ 等等，B 是 L2，且是第一个 L1+ 的上级，所以全额 18%，即 180

  A 拿极差：(25%-18%) × 1000 = 70

B 升为 L3（因为本次业绩推动）：
  下次下单 1000 USDT：
    B 拿：25% × 1000 = 250（升级了，从 180 涨到 250）
    A 拿：(25%-25%) × 1000 = 0（A 与 B 同级，差值为 0）
    ← 如果 A 没升级，A 的极差奖励消失！但 B 变成 L3 后 A 可从平级奖励中获益
```

### 7.5 等级保护机制

```python
# 团队等级保护
if user.user_level_type == 1 and new_level < old_level:
    user.user_level = old_level   # 不降级

# 算力等级保护
if wallet.level_type == 1 and new_level < old_level:
    wallet.level = old_level   # 不降级
```

设置保护的方式：管理员手动将 `user_level_type` 或 `level_type` 设为 1。

---

## 八、奖励分配总览

### 8.1 订单结算奖励流

```
下单 1000 USDT

┌─────────────────────────────────────────────────────┐
│ 参与方          │ 奖励类型        │ 金额示例           │
├─────────────────────────────────────────────────────┤
│ 第一个 L1+ 上级  │ TEAM_REWARD    │ Lx% × 1000        │
│ 下一个更高等级   │ TEAM_REWARD    │ 差值% × 1000       │
│ 再上更高等级    │ TEAM_REWARD    │ 差值% × 1000       │
│ ...（直到 L9）  │ TEAM_REWARD    │ 差值% × 1000       │
├─────────────────────────────────────────────────────┤
│ L4+ 节点的上级  │ FLAT_REWARD    │ 极差金额 × ratio   │
│（直接邀请人同级）│               │                    │
└─────────────────────────────────────────────────────┘
```

### 8.2 算力产出奖励流

```
用户每日产出 100 TAKER

┌─────────────────────────────────────────────────────┐
│ 参与方            │ 奖励类型        │ 金额              │
├─────────────────────────────────────────────────────┤
│ 用户自己           │ FINANCING_INCOME│ 70 TAKER（可用）  │
│                   │                │ 30 TAKER（冻结）  │
├─────────────────────────────────────────────────────┤
│ 第一个 L1+ 算力上级 │ TEAM_REWARD    │ ratio% × 100      │
│ 更高等级上级       │ TEAM_REWARD    │ 差值% × 100       │
├─────────────────────────────────────────────────────┤
│ 祖先链中第一个 L4+ │ FLAT_REWARD    │ 7% × level_reward │
│ 后续同级/超越      │ FLAT_REWARD    │ 5%/3% × level_reward│
└─────────────────────────────────────────────────────┘
```

### 8.3 注册奖励

```
用户注册（无论是否有邀请人）：
  → REGISTER_GIFT：默认 6 TAKER（DataDictionary 可配置）
  → 直接入账余额，无上限，无条件
```

---

## 九、数据状态变化速查表

### 9.1 注册时

| 表 / 字段                         | 新用户 | 直接邀请人 | 所有上级 |
|---------------------------------|------|---------|------|
| `users.user_level`              | 0    | 不变     | 不变  |
| `users.referrer_id`             | = 邀请人 ID | 不变   | 不变  |
| `team_paths`                    | 新建   | 不变     | 不变  |
| `user_statistics.direct_count`  | 新建=0 | **+1** | 不变  |
| `user_statistics.indirect_count`| 新建=0 | 不变    | 按层级+1 |
| `user_statistics.team_count`    | 新建=0 | **+1** | **+1** |
| `team_relations`                | 不变   | 新建 level=1 | 新建 level=i+1 |
| `user_power_wallet`             | 新建=0 | 不变    | 不变  |
| `user_balances.balance`         | **+注册礼** | 不变 | 不变 |

### 9.2 下单结算时

| 表 / 字段                              | 下单者 | 直接父 | 所有祖先 |
|--------------------------------------|------|------|------|
| `user_statistics.personal_value`     | **+** | 不变  | 不变  |
| `user_statistics.team_value`         | 不变  | **+** | **+** |
| `user_balances.release_frozen_balance`| 可能**-**（解冻）| 不变 | 不变 |
| `user_balances.balance`（解冻部分）    | 可能**+** | 不变 | 不变 |
| `users.user_level`                   | 重算  | 重算  | 重算  |
| `user_balances.balance`（极差奖励）    | 不变  | 可能**+** | 可能**+** |

### 9.3 购买算力时

| 表 / 字段                              | 购买者 | 直接父 | 所有祖先 |
|--------------------------------------|------|------|------|
| `user_power_wallet.value`            | **+** | 不变  | 不变  |
| `user_power_wallet.effective_status` | → 1  | 不变  | 不变  |
| `user_power_wallet.level`            | 重算  | 重算  | 重算  |
| `user_investment`                    | 新建  | 不变  | 不变  |
| `insurance_wallet.locked_balance`    | 可能**+** | 不变 | 不变 |

### 9.4 每日产出时

| 表 / 字段                              | 产出者 | 直接父 | 所有祖先 |
|--------------------------------------|------|------|------|
| `user_power_wallet.total_income`     | **+** | **+**（若有算力等级）| **+**（若有算力等级）|
| `user_power_wallet.effective_status` | 可能→0（出局）| 不变 | 不变 |
| `user_balances.balance`              | **+70%** | 可能**+**（极差）| 可能**+**（极差/平级）|
| `user_balances.release_frozen_balance`| **+30%** | 不变 | 不变 |

---

## 附：关键常量与动态配置

| 参数名称                           | 存储位置        | 默认值 | 说明                    |
|----------------------------------|-------------|------|------------------------|
| `REGISTER_GIFT_AMOUNT`           | DataDictionary | 6    | 注册赠送 TAKER 数量          |
| `POWER_DISCOUNT_RATIO`           | DataDictionary | 0.8  | 申购基金中算力占比（20% 进保险）  |
| `POWER_OUTPUT_INTO_BALANCE_RATIO`| DataDictionary | 0.7  | 每日产出中可用余额占比（30% 冻结）|
| `TAKER_CURRENT_PRICE`            | DataDictionary | —    | 当前 TAKER 价格（必须 > 0）   |
| `TRADE_FLAT_REWARD_RATIO`        | DataDictionary | 0.1  | 平级奖励比例（基于极差金额）      |
| `INSURANCE_COMPENSATE_RATIO`     | DataDictionary | 0.9  | 保险赔付折扣比              |
| `INSURANCE_COMPENSATE_INVESTMENT_RATIO` | DataDictionary | 0.2 | 赔付中转算力购买的比例    |
| `MAX_TEAM_LEVEL`                 | constants.py  | 9    | 最高团队等级               |
| `team_level_params`              | DB 表          | —    | 各等级业绩门槛和奖励比例       |
| `power_level_params`             | DB 表          | —    | 各算力等级条件和奖励比例       |
| `power_level_params.reward_ratio`| DB 表          | —    | 算力极差比例               |
| `power_release_params`           | DB 表          | —    | 算力产出比例（按算力值区间）     |
