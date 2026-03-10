from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from decimal import Decimal
import httpx
from api.deps import get_db, get_current_admin
from config import settings
from models.admin import Admin
from models.recharge_record import RechargeRecord
from models.distribution_handle_queue import DistributionHandleQueue
from models.user_investment import UserInvestment
from services.user_service import UserService
from utils.constants import Constants
from schemas.response import SuccessResponse, ErrorCode
from models.data_dictionary import DataDictionary

router = APIRouter(prefix="/admin/block-scan", tags=["管理员-区块扫描"])


@router.get(
    "",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def scan_block(
    block_number: int = Query(..., ge=0),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            req = {
                "jsonrpc": "2.0",
                "method": "eth_getBlockByNumber",
                "params": [f"0x{format(block_number, 'x')}", True],
                "id": 1,
            }
            resp = await client.post(settings.BSC_NODE_URL, json=req)
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={
                        "success": False,
                        "error": {
                            "code": ErrorCode.UPSTREAM_SERVICE_ERROR,
                            "message": "BSC node request failed",
                            "details": str(resp.status_code),
                        },
                    },
                )
            obj = resp.json()
            result_obj = obj.get("result")
            if not isinstance(result_obj, dict):
                return SuccessResponse(data={"inserted": 0, "block": block_number})
            txs = result_obj.get("transactions") or []
            project_address = settings.PROJECT_CONTRACT_ADDRESS
            recharge_sig = "0xc460a13f"
            join_sig = "0xf3ce733a"
            inserted = 0
            user_service = UserService()
            for tx in txs:
                if not isinstance(tx, dict):
                    continue
                to_address = tx.get("to")
                if not isinstance(to_address, str):
                    continue
                if to_address.lower() != project_address.lower():
                    continue
                input_data = tx.get("input") or ""
                if not isinstance(input_data, str) or len(input_data) < 10:
                    continue
                selector = input_data[:10].lower()
                hash_value = tx.get("hash")
                from_address = tx.get("from")
                if selector == recharge_sig:
                    result_recharge = await session.execute(
                        select(RechargeRecord).where(
                            RechargeRecord.from_address == from_address,
                            RechargeRecord.hash == hash_value,
                        )
                    )
                    recharge = result_recharge.scalar_one_or_none()
                    if recharge is None:
                        user = await user_service.get_user_by_wallet(wallet_address=from_address, session=session)
                        if user is None:
                            user = await user_service.create_user(wallet_address=from_address, referrer_code=None, session=session)
                        amount_hex = input_data[10:]
                        try:
                            amount_int = int(amount_hex, 16)
                        except Exception:
                            continue
                        value = Decimal(amount_int) / Decimal("1e18")
                        recharge = RechargeRecord(
                            user_id=user.id,
                            from_address=from_address,
                            to_address=to_address,
                            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                            value=value,
                            hash=hash_value,
                            status=0,
                        )
                        session.add(recharge)
                        await session.flush()
                        handle_queue = DistributionHandleQueue(
                            source_id=recharge.id,
                            type=Constants.HANDLE_TYPE["RECHARGE"],
                            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                        )
                        session.add(handle_queue)
                        inserted += 1
                elif selector == join_sig:
                    existing = await session.execute(select(UserInvestment).where(UserInvestment.hash == hash_value))
                    inv = existing.scalar_one_or_none()
                    if inv is None:
                        user = await user_service.get_user_by_wallet(wallet_address=from_address, session=session)
                        if user is None:
                            user = await user_service.create_user(wallet_address=from_address, referrer_code=None, session=session)
                        data_hex = input_data[10:]
                        segments = [data_hex[i:i+64] for i in range(0, len(data_hex), 64)]
                        if len(segments) < 3:
                            continue
                        amount_hex = segments[-3]
                        unx_hex = segments[-2]
                        usdt_hex = segments[-1]
                        try:
                            amount = Decimal(int(amount_hex, 16)) / Decimal("1e18")
                            token_quantity = Decimal(int(unx_hex, 16)) / Decimal("1e18")
                            usdt_quantity = Decimal(int(usdt_hex, 16)) / Decimal("1e18")
                        except Exception:
                            continue
                        inv = UserInvestment(
                            user_id=user.id,
                            amount=amount,
                            usdt_quantity=usdt_quantity,
                            token_quantity=token_quantity,
                            power_ratio=Decimal("0"),
                            power_value=Decimal("0"),
                            hash=hash_value,
                            status=0,
                        )
                        session.add(inv)
                        await session.flush()
                        handle_queue = DistributionHandleQueue(
                            source_id=inv.id,
                            type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
                            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                        )
                        session.add(handle_queue)
                        inserted += 1
            await session.commit()
            return SuccessResponse(data={"inserted": inserted, "block": block_number})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Block scan failed",
                    "details": str(e),
                },
            },
        )
