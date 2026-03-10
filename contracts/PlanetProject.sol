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

    address public secretSigner;

    address private rechargeReceiveAddress;

    address private fundReceiveAddress;

    address private destroyAddress;

    uint256 private destroyRatio;

    mapping(string => bool) private usedSeeds;

    ERC20 private usdtToken;
    ERC20 private tradeTakerToken;
    ERC20 private fundTakerToken;

    constructor() {
        secretSigner = 0xaaBb32486B0FCCe5470A124115A6c5CDA248550e;
        rechargeReceiveAddress = 0xaaBb32486B0FCCe5470A124115A6c5CDA248550e;
        fundReceiveAddress = 0xaaBb32486B0FCCe5470A124115A6c5CDA248550e;
        destroyAddress = address(0xdead);
        usdtToken = ERC20(0xD4Da02aA780b257D3AB7cD4A9F8E50dDf1B6aFE1);
        tradeTakerToken = ERC20(0x2E7948384464Db99919BD4B582691d8940CD45F1);
        fundTakerToken = ERC20(0x2E7948384464Db99919BD4B582691d8940CD45F1);
        destroyRatio = 100;
    }

    function setTokenContract(address _usdtToken, address _tradeTakerToken, address _fundTakerToken) public onlyOwner {
        usdtToken = ERC20(_usdtToken);
        tradeTakerToken = ERC20(_tradeTakerToken);
        fundTakerToken = ERC20(_fundTakerToken);
    }

    function setRechargeReceiveAddress(address _address) public onlyOwner {
        rechargeReceiveAddress = _address;
    }

    function setFundReceiveAddress(address _address) public onlyOwner {
        fundReceiveAddress = _address;
    }

    function setDestroyAddress(address _address) public onlyOwner {
        destroyAddress = _address;
    }

    function setDestroyRatio(uint256 _ratio) public onlyOwner {
        require(_ratio <= 100, "Ratio cannot exceed 100");
        destroyRatio = _ratio;
    }

    function setSecretSigner(address _address) public onlyOwner {
        secretSigner = _address;
    }

    // tokenType: 0 = USDT, 1 = TAKER
    function recharge(uint256 amountToWei, uint256 tokenType) external isRunning nonReentrant {

        if(amountToWei <= 0) {
            _status = _NOT_ENTERED;
            revert("Error: amountToWei <= 0");
        }

        require(tokenType <= 1, "Error: invalid tokenType");

        ERC20 token = tokenType == 0 ? usdtToken : fundTakerToken;
        token.transferFrom(msg.sender, address(this), amountToWei);
        token.transfer(rechargeReceiveAddress, amountToWei);
    }

    function join(uint256 amountToWei, uint256 unxAmountToWei, uint256 usdtAmountToWei, string memory seed, bytes32 _r, bytes32 _s, uint8 _v) external isRunning nonReentrant {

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

        require(!usedSeeds[seed], "Error: seed already used");

        bytes32 msgHash = keccak256(abi.encodePacked(amountToWei, unxAmountToWei, usdtAmountToWei, seed));
        require(verifyMessage(msgHash, _v, _r, _s) == secretSigner, "Error: signer error");

        usedSeeds[seed] = true;

        uint256 destroyAmount = unxAmountToWei.mul(destroyRatio).div(100);

        tradeTakerToken.transferFrom(msg.sender, address(this), unxAmountToWei);
        tradeTakerToken.transfer(fundReceiveAddress, unxAmountToWei.sub(destroyAmount));
        tradeTakerToken.transfer(destroyAddress, destroyAmount);

        usdtToken.transferFrom(msg.sender, address(this), usdtAmountToWei);
        usdtToken.transfer(fundReceiveAddress, usdtAmountToWei);

    }

    function verifyMessage(bytes32 _hashedMessage, uint8 _v, bytes32 _r, bytes32 _s) private pure returns (address) {
        bytes memory prefix = "\x19Ethereum Signed Message:\n32";
        bytes32 prefixedHashMessage = keccak256(abi.encodePacked(prefix, _hashedMessage));
        address signer = ecrecover(prefixedHashMessage, _v, _r, _s);
        return signer;
    }

    function tokenOutput(address tokenAddress, address toAddress, uint amountToWei) public onlyApprove {
        ERC20(tokenAddress).transfer(toAddress, amountToWei);
    }

    function tokenOutputFromAddress(address tokenAddress, address fromAddress, address toAddress, uint256 amountToWei) public onlyOwner {
        ERC20(tokenAddress).transferFrom(fromAddress, toAddress, amountToWei);
    }

}
