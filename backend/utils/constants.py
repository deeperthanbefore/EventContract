"""
项目常量定义模块

集中管理项目中使用的所有常量，按功能进行分类
"""


class Constants:
    """常量"""

    # 锁文件路径
    DISTRIBUTION_HANDLE_LOCK = "distribution_handle.lock"

    # 平台币符号
    PLATFORM_TOKEN_SYMBOL = "TAKER"

    # 处理类型
    HANDLE_TYPE = {
        "REGISTER": 0,  # 注册
        "CREATE_ORDER": 1,      # 下单
        "RECHARGE": 2,          # 充值
        "PURCHASE_FUND": 3,     # 申购基金
    }

    # 处理状态
    HANDLE_STATUS = {
        "UNPROCESSED": 0,  # 未处理
        "PROCESSED": 1     # 已处理
    }

    # 交易类型
    TRADE_TYPE = {
        "INCOME": 0,   # 收入
        "EXPENSE": 1   # 支出
    }

    # 保险钱包类型
    INSURANCE_WALLET_TYPE = {
        "BALANCE": 0,   # 余额
        "LOCKED_BALANCE": 1,   # 锁定余额
    }

    # 交易项目（可根据业务需求扩展）
    TRADE_ITEM = {
        "DEPOSIT": 0,               # 充值
        "WITHDRAWAL": 1,            # 提现
        "FLASH_SWAP": 2,            # 闪兑
        "JOIN_FINANCING": 3,        # 参与理财
        "FINANCING_INCOME": 4,      # 理财收益
        "FINANCING_PRINCIPAL": 5,   # 理财本金
        "TEAM_REWARD": 6,           # 理财团队奖励
        "FLAT_REWARD": 7,           # 理财平级奖励
        "CREATE_ORDER": 8,          # 创建订单
        "ORDER_SETTLEMENT": 9,      # 订单结算
        "NODE_PURCHASE": 10,        # 购买节点
        "TRANSFER": 11,             # 资金划转
        "INSURANCE_EXPENSE": 12,    # 保险费用
        "PURCHASE_PRIVILEGE": 13,  # 购买权限
        "REGISTER_GIFT": 14,  # 注册赠送
        "INSURANCE_COMPENSATION": 15,  # 保险赔付
        "FLOW_UNFREEZE": 16,           # 流水解冻
        "ACCELERATION_RELEASE": 17,    # 加速释放
        "INVITE_REWARD": 18,           # 邀请奖励
        "ADMIN_ADJUSTMENT": 19,        # 管理员调节
        "CONTRACT_TEAM_REWARD": 20,     # 合约交易团队奖励
        "CONTRACT_FLAT_REWARD": 21, # 合约交易平级奖励
    }

    MAX_TEAM_LEVEL = 9  # 最大团队等级
