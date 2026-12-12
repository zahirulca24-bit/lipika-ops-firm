from datetime import datetime
from zoneinfo import ZoneInfo

from app.collectors.dse import fetch_prices
from app.db import log_run, upsert_prices

TASK = "dse_daily"


def main():
    now = datetime.now(ZoneInfo("Asia/Dhaka"))
    trade_date = now.date().isoformat()

    if now.weekday() in (4, 5):  # Friday, Saturday
        log_run(TASK, "skipped", f"{trade_date}: weekend")
        print("Weekend, skip")
        return

    try:
        rows = fetch_prices()
        if not rows:
            raise RuntimeError("No rows parsed. DSE page structure may have changed.")
        count = upsert_prices(rows, trade_date)
        msg = f"{trade_date}: {count} rows saved"
        log_run(TASK, "done", msg)
        print(msg)
    except Exception as e:
        log_run(TASK, "error", str(e))
        raise


if __name__ == "__main__":
    main()
