"""
申购算力全流程测试脚本

使用方法:
1. 修改下方配置（私钥、合约地址等）
2. 确保钱包有足够的 BNB（gas费）、USDT 和 TAKER 测试币
3. 先 approve 授权（首次运行设 STEP = "approve"）
4. 再执行 join（设 STEP = "join"）
5. 最后扫描区块并处理（设 STEP = "scan"）
6. 或者一步到位（设 STEP = "all"）

python scripts/test_join_flow.py
"""

import asyncio
import json
import sys
import os
from decimal import Decimal
from web3 import Web3
from eth_account import Account

# ============ 配置区 ============
# 用户私钥（⚠️ 仅用于测试网，切勿在主网使用）
PRIVATE_KEY = "YOUR_PRIVATE_KEY_HERE"

# BSC Testnet RPC
BSC_NODE_URL = "https://data-seed-prebsc-1-s1.binance.org:8545"

# 项目合约地址（新部署的）
PROJECT_CONTRACT_ADDRESS = "0xBE01FfECe6b37DB117F100Ff6F690dE2b82f2B4C"

# 代币地址（BSC Testnet）
USDT_ADDRESS = "0xD4Da02aA780b257D3AB7cD4A9F8E50dDf1B6aFE1"
TAKER_ADDRESS = "0xF54c07A0E548fAE39224C665FdB55CEa9FDd7743"

# 申购金额（单位：token，会自动转成 wei）
JOIN_AMOUNT = Decimal("100")       # 总金额
TAKER_AMOUNT = Decimal("50")       # TAKER 数量
USDT_AMOUNT = Decimal("50")        # USDT 数量

# 执行步骤: "approve" / "join" / "scan" / "all"
STEP = "all"
# ================================

# ERC20 ABI（只需要 approve, allowance, balanceOf）
ERC20_ABI = json.loads('''[
    {"constant":false,"inputs":[{"name":"spender","type":"address"},{"name":"amount","type":"uint256"}],"name":"approve","outputs":[{"name":"","type":"bool"}],"type":"function"},
    {"constant":true,"inputs":[{"name":"owner","type":"address"},{"name":"spender","type":"address"}],"name":"allowance","outputs":[{"name":"","type":"uint256"}],"type":"function"},
    {"constant":true,"inputs":[{"name":"account","type":"address"}],"name":"balanceOf","outputs":[{"name":"","type":"uint256"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"decimals","outputs":[{"name":"","type":"uint8"}],"type":"function"},
    {"constant":true,"inputs":[],"name":"symbol","outputs":[{"name":"","type":"string"}],"type":"function"}
]''')

# PlanetProject ABI（只需要 join）
PROJECT_ABI = json.loads('''[
    {"inputs":[{"name":"amountToWei","type":"uint256"},{"name":"unxAmountToWei","type":"uint256"},{"name":"usdtAmountToWei","type":"uint256"}],"name":"join","outputs":[],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[],"name":"running","outputs":[{"name":"","type":"bool"}],"stateMutability":"view","type":"function"}
]''')

MAX_APPROVE = 2 ** 256 - 1


def get_web3():
    w3 = Web3(Web3.HTTPProvider(BSC_NODE_URL))
    if not w3.is_connected():
        print("❌ 无法连接到 BSC Testnet")
        sys.exit(1)
    print(f"✅ 已连接 BSC Testnet, chainId={w3.eth.chain_id}")
    return w3


def get_account(w3):
    account = Account.from_key(PRIVATE_KEY)
    balance = w3.eth.get_balance(account.address)
    print(f"📍 钱包地址: {account.address}")
    print(f"💰 BNB 余额: {Web3.from_wei(balance, 'ether')} BNB")
    return account


def check_token_balance(w3, token_address, account_address, label="Token"):
    contract = w3.eth.contract(address=Web3.to_checksum_address(token_address), abi=ERC20_ABI)
    balance = contract.functions.balanceOf(account_address).call()
    decimals = contract.functions.decimals().call()
    human_balance = Decimal(balance) / Decimal(10 ** decimals)
    print(f"💰 {label} 余额: {human_balance}")
    return balance, decimals


def send_tx(w3, account, tx):
    """签名并发送交易，等待确认"""
    tx['nonce'] = w3.eth.get_transaction_count(account.address)
    tx['gas'] = w3.eth.estimate_gas(tx)
    tx['gasPrice'] = w3.eth.gas_price
    tx['chainId'] = w3.eth.chain_id

    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"📤 交易已发送: {tx_hash.hex()}")

    print("⏳ 等待确认...")
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    if receipt['status'] == 1:
        print(f"✅ 交易成功! 区块号: {receipt['blockNumber']}")
    else:
        print(f"❌ 交易失败! receipt: {receipt}")
    return receipt


def step_approve(w3, account):
    """Step 1: 授权 USDT 和 TAKER 给项目合约"""
    print("\n" + "=" * 50)
    print("Step 1: Approve 授权")
    print("=" * 50)

    project_addr = Web3.to_checksum_address(PROJECT_CONTRACT_ADDRESS)

    for token_addr, label in [(USDT_ADDRESS, "USDT"), (TAKER_ADDRESS, "TAKER")]:
        token_addr = Web3.to_checksum_address(token_addr)
        contract = w3.eth.contract(address=token_addr, abi=ERC20_ABI)

        # 检查当前 allowance
        allowance = contract.functions.allowance(account.address, project_addr).call()
        print(f"\n{label} 当前授权额度: {Web3.from_wei(allowance, 'ether')}")

        if allowance > 0:
            print(f"  ✅ {label} 已授权，跳过")
            continue

        # 发送 approve 交易
        print(f"  📝 正在授权 {label}...")
        tx = contract.functions.approve(project_addr, MAX_APPROVE).build_transaction({
            'from': account.address,
        })
        send_tx(w3, account, tx)

    print("\n✅ 授权完成!")


def step_join(w3, account):
    """Step 2: 调用合约 join 方法"""
    print("\n" + "=" * 50)
    print("Step 2: 调用 join 申购算力")
    print("=" * 50)

    # 检查余额
    check_token_balance(w3, USDT_ADDRESS, account.address, "USDT")
    check_token_balance(w3, TAKER_ADDRESS, account.address, "TAKER")

    # 转为 wei
    amount_wei = int(JOIN_AMOUNT * Decimal(10 ** 18))
    taker_wei = int(TAKER_AMOUNT * Decimal(10 ** 18))
    usdt_wei = int(USDT_AMOUNT * Decimal(10 ** 18))

    print(f"\n📝 申购参数:")
    print(f"  总金额: {JOIN_AMOUNT}")
    print(f"  TAKER:  {TAKER_AMOUNT}")
    print(f"  USDT:   {USDT_AMOUNT}")

    # 检查合约是否 running
    project_addr = Web3.to_checksum_address(PROJECT_CONTRACT_ADDRESS)
    contract = w3.eth.contract(address=project_addr, abi=PROJECT_ABI)
    running = contract.functions.running().call()
    print(f"  合约 running: {running}")
    if not running:
        print("❌ 合约已暂停，无法申购")
        return None

    # 调用 join
    tx = contract.functions.join(amount_wei, taker_wei, usdt_wei).build_transaction({
        'from': account.address,
    })
    receipt = send_tx(w3, account, tx)

    print(f"\n📋 交易详情:")
    print(f"  Hash: {receipt['transactionHash'].hex()}")
    print(f"  区块号: {receipt['blockNumber']}")
    print(f"  Gas 消耗: {receipt['gasUsed']}")

    return receipt


def step_scan(w3, block_number, tx_hash):
    """Step 3: 模拟后端扫描区块"""
    print("\n" + "=" * 50)
    print(f"Step 3: 扫描区块 {block_number}")
    print("=" * 50)

    # 获取区块数据
    block = w3.eth.get_block(block_number, full_transactions=True)
    print(f"📦 区块 {block_number} 包含 {len(block['transactions'])} 笔交易")

    project_addr = PROJECT_CONTRACT_ADDRESS.lower()
    join_sig = "0xf3ce733a"

    found = False
    for tx in block['transactions']:
        to_address = tx.get('to', '')
        if not to_address:
            continue
        if to_address.lower() != project_addr:
            continue

        input_data = tx['input'].hex() if isinstance(tx['input'], bytes) else tx['input']
        if not input_data or len(input_data) < 10:
            continue

        selector = input_data[:10].lower()
        if selector == join_sig:
            found = True
            print(f"\n🎯 找到 join 交易!")
            print(f"  Hash: {tx['hash'].hex()}")
            print(f"  From: {tx['from']}")

            # 解析参数
            data_hex = input_data[10:]
            segments = [data_hex[i:i + 64] for i in range(0, len(data_hex), 64)]
            if len(segments) >= 3:
                amount = Decimal(int(segments[-3], 16)) / Decimal("1e18")
                token_qty = Decimal(int(segments[-2], 16)) / Decimal("1e18")
                usdt_qty = Decimal(int(segments[-1], 16)) / Decimal("1e18")
                print(f"  总金额: {amount}")
                print(f"  TAKER 数量: {token_qty}")
                print(f"  USDT 数量: {usdt_qty}")

    if not found:
        print("❌ 未在该区块中找到 join 交易")

    # 检查交易 receipt
    print(f"\n📋 交易回执:")
    receipt = w3.eth.get_transaction_receipt(tx_hash)
    status_str = "成功 ✅" if receipt['status'] == 1 else "失败 ❌"
    print(f"  状态: {status_str}")

    print(f"\n💡 后端处理:")
    print(f"  请调用管理员接口扫描此区块:")
    print(f"  GET /api/v1/admin/block-scan?block_number={block_number}")
    print(f"  或等待 block-interval-scan 定时任务自动扫描")


def main():
    if PRIVATE_KEY == "YOUR_PRIVATE_KEY_HERE":
        print("❌ 请先在脚本中设置 PRIVATE_KEY")
        sys.exit(1)

    w3 = get_web3()
    account = get_account(w3)

    if STEP in ("approve", "all"):
        step_approve(w3, account)

    receipt = None
    if STEP in ("join", "all"):
        receipt = step_join(w3, account)

    if STEP == "scan" or (STEP == "all" and receipt):
        if receipt:
            block_number = receipt['blockNumber']
            tx_hash = receipt['transactionHash']
        else:
            # 手动指定区块号和交易 hash
            block_number = int(input("请输入区块号: "))
            tx_hash = input("请输入交易 Hash: ")
        step_scan(w3, block_number, tx_hash)

    print("\n" + "=" * 50)
    print("🎉 测试完成!")
    print("=" * 50)


if __name__ == "__main__":
    main()
