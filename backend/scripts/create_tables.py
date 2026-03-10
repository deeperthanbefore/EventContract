import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from database import async_engine, Base
from models.financing_product import FinancingProduct
from models.member_financing import MemberFinancing
from models.flash_swap_record import FlashSwapRecord
from models.withdraw_record import WithdrawRecord
from models.recharge_record import RechargeRecord
from models.data_dictionary import DataDictionary
from models.message import Message
from models.message_category import MessageCategory
from models.coin_info import CoinInfo
from models.user_insurance_wallet import UserInsuranceWallet
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from models.insurance_pool import InsurancePool
from models.insurance_pool_log import InsurancePoolLog
from models.upload_file import UploadFile
from models.power_params import PowerParams
from models.power_level_params import PowerLevelParams
from models.user_power_wallet import UserPowerWallet
from models.user_power_wallet_log import UserPowerWalletLog
from models.user_investment import UserInvestment
from models.power_release_params import PowerReleaseParams
from models.user_release_frozen_balance_log import UserReleaseFrozenBalanceLog
from models.user_acceleration_quota_log import UserAccelerationQuotaLog

async def main():
    async with async_engine.begin() as conn:
        def _create(sync_conn):
            Base.metadata.create_all(
                bind=sync_conn,
                tables=[
                    FinancingProduct.__table__,
                    MemberFinancing.__table__,
                    FlashSwapRecord.__table__,
                    WithdrawRecord.__table__,
                    RechargeRecord.__table__,
                    DataDictionary.__table__,
                    Message.__table__,
                    MessageCategory.__table__,
                    CoinInfo.__table__,
                    UserInsuranceWallet.__table__,
                    UserInsuranceWalletLog.__table__,
                    InsurancePool.__table__,
                    InsurancePoolLog.__table__,
                    UploadFile.__table__,
                    PowerParams.__table__,
                    PowerLevelParams.__table__,
                    UserPowerWallet.__table__,
                    UserPowerWalletLog.__table__,
                    UserInvestment.__table__,
                    PowerReleaseParams.__table__,
                    UserReleaseFrozenBalanceLog.__table__,
                    UserAccelerationQuotaLog.__table__,
                ],
            )

        await conn.run_sync(_create)


if __name__ == "__main__":
    asyncio.run(main())
