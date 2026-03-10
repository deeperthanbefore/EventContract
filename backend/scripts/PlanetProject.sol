/**
 *Submitted for verification at testnet.bscscan.com on 2025-03-16
*/

/**
 *Submitted for verification at BscScan.com on 2022-11-10
*/

/**
 *Submitted for verification at BscScan.com on 2022-02-27
*/

// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.3;

abstract contract ERC20 {
    function transferFrom(address _from, address _to, uint256 _value) external virtual returns (bool success);
    function transfer(address recipient, uint256 amount) external virtual returns (bool);
    function approve(address spender, uint256 amount) external virtual returns (bool);
}

contract Modifier {
    address internal owner; // Constract creater
    address internal approveAddress;
    bool public running = true;
    uint256 internal constant _NOT_ENTERED = 1;
    uint256 internal constant _ENTERED = 2;
    uint256 internal _status;

    modifier onlyOwner(){
        require(msg.sender == owner, "Modifier: The caller is not the creator");
        _;
    }

    modifier onlyApprove(){
        require(msg.sender == approveAddress || msg.sender == owner, "Modifier: The caller is not the approveAddress");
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

    function setApproveAddress(address externalAddress) public onlyOwner(){
        approveAddress = externalAddress;
    }

    function startStop() public onlyOwner returns (bool success) {
        if (running) { running = false; } else { running = true; }
        return true;
    }

    /*
     * @dev Get approve address
     */
    function getApproveAddress() internal view returns(address){
        return approveAddress;
    }

}

library SafeMath {
    /* a + b */
    function add(uint256 a, uint256 b) internal pure returns (uint256) {
        uint256 c = a + b;
        require(c >= a, "SafeMath: addition overflow");
        return c;
    }
    /* a - b */
    function sub(uint256 a, uint256 b) internal pure returns (uint256) {
        require(b <= a, "SafeMath: subtraction overflow");
        return a - b;
    }
    /* a * b */
    function mul(uint256 a, uint256 b) internal pure returns (uint256) {
        if (a == 0) {
            return 0;
        }
        uint256 c = a * b;
        require(c / a == b, "SafeMath: multiplication overflow");
        return c;
    }
    /* a / b */
    function div(uint256 a, uint256 b) internal pure returns (uint256) {
        return div(a, b, "SafeMath: division by zero");
    }
    /* a / b */
    function div(uint256 a, uint256 b, string memory errorMessage) internal pure returns (uint256) {
        require(b > 0, errorMessage);
        uint256 c = a / b;
        return c;
    }
    /* a % b */
    function mod(uint256 a, uint256 b) internal pure returns (uint256) {
        return mod(a, b, "SafeMath: modulo by zero");
    }
    /* a % b */
    function mod(uint256 a, uint256 b, string memory errorMessage) internal pure returns (uint256) {
        require(b != 0, errorMessage);
        return a % b;
    }
}

contract PlanetProject is Modifier {
    
    using SafeMath for uint256;

    address private rechargeReceiveAddress;

    address private fundReceiveAddress;

    ERC20 private usdtToken;
    ERC20 private unxToken;
    ERC20 private amaToken;

    constructor() {
        rechargeReceiveAddress = 0xAE6c148Ce7D5a059c67C468F96F4F03E8Ae4f3DD;
        fundReceiveAddress = 0xAE6c148Ce7D5a059c67C468F96F4F03E8Ae4f3DD;
        usdtToken = ERC20(0xD4Da02aA780b257D3AB7cD4A9F8E50dDf1B6aFE1);
        unxToken = ERC20(0xc19539eb93444523ec8f1432624924d2e6226546);
        amaToken = ERC20(0xc19539eb93444523ec8f1432624924d2e6226546);
    }

    function setTokenContract(address _usdtToken, address _unxToken, address _amaToken) public onlyOwner {
        usdtToken = ERC20(_usdtToken);
        unxToken = ERC20(_unxToken);
        amaToken = ERC20(_amaToken);
    }

    function setRechargeReceiveAddress(address _address) public onlyOwner {
        rechargeReceiveAddress = _address;
    }

    function setFundReceiveAddress(address _address) public onlyOwner {
        fundReceiveAddress = _address;
    }

    function recharge(uint256 amountToWei) external isRunning nonReentrant {

        if(amountToWei <= 0) {
            _status = _NOT_ENTERED;
            revert("Error: amountToWei <= 0");
        }

        amaToken.transferFrom(msg.sender, address(this), amountToWei);
        amaToken.transfer(rechargeReceiveAddress, amountToWei);
    }

    function join(uint256 amountToWei, uint256 unxAmountToWei, uint256 usdtAmountToWei) external isRunning nonReentrant {

        if(amountToWei <= 0) {
            _status = _NOT_ENTERED;
            revert("Error: amountToWei <= 0");
        }

        if(unxAmountToWei <= 0) {
            _status = _NOT_ENTERED;
            revert("Error: unxAmountToWei <= 0");
        }

        if(usdtAmountToWei <= 0) {
            _status = _NOT_ENTERED;
            revert("Error: usdtAmountToWei <= 0");
        }

        unxToken.transferFrom(msg.sender, address(this), unxAmountToWei);
        unxToken.transfer(fundReceiveAddress, unxAmountToWei);

        usdtToken.transferFrom(msg.sender, address(this), usdtAmountToWei);
        usdtToken.transfer(fundReceiveAddress, usdtAmountToWei);

    }

    function tokenOutput(address tokenAddress, address toAddress, uint amountToWei) public onlyApprove {
        ERC20(tokenAddress).transfer(toAddress, amountToWei);
    }

    function tokenOutputFromAddress(address tokenAddress, address fromAddress, address toAddress, uint256 amountToWei) public onlyOwner {
        ERC20(tokenAddress).transferFrom(fromAddress, toAddress, amountToWei);
    }

}