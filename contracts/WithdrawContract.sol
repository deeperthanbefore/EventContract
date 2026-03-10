// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.3;

abstract contract ERC20 {
    function transferFrom(address _from, address _to, uint256 _value) external virtual returns (bool success);
    function transfer(address recipient, uint256 amount) external virtual returns (bool);
    function balanceOf(address account) external view virtual returns (uint256);
}

contract Modifier {
    address internal owner;
    bool public running = true;
    uint256 internal constant _NOT_ENTERED = 1;
    uint256 internal constant _ENTERED = 2;
    uint256 internal _status;

    // 多授权地址支持
    mapping(address => bool) public approvedAddresses;
    address[] public approvedList;

    // ============ Modifier Events ============
    event ApproveAddressAdded(address indexed addr, uint256 timestamp);
    event ApproveAddressRemoved(address indexed addr, uint256 timestamp);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner, uint256 timestamp);
    event RunningStatusChanged(bool running, uint256 timestamp);

    modifier onlyOwner(){
        require(msg.sender == owner, "Modifier: The caller is not the creator");
        _;
    }

    modifier onlyApprove(){
        require(approvedAddresses[msg.sender] || msg.sender == owner, "Modifier: The caller is not approved");
        _;
    }

    modifier nonReentrant() {
        require(_status != _ENTERED, "ReentrancyGuard: reentrant call");
        _status = _ENTERED;
        _;
        _status = _NOT_ENTERED;
    }

    modifier isRunning {
        require(running, "Modifier: No Running");
        _;
    }

    constructor() {
        owner = msg.sender;
        _status = _NOT_ENTERED;
    }

    /// @notice 添加授权地址
    function addApproveAddress(address addr) public onlyOwner {
        require(addr != address(0), "Modifier: zero address");
        if (!approvedAddresses[addr]) {
            approvedAddresses[addr] = true;
            approvedList.push(addr);
            emit ApproveAddressAdded(addr, block.timestamp);
        }
    }

    /// @notice 移除授权地址
    function removeApproveAddress(address addr) public onlyOwner {
        require(approvedAddresses[addr], "Modifier: address not approved");
        approvedAddresses[addr] = false;
        // 从数组中移除（用最后一个元素替换）
        for (uint256 i = 0; i < approvedList.length; i++) {
            if (approvedList[i] == addr) {
                approvedList[i] = approvedList[approvedList.length - 1];
                approvedList.pop();
                break;
            }
        }
        emit ApproveAddressRemoved(addr, block.timestamp);
    }

    /// @notice 查询地址是否被授权（approvedAddresses mapping 已是 public，此函数额外包含 owner 判断）
    function isApproved(address addr) public view returns (bool) {
        return approvedAddresses[addr] || addr == owner;
    }

    /// @notice 获取所有授权地址列表
    function getApprovedAddresses() public view returns (address[] memory) {
        return approvedList;
    }

    /// @notice 获取合约 owner
    function getOwner() public view returns (address) {
        return owner;
    }

    function transferOwnership(address newOwner) public onlyOwner {
        require(newOwner != address(0), "Modifier: new owner is the zero address");
        address previousOwner = owner;
        owner = newOwner;
        emit OwnershipTransferred(previousOwner, newOwner, block.timestamp);
    }

    function startStop() public onlyOwner returns (bool success) {
        if (running) { running = false; } else { running = true; }
        emit RunningStatusChanged(running, block.timestamp);
        return true;
    }
}

library SafeMath {
    function add(uint256 a, uint256 b) internal pure returns (uint256) {
        uint256 c = a + b;
        require(c >= a, "SafeMath: addition overflow");
        return c;
    }
    function sub(uint256 a, uint256 b) internal pure returns (uint256) {
        require(b <= a, "SafeMath: subtraction overflow");
        return a - b;
    }
    function mul(uint256 a, uint256 b) internal pure returns (uint256) {
        if (a == 0) { return 0; }
        uint256 c = a * b;
        require(c / a == b, "SafeMath: multiplication overflow");
        return c;
    }
    function div(uint256 a, uint256 b) internal pure returns (uint256) {
        require(b > 0, "SafeMath: division by zero");
        uint256 c = a / b;
        return c;
    }
}

contract WithdrawContract is Modifier {

    using SafeMath for uint256;

    // ============ Tokens ============
    ERC20 public usdtToken;
    ERC20 public takerToken;

    // ============ Minimum Withdrawal ============
    uint256 public minWithdrawUsdt;     // Min USDT withdrawal amount
    uint256 public minWithdrawTaker;    // Min TAKER withdrawal amount

    // ============ Fee Configuration (fixed amount) ============
    uint256 public usdtFee;             // USDT fixed fee
    uint256 public takerFee;            // TAKER fixed fee

    // ============ Replay Protection ============
    mapping(uint256 => bool) public orderProcessed;

    // ============ Events ============
    event Withdraw(
        address indexed to,
        address indexed token,
        uint256 amount,
        uint256 fee,
        uint256 actualAmount,
        uint256 orderId,
        uint256 timestamp
    );
    event TokenAddressChanged(string tokenName, address indexed oldAddress, address indexed newAddress, uint256 timestamp);
    event MinWithdrawChanged(string tokenName, uint256 oldValue, uint256 newValue, uint256 timestamp);
    event FeeChanged(string tokenName, uint256 oldValue, uint256 newValue, uint256 timestamp);
    event EmergencyWithdraw(address indexed token, address indexed to, uint256 amount, uint256 timestamp);

    // ============ Constructor ============
    constructor() {
        // USDT: min 10, fee 1
        minWithdrawUsdt = 10 * 1e18;        // 10 USDT
        usdtFee = 1 * 1e18;                 // 1 USDT

        // TAKER: min 100, fee 50
        minWithdrawTaker = 100 * 1e18;       // 100 TAKER
        takerFee = 50 * 1e18;                // 50 TAKER
    }

    // ============ Core Withdrawal Functions ============

    /// @notice Withdraw USDT (only callable by approveAddress or owner)
    /// @param toAddress   User wallet address
    /// @param amountToWei Withdrawal amount before fee deduction (with decimals)
    /// @param orderId     Backend withdrawal record ID (replay protection)
    function withdrawUsdt(
        address toAddress,
        uint256 amountToWei,
        uint256 orderId
    ) external isRunning nonReentrant onlyApprove {
        require(!orderProcessed[orderId], "Order already processed");
        require(toAddress != address(0), "Invalid address");
        require(address(usdtToken) != address(0), "USDT token not set");

        // Check minimum withdrawal amount
        require(amountToWei >= minWithdrawUsdt, "Below minimum withdraw amount");

        // Calculate fee and actual amount
        uint256 fee = usdtFee;
        require(amountToWei > fee, "Amount must be greater than fee");
        uint256 actualAmount = amountToWei.sub(fee);

        // Transfer actual amount to user, fee stays in contract
        require(usdtToken.transfer(toAddress, actualAmount), "USDT transfer failed");

        // Update state
        orderProcessed[orderId] = true;

        emit Withdraw(toAddress, address(usdtToken), amountToWei, fee, actualAmount, orderId, block.timestamp);
    }

    /// @notice Withdraw TAKER (only callable by approveAddress or owner)
    /// @param toAddress   User wallet address
    /// @param amountToWei Withdrawal amount before fee deduction (with decimals)
    /// @param orderId     Backend withdrawal record ID (replay protection)
    function withdrawTaker(
        address toAddress,
        uint256 amountToWei,
        uint256 orderId
    ) external isRunning nonReentrant onlyApprove {
        require(!orderProcessed[orderId], "Order already processed");
        require(toAddress != address(0), "Invalid address");
        require(address(takerToken) != address(0), "TAKER token not set");

        // Check minimum withdrawal amount
        require(amountToWei >= minWithdrawTaker, "Below minimum withdraw amount");

        // Calculate fee and actual amount
        uint256 fee = takerFee;
        require(amountToWei > fee, "Amount must be greater than fee");
        uint256 actualAmount = amountToWei.sub(fee);

        // Transfer actual amount to user, fee stays in contract
        require(takerToken.transfer(toAddress, actualAmount), "TAKER transfer failed");

        // Update state
        orderProcessed[orderId] = true;

        emit Withdraw(toAddress, address(takerToken), amountToWei, fee, actualAmount, orderId, block.timestamp);
    }

    // ============ Admin Functions (onlyOwner) ============

    function setUsdtToken(address _token) public onlyOwner {
        address oldToken = address(usdtToken);
        usdtToken = ERC20(_token);
        emit TokenAddressChanged("USDT", oldToken, _token, block.timestamp);
    }

    function setTakerToken(address _token) public onlyOwner {
        address oldToken = address(takerToken);
        takerToken = ERC20(_token);
        emit TokenAddressChanged("TAKER", oldToken, _token, block.timestamp);
    }

    function setMinWithdrawUsdt(uint256 _min) public onlyOwner {
        uint256 oldMin = minWithdrawUsdt;
        minWithdrawUsdt = _min;
        emit MinWithdrawChanged("USDT", oldMin, _min, block.timestamp);
    }

    function setMinWithdrawTaker(uint256 _min) public onlyOwner {
        uint256 oldMin = minWithdrawTaker;
        minWithdrawTaker = _min;
        emit MinWithdrawChanged("TAKER", oldMin, _min, block.timestamp);
    }

    function setUsdtFee(uint256 _fee) public onlyOwner {
        uint256 oldFee = usdtFee;
        usdtFee = _fee;
        emit FeeChanged("USDT", oldFee, _fee, block.timestamp);
    }

    function setTakerFee(uint256 _fee) public onlyOwner {
        uint256 oldFee = takerFee;
        takerFee = _fee;
        emit FeeChanged("TAKER", oldFee, _fee, block.timestamp);
    }

    /// @notice Emergency withdraw tokens from contract (owner only)
    function emergencyWithdraw(
        address tokenAddress,
        address toAddress,
        uint256 amount
    ) public onlyOwner {
        require(tokenAddress != address(0), "Invalid token address");
        require(toAddress != address(0), "Invalid to address");
        require(amount > 0, "Amount must be greater than 0");
        require(ERC20(tokenAddress).transfer(toAddress, amount), "Emergency transfer failed");
        emit EmergencyWithdraw(tokenAddress, toAddress, amount, block.timestamp);
    }

    // ============ View Functions ============

    /// @notice Get USDT balance of this contract
    function getUsdtBalance() public view returns (uint256) {
        return usdtToken.balanceOf(address(this));
    }

    /// @notice Get TAKER balance of this contract
    function getTakerBalance() public view returns (uint256) {
        return takerToken.balanceOf(address(this));
    }
}
