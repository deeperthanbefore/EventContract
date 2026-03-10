# 用户关系树设计文档

> 文档基于 `services/distribution_handle_service.py`、`services/user_service.py`、
> `tests/test_services/test_reward_logic.py` 及相关 models 整理。
> 当前日期：2026-03-04

---

## 目录

1. [整体架构](#一整体架构)
2. [TeamPath — 祖先链设计](#二teampath--祖先链设计)
3. [TeamRelation — 关系快照](#三teamrelation--关系快照)
4. [UserStatistics — 业绩统计](#四userstatistics--业绩统计)
5. [两套等级体系](#五两套等级体系)
6. [等级判定条件](#六等级判定条件)
7. [级差奖励（极差）算法](#七级差奖励极差算法)
8. [平级奖励](#八平级奖励)
9. [超越奖励](#九超越奖励)
10. [算力系统的平级/超越](#十算力系统的平级超越)
11. [用户加入流程](#十一用户加入流程)
12. [分销处理队列](#十二分销处理队列)
13. [余额流水项参考](#十三余额流水项参考)

---

## 一、整体架构

```
users
├── referrer_id          → 直接邀请人 ID（直接上级）
├── user_level           → 团队等级（0-9）
├── user_level_type      → 0=自动计算 1=手动保护不降级
│
├── team_paths           → 祖先链路径编码（一行代表全部祖先）
├── team_relations       → 关系快照（上级→下级 的多对多预计算）
├── user_statistics      → 业绩统计（个人 / 团队业绩 / 人头数）
└── user_power_wallet    → 算力钱包（另一套独立等级体系）
```

核心设计理念：

- **TeamPath** 以一个字符串字段编码完整祖先链，避免多次递归查询。
- **TeamRelation** 在注册时展开为扁平的多对多关系，实现 O(1) 层级查询。
- **两套等级**（团队等级 `user_level` 和算力等级 `power.level`）完全独立运行。

---

## 二、TeamPath — 祖先链设计

### 2.1 表结构

| 字段            | 类型           | 说明           |
|---------------|--------------|--------------|
| user_id       | Integer (UK) | 当前用户 ID      |
| parent_id     | Integer      | 直接邀请人 ID     |
| all_parent_id | String(512)  | 祖先链字符串（格式见下） |

### 2.2 路径格式

```
格式："/直接父ID/祖父ID/.../根ID/"
                  ↑ 从近到远（direct parent → root）
```

示例（A 是根，B 是 A 的子，C 是 B 的子，D 是 C 的子）：

```
用户 A (id=1, 无上级)           all_parent_id = "/"
  └─ 用户 B (id=5,  parent=A)   all_parent_id = "/1/"
      └─ 用户 C (id=10, parent=B) all_parent_id = "/5/1/"
          └─ 用户 D (id=20, parent=C) all_parent_id = "/10/5/1/"
```

**关键规律**：

- `all_parent_id[1:-1].split("/")` 得到祖先 ID 列表，**索引 0 是直接父**，索引越大越靠近根
- 空路径（根用户）：`all_parent_id = "/"`

### 2.3 路径构建公式

```python
# user_service.py：注册时为新用户构建 TeamPath
if inviter_team_path is None:
    all_parent_id = "/" + str(referrer_id) + "/"
else:
    all_parent_id = "/" + str(referrer_id) + inviter_team_path.all_parent_id
    # 例：邀请人路径="/5/1/"，新用户直接父=10
    # 结果："/10/5/1/"
```

### 2.4 路径解析方式

```python
# 全部上级 ID（直接父在前，根在后）
ids = team_path.all_parent_id[1:-1].split("/")
# 示例 "/10/5/1/" → ["10", "5", "1"]

# i=0 → 直接父（统计 direct_count）
# i=1 → 祖父（统计 indirect_count）
# i>=0 → 所有祖先（统计 team_count）
```

### 2.5 路径方向示意

```
tree_path = "/D/C/B/A/"
              │  │  │  └─ 根（最远祖先）
              │  │  └──── 祖父
              │  └─────── 祖父的父
              └────────── 直接父（D）
```

> **注意**：这与`like "%/{user_id}/%"`的查询完全兼容——凡是all_parent_id中
> 含有`/{user_id}/`的用户都是user_id的下级后代。

---

## 三、TeamRelation — 关系快照

### 3.1 表结构

| 字段             | 类型      | 说明                  |
|----------------|---------|---------------------|
| user_id        | Integer | 上级用户 ID             |
| subordinate_id | Integer | 下级用户 ID             |
| level          | Integer | 相对层级（1=直推，2=间推，3=…） |

唯一约束：`(user_id, subordinate_id)`

### 3.2 创建时机

当新用户注册入队（`HANDLE_TYPE["REGISTER"]`），分销处理服务遍历该用户的`all_parent_id`，
为每个祖先创建一条`TeamRelation`记录，同时更新对应祖先的`UserStatistics`。

```python
for i, parent_id_str in enumerate(all_parent_id):
    parent_id = int(parent_id_str)
    if i == 0:
        user_statistics.direct_count += 1  # 直推 +1
    elif i == 1:
        user_statistics.indirect_count += 1  # 间推 +1
    user_statistics.team_count += 1  # 团队总人数 +1

    team_relation = TeamRelation(
        user_id=parent_id,
        subordinate_id=new_user.id,
        level=i + 1  # 1=直推, 2=间推, ...
    )
```

### 3.3 用途

| 查询场景       | 使用方式                                                  |
|------------|-------------------------------------------------------|
| 判断A与B的层级关系 | `TeamRelation.user_id=A, subordinate_id=B` → `.level` |
| 奖励记录中标注层级  | `title = f"Team Level {relation.level} Reward"`       |
| 快速统计团队人数   | 查`user_statistics`而非扫`team_relations`                 |

---

## 四、UserStatistics — 业绩统计

| 字段             | 类型     | 说明                   |
|----------------|--------|----------------------|
| personal_value | String | 个人业绩（本人下单金额累计，6 位小数） |
| team_value     | String | 团队业绩（所有下级下单金额累计）     |
| direct_count   | Int    | 直推人数                 |
| indirect_count | Int    | 间推人数                 |
| team_count     | Int    | 团队总人数                |

### 业绩更新逻辑

```python
# update_user_statistics(user_id, amount)
# 1. 更新自己的 personal_value
statistics.personal_value += amount

# 2. 遍历祖先链，更新每一位上级的 team_value
for parent_id in all_parent_ids:
    parent_statistics.team_value += amount
```

> 精度处理：所有业绩字段存储为字符串，运算时转为`Decimal`，
> 结果使用`ROUND_DOWN`保留6位小数后再存回字符串。

---

## 五、两套等级体系

项目存在**完全独立**的两套等级系统：

| 维度    | 团队等级（`user_level`）        | 算力等级（`power.level`）                                |
|-------|---------------------------|----------------------------------------------------|
| 存储位置  | `users.user_level`        | `user_power_wallet.level`                          |
| 等级范围  | 0–9（0=未参与）                | 0–9（0=未参与）                                         |
| 升级条件  | 个人业绩 + 团队业绩               | 个人算力 + 团队算力 + 直推合格分支数                              |
| 条件参数表 | `team_level_params`       | `power_level_params`                               |
| 触发时机  | 订单结算                      | 申购基金 / 保险赔付                                        |
| 奖励函数  | `compute_level_reward`    | `compute_power_level_reward`                       |
| 平级/超越 | `compute_level_reward`中内嵌 | `compute_power_same_level_bonus`                   |
| 出局机制  | 无                         | `total_income >= deposit × 3`时`effective_status=0` |

---

## 六、等级判定条件

### 6.1 团队等级（`update_team_level`）

参数表 `team_level_params`：

| level | 个人业绩门槛 | 团队业绩门槛     | 奖励比例 |
|-------|--------|------------|------|
| L1    | 100    | 2,000      | 10%  |
| L2    | 1,000  | 10,000     | 18%  |
| L3    | 1,000  | 50,000     | 25%  |
| L4    | 3,000  | 150,000    | 35%  |
| L5    | 3,000  | 500,000    | 42%  |
| L6    | 5,000  | 1,500,000  | 50%  |
| L7    | 10,000 | 5,000,000  | 56%  |
| L8    | 10,000 | 15,000,000 | 66%  |
| L9    | 30,000 | 50,000,000 | 75%  |

**判定逻辑**：从低到高遍历，满足就更新，继续检查更高级（取最高满足等级）：

```python
for param in team_level_params:  # 升序
    p_cond, t_cond = param.requisite.split(",")
    if personal_value >= p_cond and team_value >= t_cond:
        user.user_level = param.level  # 不 break，继续检查更高级
```

**保护机制**：`user_level_type = 1` 时，即使业绩下滑也不降级。

### 6.2 算力等级（`update_power_level`）

参数表 `power_level_params`（三个条件须同时满足）：

| 字段                | 说明                                           |
|-------------------|----------------------------------------------|
| `requisite_one`   | 个人算力下限                                       |
| `requisite_two`   | 直推分支数（L1: 直推有效人数；L2+: 直推中子等级 ≥ level-1 的分支数） |
| `requisite_three` | 团队算力下限                                       |

```python
for param in power_level_params:
    # 条件1：个人算力
    if personal_power < param.requisite_one: 
        continue

    # 条件2：直推分支
    if param.level == 1:
        count = 直推中 effective_status = 1 的人数
    else:
        # 找直推中 power.level >= (param.level - 1) 的分支数
        # 使用 all_parent_id LIKE "%/{user_id}/%" 找所有后代，
        # 再通过路径解析确定直推子节点
        count = 满足子等级的直推分支数
    if count < param.requisite_two: 
        continue

    # 条件3：团队算力（LIKE 查询聚合所有后代算力）
    if team_power < param.requisite_three: 
        continue

    wallet.level = param.level  # 取最高满足等级
```

> 团队算力查询：`TeamPath.all_parent_id LIKE "%/{user_id}/%"` 匹配所有后代。

---

## 七、级差奖励（极差）算法

### 7.1 触发流程

```
订单结算
  ↓ update_user_statistics()  ← 更新个人+祖先团队业绩
  ↓ _release_frozen_by_flow() ← 按流水释放冻结保险赔付
  ↓ update_team_level()       ← 更新当前用户等级
  ↓ update_team_level_recursive() ← 递归更新全部祖先等级
  ↓ compute_team_reward()
      ↓ find_team_user_by_team_level(user_id, 1)  ← 找第一个 L1+ 上级
      ↓ compute_level_reward(first_l1_user, range=None, base)
          ├─ 发放奖励（full ratio 或差值）
          ├─ 触发平级奖励（L4+）
          └─ 递归向上找更高等级，compute_level_reward(higher, prev_ratio, base)
```

### 7.2 极差公式

```
第1个满足等级的上级（Lx，奖励比 Rx%）：
    奖励 = Rx% × base_amount               （range_reward=None）

下一个更高等级的上级（Ly，奖励比 Ry%）：
    奖励 = (Ry% - Rx%) × base_amount       （差值，避免重复）

再上方的上级（Lz，奖励比 Rz%）：
    奖励 = (Rz% - Ry%) × base_amount
```

> 关键：如果某上级的 `level_ratio - range_reward <= 0`（即比下方已发放比例还低），
> 则该上级**不得任何奖励**（差值为负时 return）。

### 7.3 示例

```
下单金额：1000 USDT
上级链（由近到远）：D(L1) → C(L2) → B(L0) → A(L3)

遍历（find_team_user_by_team_level 跳过 L0）：
  第1步：找到 D(L1)  → range=None → 奖励 = 10% × 1000 = 100
  第2步：找到 C(L2)  → range=10   → 奖励 = (18-10)% × 1000 = 80
  第3步：B(L0) 跳过
  第4步：找到 A(L3)  → range=18   → 奖励 = (25-18)% × 1000 = 70

总奖励：D=100, C=80, A=70（B=0）
```

### 7.4 相邻同等级上级

若上级链中出现连续两个相同等级（如L2 → L2），第二个L2的差值为`18%-18%=0`，不得极差奖励，但**可通过平级奖励机制另行补偿**。

---

## 八、平级奖励

### 8.1 定义

**平级奖励**（`FLAT_REWARD`）在极差分配链中，当某节点（L4+）拿到极差奖励时，
检查其**直接邀请人**是否等级相同，若是则给邀请人一笔额外奖励。

### 8.2 触发条件

- 当前处理节点`user_level >= 4`（L4及以上）
- 当前节点的`referrer_id`对应用户`user_level == 当前节点 user_level`（**完全相同**）

### 8.3 计算公式

```python
# compute_level_reward() 内嵌逻辑
inviter = get_user(team_level_user.referrer_id)
if inviter and inviter.user_level == team_level_user.user_level:
    flat_reward_ratio = DataDictionary["TRADE_FLAT_REWARD_RATIO"]  # 动态配置
    flat_reward = team_reward * flat_reward_ratio
    # team_reward = 当前节点获得的极差金额（非base_amount）
    add_balance(inviter, FLAT_REWARD, flat_reward)
```

### 8.4 示例

```
链：A(L4) → B(L4) → target(L0)，下单 1000

B 极差奖励 = 35% × 1000 = 350（range=None）
检查：B.referrer = A，A.user_level(4) == B.user_level(4) → 触发平级
平级奖励 = 350 × flat_reward_ratio → A 获得平级奖励

链：A(L5) → B(L4) → target(L0)，下单 1000

B 极差奖励 = 35% × 1000 = 350
检查：B.referrer = A，A.user_level(5) ≠ B.user_level(4) → 不触发平级
（A 通过极差的差值获得奖励）
```

> **注意**：平级奖励仅检查**一跳**（直接邀请人），不向上传递。

---

## 九、超越奖励

### 9.1 定义

**超越奖励**（同样记入`FLAT_REWARD`）是平级奖励的扩展版本，指更高等级的上级也能从低等级节点的触发中获益。

当前代码中，团队等级的"超越"逻辑**通过极差差值自然实现**：

```
链：A(L5) → B(L4) → target

B拿到 35%（极差首发）
A拿到 (42%-35%)=7%（极差差值）← 这就是超越：L5超越了L4的比例边界
```

### 9.2 设计意图（已在测试中定义）

测试文件`test_reward_logic.py`定义了更精细的平级/超越规则（**目前测试用于验证期望行为**）：

```
L4+触发时，沿祖先链向上找满足level >= 触发节点等级的祖先，最多3代，分别给予base_amount的5%/3%/2%。
```

示例：

```
链：A(L5) → B(L4) → C(L4) → D(L4) → target(L0)，下单1000

D(L4) 极差触发
平级/超越扫描（min_level = D.level = 4，最多3代）：
  第1代：C(L4) >= 4 → 5% × 1000 = 50
  第2代：B(L4) >= 4 → 3% × 1000 = 30
  第3代：A(L5) >= 4 → 2% × 1000 = 20（超越：L5 > L4）
  （3代已满，结束）

链：A(L4) → B(L5) → C(L5) → target(L0)，下单 1000

C(L5) 极差触发（min_level = 5）：
  第1代：B(L5) == 5 → 5% × 1000 = 50
  第2代：A(L4) < 5  → 跳过（不满足min_level）
  （无更多上级，结束）
```

跳过规则：

- `level < min_level`：**跳过**（continue），继续找更远祖先
- `level > min_level`：**终止**（break），不继续向上
- `level == min_level`：分配奖励，count++

---

## 十、算力系统的平级/超越

算力系统有独立的平级/超越实现：`compute_power_same_level_bonus()`。

### 10.1 触发时机

```python
# compute_power_team_reward()
first_wallet = find_power_team_user_by_level(user_id, 1)  # 找第一个 L1+ 算力上级
level_reward = compute_power_level_reward(first_wallet, ...)  # 发放极差奖励
compute_power_same_level_bonus(user_id, base=level_reward)  # 触发同级/超越
```

注意：`base_amount` 是 `level_reward`（首个获奖算力节点收到的奖励金额），
而非原始申购金额。

### 10.2 算法实现

```python
# 1. 找祖先链
parent_ids = all_parent_id[1:-1].split("/")
# parent_ids = [直接父, 祖父, ..., 根]

# 2. 从 root 方向向 direct_parent 方向扫描（reversed），
#    找第一个 effective_status=1 且 level >= 4 的算力钱包
first_wallet = None
for parent_id in reversed(parent_ids):  # root → direct parent
    wallet = get_power_wallet(parent_id, effective_status=1)
    if wallet and wallet.level >= 4:
        first_wallet = wallet
        first_index = idx_in_parent_ids
        break

if not first_wallet: return
target_level = first_wallet.level  # 平级/超越的基准等级

# 3. 给 first_wallet 7%（第1代）
award(first_wallet, base * 7 %)

# 4. 在 parent_ids[:first_index]（first_wallet 与 direct_parent 之间的区段）
#    继续向 root 方向扫描，找同等级节点
higher_parents = parent_ids[:first_index]
for parent_id in reversed(higher_parents):  # 向上遍历
    wallet = get_power_wallet(parent_id, effective=1)
    if wallet.level > target_level: break  # 超过目标等级，终止
    if wallet.level < target_level: continue  # 低于目标等级，跳过
    if wallet.level == target_level:
        award(wallet, base * percentages[count])  # 5%, 3%（第2, 3代）
        count += 1
    if count >= 3: break
```

**奖励比例**（算力系统）：7% / 5% / 3%

### 10.3 与团队等级平级/超越对比

| 维度   | 团队等级（`compute_level_reward`） | 算力等级（`compute_power_same_level_bonus`） |
|------|------------------------------|----------------------------------------|
| 触发等级 | L4+（仅当直接邀请人同级时）              | L4+（向上找最高 L4+ 祖先）                      |
| 搜索范围 | 仅直接邀请人（一跳）                   | 沿整个祖先链（多跳）                             |
| 等级比较 | `== 同级`                      | `>= target_level`（允许超越）                |
| 奖励基数 | `team_reward × flat_ratio`   | `level_reward × [7%, 5%, 3%]`          |
| 最大代数 | 1 代                          | 3 代                                    |

---

## 十一、用户加入流程

```
用户签名 → 创建 User 记录
  │
  ├─ 有邀请码？
  │   ├─ 验证邀请人
  │   ├─ 构建 all_parent_id（"/" + referrer_id + inviter.all_parent_id）
  │   ├─ 创建 TeamPath
  │   ├─ 入队 DistributionHandleQueue (type=REGISTER)
  │   ├─ 创建 UserStatistics（全零）
  │   └─ 创建 UserPowerWallet（全零, level=0, effective_status=0）
  │
  └─ 无邀请码？
      └─ 无 TeamPath，无分销关系

异步处理（Celery，每 10s）：
  REGISTER 队列 → 遍历 all_parent_id
    → 更新 direct_count / indirect_count / team_count
    → 创建 TeamRelation 记录（level = i+1）
```

---

## 十二、分销处理队列

**表**：`distribution_handle_queue`

| type | 常量名称          | 触发场景 | 处理内容                                |
|------|---------------|------|-------------------------------------|
| 0    | REGISTER      | 用户注册 | 创建 TeamRelation，更新祖先统计人数            |
| 1    | CREATE_ORDER  | 订单结算 | 更新业绩 → 流水解冻 → 更新等级 → 极差奖励 → 平级/超越奖励 |
| 2    | RECHARGE      | 链上充值 | 验证链上交易，入账余额                         |
| 3    | PURCHASE_FUND | 申购基金 | 写入算力 → 更新算力等级 → 算力极差奖励 → 算力平级/超越奖励  |

队列由 Celery Beat 每 **10 秒**触发 `distribution_handle_task` 批量处理，
使用 `with_for_update(skip_locked=True)` 避免并发冲突。

---

## 十三、余额流水项参考

| 编号 | 常量名                      | 说明         |
|----|--------------------------|------------|
| 0  | `DEPOSIT`                | 充值         |
| 1  | `WITHDRAWAL`             | 提现         |
| 2  | `FLASH_SWAP`             | 闪兑         |
| 3  | `JOIN_FINANCING`         | 参与理财（申购基金） |
| 4  | `FINANCING_INCOME`       | 理财收益       |
| 5  | `FINANCING_PRINCIPAL`    | 理财本金返还     |
| 6  | `TEAM_REWARD`            | 团队极差奖励     |
| 7  | `FLAT_REWARD`            | 平级 / 超越奖励  |
| 8  | `CREATE_ORDER`           | 下单扣款       |
| 9  | `ORDER_SETTLEMENT`       | 订单结算收益     |
| 14 | `REGISTER_GIFT`          | 注册赠送       |
| 15 | `INSURANCE_COMPENSATION` | 保险赔付（冻结写入） |
| 16 | `FLOW_UNFREEZE`          | 流水解冻       |

---

## 附：流水解冻机制

保险赔付通过 `release_frozen_balance` 字段冻结，随用户流水（个人业绩）逐步释放：

```
已释放累计  = SUM(UserBalanceLog.value WHERE trade_item=FLOW_UNFREEZE)
剩余可用流水 = personal_value - already_released × 3
本次可释放   = remaining_flow / 3
实际释放    = min(本次可释放, release_frozen_balance)

操作：
  release_frozen_balance -= actual_release
  balance.balance        += actual_release
  写入 UserBalanceLog(trade_item=FLOW_UNFREEZE)
```

每次解冻写一条日志，下次计算时用已记录日志的总额扣除已用流水，防止重复释放。
