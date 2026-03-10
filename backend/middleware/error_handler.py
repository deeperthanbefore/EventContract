"""
错误处理中间件

提供统一的异常处理和错误响应格式化
"""
import json
import logging
import traceback
import time

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from sqlalchemy.exc import SQLAlchemyError

from schemas.response import ErrorCode, ErrorDetail, ErrorResponse
from services.position_service import (
    InsufficientBalanceError,
    InvalidTimeframeError,
    InvalidSymbolError,
    PositionNotFoundError,
    OPEN_POSITION_TIMEFRAMES,
)
from services.settlement_service import PositionAlreadySettledError
from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError

# 配置日志
logger = logging.getLogger(__name__)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """
    错误处理中间件
    
    捕获应用中的所有异常，转换为统一的错误响应格式
    """
    
    async def dispatch(self, request: Request, call_next):
        """
        处理请求并捕获异常
        
        Args:
            request: HTTP 请求
            call_next: 下一个中间件或路由处理器
        
        Returns:
            Response: HTTP 响应
        """
        try:
            # 记录入参
            method = request.method
            path = request.url.path
            query = str(request.url.query) if request.url.query else ""
            req_body = None
            if method in ("POST", "PUT", "PATCH"):
                try:
                    req_body_bytes = await request.body()
                    req_body = req_body_bytes.decode("utf-8")[:2000]
                except Exception:
                    req_body = "<read error>"

            log_prefix = f"[{method} {path}{'?' + query if query else ''}]"
            logger.info(f"{log_prefix} 入参: {req_body or '-'}")

            # 调用下一个处理器
            response = await call_next(request)

            # 记录出参（跳过 SSE 流式响应）
            content_type = response.headers.get("content-type", "")
            is_streaming = "text/event-stream" in content_type
            if not is_streaming and hasattr(response, "body_iterator"):
                resp_body_parts = []
                async for chunk in response.body_iterator:
                    if isinstance(chunk, bytes):
                        resp_body_parts.append(chunk)
                    else:
                        resp_body_parts.append(chunk.encode("utf-8"))
                resp_body_bytes = b"".join(resp_body_parts)
                resp_body_str = resp_body_bytes.decode("utf-8")[:2000]
                logger.info(f"{log_prefix} 出参({response.status_code}): {resp_body_str}")
                # 重新构建 response
                response = Response(
                    content=resp_body_bytes,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type=response.media_type,
                )

            return response
            
        except InsufficientBalanceError as e:
            # 余额不足错误
            logger.warning(
                f"Insufficient balance error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "InsufficientBalanceError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.INSUFFICIENT_BALANCE,
                message="Insufficient available balance",
                details={"error": str(e)},
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        except InvalidTimeframeError as e:
            # 无效时间周期错误
            error_message = str(e)
            is_not_opened = error_message == "Not open yet"
            logger.warning(
                f"Invalid timeframe error: {error_message}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "InvalidTimeframeError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.INVALID_TIMEFRAME,
                message="Not open yet" if is_not_opened else "Invalid time interval",
                details={
                    "error": error_message,
                    "supported_timeframes": sorted(list(OPEN_POSITION_TIMEFRAMES)),
                    "unsupported_timeframes": ["4h", "1d", "1w"]
                },
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        except InvalidSymbolError as e:
            # 无效交易对错误
            logger.warning(
                f"Invalid symbol error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "InvalidSymbolError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.INVALID_SYMBOL,
                message="Invalid trading pair",
                details={"error": str(e)},
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        except PositionNotFoundError as e:
            # 持仓不存在错误
            logger.warning(
                f"Position not found error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "PositionNotFoundError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.POSITION_NOT_FOUND,
                message="Position not found",
                details={"error": str(e)},
                status_code=status.HTTP_404_NOT_FOUND
            )
        
        except PositionAlreadySettledError as e:
            # 持仓已结算错误
            logger.warning(
                f"Position already settled error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "PositionAlreadySettledError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.POSITION_ALREADY_SETTLED,
                message="Position already settled",
                details={"error": str(e)},
                status_code=status.HTTP_409_CONFLICT
            )
        
        except DataSourceAPIError as e:
            # 币安 API 错误
            logger.error(
                f"Binance API error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "DataSourceAPIError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.BINANCE_API_ERROR,
                message="Binance API call failed",
                details={"error": str(e)},
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        
        except PriceDataUnavailableError as e:
            # 价格数据不可用错误
            logger.error(
                f"Price data unavailable error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "PriceDataUnavailableError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.PRICE_DATA_UNAVAILABLE,
                message="Price data unavailable",
                details={"error": str(e)},
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        
        except SQLAlchemyError as e:
            # 数据库错误
            logger.error(
                f"Database error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "SQLAlchemyError",
                    "traceback": traceback.format_exc()
                }
            )
            return self._create_error_response(
                code=ErrorCode.DATABASE_ERROR,
                message="Database operation failed",
                details=None,  # 不暴露数据库错误详情
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
        except ValueError as e:
            # 参数验证错误
            error_message = str(e) if e.args else "Parameter validation failed"
            logger.warning(
                f"Validation error: {error_message}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": "ValueError"
                }
            )
            return self._create_error_response(
                code=ErrorCode.INVALID_AMOUNT,
                message="Parameter validation failed",
                details={"error": error_message},
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        except Exception as e:
            # 未预期的错误
            logger.error(
                f"Unexpected error: {str(e)}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": type(e).__name__,
                    "traceback": traceback.format_exc()
                }
            )
            return self._create_error_response(
                code=ErrorCode.INTERNAL_ERROR,
                message="Internal server error",
                details=None,  # 不暴露内部错误详情
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @staticmethod
    def _create_error_response(
        code: str,
        message: str,
        details: dict = None,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    ) -> JSONResponse:
        """
        创建统一格式的错误响应
        
        Args:
            code: 错误代码
            message: 错误消息
            details: 错误详情（可选）
            status_code: HTTP 状态码
        
        Returns:
            JSONResponse: JSON 格式的错误响应
        """
        error_response = ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=code,
                message=message,
                details=details
            )
        )
        
        return JSONResponse(
            status_code=status_code,
            content=error_response.model_dump()
        )
