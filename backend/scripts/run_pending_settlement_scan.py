import logging
import sys
from pathlib import Path
import msgspec

sys.path.insert(0, str(Path(__file__).parent.parent))

from tasks.settlement_tasks import scan_pending_settlements_task
from utils.logging_config import setup_logging

setup_logging()

logger = logging.getLogger(__name__)


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


def main() -> int:
    logger.info("run_pending_settlement_scan JSON backend selected: msgspec")
    try:
        result = scan_pending_settlements_task()
        print(_json_dumps(result))
        return 0
    except Exception as exc:
        logger.exception("run pending settlement scan failed: %s", exc)
        print(_json_dumps({"status": "failed", "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
