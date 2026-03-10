"""
错误处理中间件测试

测试统一错误处理中间件的功能
"""
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from middleware.error_handler import ErrorHandlerMiddleware
from schemas.response import ErrorCode
from services.position_service import (
    InsufficientBalanceError,
    InvalidTimeframeError,
    InvalidSymbolError,
    PositionNotFoundError,
)
from services.settlement_service import PositionAlreadySettledError
from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError

# 创建测试应用
app = FastAPI()
app.add_middleware(ErrorHandlerMiddleware)


# 创建测试应用并添加测试路由
@app.get("/test/insufficient-balance")
async def route_insufficient_balance():
    """测试余额不足错误"""
    raise InsufficientBalanceError("可用余额不足")


@app.get("/test/invalid-timeframe")
async def route_invalid_timeframe():
    """测试无效时间周期错误"""
    raise InvalidTimeframeError("无效的时间周期")


@app.get("/test/invalid-symbol")
async def route_invalid_symbol():
    """测试无效交易对错误"""
    raise InvalidSymbolError("无效的交易对")


@app.get("/test/position-not-found")
async def route_position_not_found():
    """测试持仓不存在错误"""
    raise PositionNotFoundError("持仓不存在")


@app.get("/test/position-already-settled")
async def route_position_already_settled():
    """测试持仓已结算错误"""
    raise PositionAlreadySettledError("持仓已结算")


@app.get("/test/binance-api-error")
async def route_binance_api_error():
    """测试币安 API 错误"""
    raise DataSourceAPIError("币安 API 调用失败")


@app.get("/test/price-data-unavailable")
async def route_price_data_unavailable():
    """测试价格数据不可用错误"""
    raise PriceDataUnavailableError("价格数据不可用")


@app.get("/test/value-error")
async def route_value_error():
    """测试参数验证错误"""
    raise ValueError("参数验证失败")


@app.get("/test/unexpected-error")
async def route_unexpected_error():
    """测试未预期的错误"""
    raise RuntimeError("未预期的错误")


# 创建测试客户端
client = TestClient(app)


class TestErrorHandlerMiddleware:
    """错误处理中间件测试类"""
    
    def test_insufficient_balance_error(self):
        """测试余额不足错误处理"""
        response = client.get("/test/insufficient-balance")
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.INSUFFICIENT_BALANCE
        assert "Insufficient available balance" in data["error"]["message"]
    
    def test_invalid_timeframe_error(self):
        """测试无效时间周期错误处理"""
        response = client.get("/test/invalid-timeframe")
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.INVALID_TIMEFRAME
        assert "Invalid time interval" in data["error"]["message"]
        assert "supported_timeframes" in data["error"]["details"]
    
    def test_invalid_symbol_error(self):
        """测试无效交易对错误处理"""
        response = client.get("/test/invalid-symbol")
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.INVALID_SYMBOL
        assert "Invalid trading pair" in data["error"]["message"]
    
    def test_position_not_found_error(self):
        """测试持仓不存在错误处理"""
        response = client.get("/test/position-not-found")
        
        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.POSITION_NOT_FOUND
        assert "Position not found" in data["error"]["message"]
    
    def test_position_already_settled_error(self):
        """测试持仓已结算错误处理"""
        response = client.get("/test/position-already-settled")
        
        assert response.status_code == 409
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.POSITION_ALREADY_SETTLED
        assert "Position already settled" in data["error"]["message"]
    
    def test_binance_api_error(self):
        """测试币安 API 错误处理"""
        response = client.get("/test/binance-api-error")
        
        assert response.status_code == 503
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.BINANCE_API_ERROR
        assert "Binance API call failed" in data["error"]["message"]
    
    def test_price_data_unavailable_error(self):
        """测试价格数据不可用错误处理"""
        response = client.get("/test/price-data-unavailable")
        
        assert response.status_code == 503
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.PRICE_DATA_UNAVAILABLE
        assert "Price data unavailable" in data["error"]["message"]
    
    def test_value_error(self):
        """测试参数验证错误处理"""
        response = client.get("/test/value-error")
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.INVALID_AMOUNT
        assert "Parameter validation failed" in data["error"]["message"]
    
    def test_unexpected_error(self):
        """测试未预期的错误处理"""
        response = client.get("/test/unexpected-error")
        
        assert response.status_code == 500
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == ErrorCode.INTERNAL_ERROR
        assert "Internal server error" in data["error"]["message"]
        # 不应该暴露错误详情
        assert data["error"]["details"] is None
    
    def test_error_response_format(self):
        """测试错误响应格式的一致性"""
        response = client.get("/test/insufficient-balance")
        
        data = response.json()
        # 验证响应结构
        assert "success" in data
        assert "error" in data
        assert "code" in data["error"]
        assert "message" in data["error"]
        assert "details" in data["error"]
        
        # 验证 success 字段为 False
        assert data["success"] is False
    
    def test_error_logging(self, caplog):
        """测试错误日志记录"""
        import logging
        
        with caplog.at_level(logging.WARNING):
            response = client.get("/test/insufficient-balance")
        
        # 验证日志记录
        assert "Insufficient balance error" in caplog.text
        assert response.status_code == 400
