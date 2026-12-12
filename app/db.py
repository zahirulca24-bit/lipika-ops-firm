import os

import httpx

def upsert_prices(rows, trade_date):
    # Keep the price writer on its original credential path.
    SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SERVICE_KEY"]
    HEADERS = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = [{**r, "trade_date": trade_date} for r in rows]
    url = f"{SUPABASE_URL}/rest/v1/dse_prices?on_conflict=trade_date,ticker"
    res = httpx.post(
        url,
        headers={**HEADERS, "Prefer": "resolution=merge-duplicates"},
        json=payload,
        timeout=60,
    )
    res.raise_for_status()
    return len(payload)


def log_run(task_id, status, message="", *, run_key=None, source=None):
    from avq.persistent import TaskStore
    if source is None:
        source = "scheduled" if os.getenv("GITHUB_EVENT_NAME") == "schedule" else "manual"
    store = TaskStore()
    try:
        return store.legacy(task_id, status, message, run_key, source)
    finally:
        store.client.close()