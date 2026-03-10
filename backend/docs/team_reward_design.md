# 上下级关系与级差奖励设计文档

## 一、上下级关系设计与存储

### 1.1 核心模型

```
User
├── referrer_id → User（直接邀请人 ID）
├── TeamPath（祖先链路径）
├── TeamRelation（多对多关系快照）
├── UserStatistics（业绩统计）
└── UserPowerWallet（算力钱包）
```

### 1.2 TeamPath — 祖先链

**表**: `team_paths`

| 字段            | 类型               | 说明                                    |
|---------------|------------------|---------------------------------------|
| user_id       | Integer (Unique) | 当前用户 ID                               |
| parent_id     | Integer          | 直接邀请人 ID                              |
| all_parent_id | String(512)      | 所有上级祖先链，格式 `/direct_parent/.../root/` |

**格式示例**：

```
用户 A (id=1, 无上级)              all_parent_id = "/"
  └─ 用户 B (id=5,  parent=1)      all_parent_id = "/1/"
      └─ 用户 C (id=10, parent=5)  all_parent_id = "/5/1/"
          └─ 用户 D (id=20, parent=10) all_parent_id = "/10/5/1/"
                                                         ↑直接父  ↑根
```

**解析方式**：

```python
# 取祖先 ID 列表（根 → 直接父）
ids = team_path.all_parent_id[1:-1].split("/")  # ["1", "5", "10"]
```

**正确构建逻辑**（注意：邀请人 ID 应追加在末尾）：

```python
if inviter_team_path is None:
    all_parent_id = "/" + str(referrer_id) + "/"
else:
    all_parent_id = inviter_team_path.all_parent_id + str(referrer_id) + "/"
```

### 1.3 TeamRelation — 关系快照

**表**: `team_relations`

| 字段             | 类型      | 说明                  |
|----------------|---------|---------------------|
| user_id        | Integer | 上级用户 ID             |
| subordinate_id | Integer | 下级用户 ID             |
| level          | Integer | 相对层级（1=直推，2=间推，...） |

在注册分销处理时（`HANDLE_TYPE["REGISTER"]`）批量创建，遍历祖先链中每个上级，记录与新用户的层级关系。

### 1.4 UserStatistics — 业绩统计

**表**: `user_statistics`

| 字段             | 类型      | 说明               |
|----------------|---------|------------------|
| personal_value | String  | 个人业绩（订单金额累计）     |
| team_value     | String  | 团队业绩（所有下级订单金额累计） |
| direct_count   | Integer | 直推人数             |
| indirect_count | Integer | 间推人数             |
| team_count     | Integer | 团队总人数            |

---

## 二、两套等级系统

项目中存在两套平行的等级体系，触发条件和奖励计算各自独立。

| 维度  | 团队等级（user_level）    | 算力等级（power.level）         |
|-----|---------------------|---------------------------|
| 存储  | `users.user_level`  | `user_power_wallet.level` |
| 范围  | 0–9                 | 0–9                       |
| 条件  | 个人业绩 + 团队业绩         | 个人算力 + 团队算力 + 直推分支数       |
| 参数表 | `team_level_params` | `power_level_params`      |
| 触发  | 订单结算                | 申购基金 / 保险赔付               |

---

## 三、等级判定条件

### 3.1 团队等级（user_level）

参数表 `team_level_params`：

| 字段           | 说明                    |
|--------------|-----------------------|
| level        | 等级（1–9）               |
| requisite    | 升级条件，格式 `"个人业绩,团队业绩"` |
| reward_ratio | 奖励比例（百分比，如 10 = 10%）  |

**判定逻辑**（`update_team_level`）：

```python
for param in team_level_params:  # 从低到高遍历
    personal_cond, team_cond = param.requisite.split(",")
    if personal_value >= personal_cond and team_value >= team_cond:
        user.user_level = param.level  # 满足则升级，继续检查更高级
```

> 等级只能上升，`level_type=1`（手动设置）时不可降级。

### 3.2 算力等级（power.level）

参数表 `power_level_params`：

| 字段              | 说明         |
|-----------------|------------|
| level           | 等级（1–9）    |
| requisite_one   | 个人算力下限     |
| requisite_two   | 满足条件的直推分支数 |
| requisite_three | 团队算力下限     |
| reward_ratio    | 奖励比例（百分比）  |

**判定逻辑**（`update_power_level`）：

```python
for param in power_level_params:
    # 条件1：个人算力
    if personal_power < param.requisite_one: continue

    # 条件2：直推分支数
    if param.level == 1:
        # L1：直推中 effective_status=1 的人数 >= requisite_two
        count = 直推有效人数
    else:
        # L2+：直推中 power.level >= (param.level - 1) 的分支数 >= requisite_two
        count = 满足子等级的直推分支数
    if count < param.requisite_two: continue

    # 条件3：团队算力
    if team_power < param.requisite_three: continue

    wallet.level = param.level
```

---

## 四、级差奖励计算与发放

### 4.1 触发时机

| 触发事件 | 队列类型                | 奖励方法                        |
|------|---------------------|-----------------------------|
| 订单结算 | `CREATE_ORDER` (1)  | `compute_team_reward`       |
| 申购基金 | `PURCHASE_FUND` (3) | `compute_power_team_reward` |

### 4.2 团队等级级差奖励（订单结算）

**完整流程**：

```
订单结算
  → update_user_statistics（更新个人/团队业绩）
  → _release_frozen_by_flow（按流水释放冻结额）
  → update_team_level（更新当前用户等级）
  → update_team_level_recursive（递归更新所有上级等级）
  → compute_team_reward（计算并发放奖励）
      → find_team_user_by_team_level（找第一个 user_level >= 1 的上级）
      → compute_level_reward（递归逐级计算差值奖励）
      → compute_same_level_bonus（L4 起触发平级/超越奖励）
```

**级差计算公式**：

```
base_amount = 订单金额

第1个满足等级的上级（level=Lx，ratio=Rx）：
    奖励 = Rx% × base_amount

下一个更高等级的上级（level=Ly，ratio=Ry）：
    奖励 = (Ry% - Rx%) × base_amount  ← 差值，避免重复计算

再上级（level=Lz，ratio=Rz）：
    奖励 = (Rz% - Ry%) × base_amount
```

**示例**：

```
订单金额 100 USDT，上级链：
用户10 (L2, ratio=15%) → 用户5 (L3, ratio=20%) → 用户1 (L4, ratio=25%)

用户10 奖励 = 15% × 100 = 15 USDT
用户5  奖励 = (20% - 15%) × 100 = 5 USDT
用户1  奖励 = (25% - 20%) × 100 = 5 USDT
```

### 4.3 平级 / 超越奖励（L4起）

**触发条件**：当前处理节点的 `user_level >= 4`

**算法**：沿祖先链向上找3代满足 `user_level >= min_level` 的上级：

```python
percentages = [5 %, 3 %, 2 %]  # 连续 3 代
gen = 0
for parent_id in all_parent_ids:
    if gen >= 3: break
    if parent.user_level >= min_level:
        奖励 = percentages[gen] × base_amount
        gen += 1
```

### 4.4 算力等级级差奖励（申购基金）

逻辑与团队等级奖励相同，区别在于：

- 使用`power.level`和`power_level_params.reward_ratio`
- 每次发放奖励后累计到`wallet.total_income`
- 当`total_income >= total_deposit × 3`时，`effective_status = 0`（出局）

---

## 五、流水解冻机制

保险赔付写入`user_balances.release_frozen_balance`，随用户流水（个人业绩）逐步释放。

**公式**：

```
已释放累计  = sum(UserBalanceLog.value where trade_item=FLOW_UNFREEZE)
剩余可用流水 = personal_value - already_released × 3
本次可释放   = remaining_flow / 3
实际释放    = min(can_release, release_frozen_balance)

操作：
  release_frozen_balance -= actual_release
  balance.balance        += actual_release
```

每次解冻写入一条 `UserBalanceLog`（`trade_item=FLOW_UNFREEZE`），下次计算时扣除已用流水，避免重复释放。

---

## 六、分销处理队列

**表**: `distribution_handle_queue`

| type | 含义                  | 处理方法                     |
|------|---------------------|--------------------------|
| 0    | REGISTER（注册）        | 更新直推/间推人数，创建TeamRelation |
| 1    | CREATE_ORDER（下单）    | 更新业绩，更新等级，计算团队奖励         |
| 2    | RECHARGE（充值）        | 充值处理                     |
| 3    | PURCHASE_FUND（申购基金） | 计算算力，更新算力等级，计算算力奖励       |

队列每10秒由Celery beat触发`distribution_handle_task`批量处理。

---

## 七、余额流水项（TRADE_ITEM）

| 编号 | 名称                     | 说明      |
|----|------------------------|---------|
| 0  | DEPOSIT                | 充值      |
| 1  | WITHDRAWAL             | 提现      |
| 2  | FLASH_SWAP             | 闪兑      |
| 3  | JOIN_FINANCING         | 参与理财    |
| 4  | FINANCING_INCOME       | 理财收益    |
| 5  | FINANCING_PRINCIPAL    | 理财本金返还  |
| 6  | TEAM_REWARD            | 团队级差奖励  |
| 7  | FLAT_REWARD            | 平级/超越奖励 |
| 8  | CREATE_ORDER           | 创建订单扣款  |
| 9  | ORDER_SETTLEMENT       | 订单结算收益  |
| 14 | REGISTER_GIFT          | 注册赠送    |
| 15 | INSURANCE_COMPENSATION | 保险赔付    |
| 16 | FLOW_UNFREEZE          | 流水解冻    |




