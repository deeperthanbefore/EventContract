import { readFileSync } from 'fs';
import solc from 'solc';
import { ethers } from 'ethers';

// ========== 配置 ==========
const RPC_URL = 'https://bsc-testnet.blockpi.network/v1/rpc/b8443c276603040fb6eee8e459c1c454de8912ce';
const PRIVATE_KEY = '68ccf9b44a5465ec8c4d2412b8e00f9f30710bebbc6c138a74894de4ae7e178c';
const MOCK_USDT = '0xB39731aCd38B51cEcf24a12B3ddcE7d45d8748b4';
const MOCK_TAKER = '0x828f2419Dc1d95B58AccFdF0A7D877283894dF96';

// ========== 编译 ==========
const source = readFileSync('contracts/WithdrawContract.sol', 'utf8');
const input = JSON.stringify({
  language: 'Solidity',
  sources: { 'WithdrawContract.sol': { content: source } },
  settings: { outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object'] } } }
});

console.log('Compiling WithdrawContract...');
const output = JSON.parse(solc.compile(input));

if (output.errors) {
  const errors = output.errors.filter(e => e.severity === 'error');
  if (errors.length > 0) {
    console.error('Compilation errors:', errors);
    process.exit(1);
  }
  // 打印 warnings
  output.errors.filter(e => e.severity === 'warning').forEach(w => console.warn('Warning:', w.message));
}

const contractOutput = output.contracts['WithdrawContract.sol']['WithdrawContract'];
const abi = contractOutput.abi;
const bytecode = '0x' + contractOutput.evm.bytecode.object;

console.log('Compilation successful. ABI functions:', abi.filter(x => x.type === 'function').map(x => x.name));

// ========== 部署 ==========
const provider = new ethers.JsonRpcProvider(RPC_URL);
const wallet = new ethers.Wallet(PRIVATE_KEY, provider);

console.log('Deploying from:', wallet.address);

const factory = new ethers.ContractFactory(abi, bytecode, wallet);
const contract = await factory.deploy();
await contract.waitForDeployment();
const addr = await contract.getAddress();
console.log('WithdrawContract deployed at:', addr);

// ========== 配置代币 ==========
console.log('Setting USDT token...');
let tx = await contract.setUsdtToken(MOCK_USDT);
await tx.wait();
console.log('USDT token set.');

console.log('Setting TAKER token...');
tx = await contract.setTakerToken(MOCK_TAKER);
await tx.wait();
console.log('TAKER token set.');

// ========== 添加 owner 为授权地址 ==========
console.log('Adding owner as approved address...');
tx = await contract.addApproveAddress(wallet.address);
await tx.wait();
console.log('Owner added as approved address.');

// ========== Mint 代币到合约 ==========
const mintAbi = ['function mint(address,uint256)'];
const mintAmount = ethers.parseEther('10000000000'); // 100亿

console.log('Minting 10B USDT to contract...');
const usdt = new ethers.Contract(MOCK_USDT, mintAbi, wallet);
tx = await usdt.mint(addr, mintAmount);
await tx.wait();
console.log('USDT minted.');

console.log('Minting 10B TAKER to contract...');
const taker = new ethers.Contract(MOCK_TAKER, mintAbi, wallet);
tx = await taker.mint(addr, mintAmount);
await tx.wait();
console.log('TAKER minted.');

// ========== 验证 ==========
console.log('\n========== Verification ==========');
const ownerAddr = await contract.getOwner();
console.log('Owner:', ownerAddr);

const approvedList = await contract.getApprovedAddresses();
console.log('Approved addresses:', approvedList);

const isOwnerApproved = await contract.isApproved(wallet.address);
console.log('Owner is approved:', isOwnerApproved);

const balAbi = ['function balanceOf(address) view returns (uint256)'];
const usdtCheck = new ethers.Contract(MOCK_USDT, balAbi, provider);
const takerCheck = new ethers.Contract(MOCK_TAKER, balAbi, provider);
const ub = await usdtCheck.balanceOf(addr);
const tb = await takerCheck.balanceOf(addr);
console.log('Contract USDT balance:', ethers.formatEther(ub));
console.log('Contract TAKER balance:', ethers.formatEther(tb));

console.log('\n========== DONE ==========');
console.log('New WithdrawContract:', addr);
console.log('Remember to update backend config!');
