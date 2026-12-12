import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).resolve().parent
STATE_FILE = BASE.parent / "data" / "state.json"

app = FastAPI(title="Lipika Ops")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

# Explicit pilot opt-in only. No startup jobs or scheduler loop.
if os.getenv("AVQ_PILOT_API") == "1":
    from avq.controller import configured_controller, create_router

    app.include_router(create_router(configured_controller(), os.getenv("AVQ_PILOT_TOKEN")))

TASKS = [
    {"id": "dse_daily", "name": "DSE daily data collect", "phase": 2, "status": "planned"},
    {"id": "reg_watch", "name": "Regulatory website watch", "phase": 3, "status": "planned"},
    {"id": "offline_docs", "name": "Letter & financial analysis (LLM)", "phase": 4, "status": "planned"},
    {"id": "email_triage", "name": "Email check, Drive save, reply draft", "phase": 5, "status": "planned"},
    {"id": "audit_opp", "name": "Audit opportunity finder", "phase": 6, "status": "planned"},
]


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"tasks": {}}


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/status")
def status():
    state = load_state()
    items = []
    for t in TASKS:
        s = state["tasks"].get(t["id"], {})
        items.append({
            **t,
            "status": s.get("status", t["status"]),
            "last_run": s.get("last_run"),
            "last_result": s.get("result", "—"),
        })
    return {"now": datetime.now(timezone.utc).isoformat(), "tasks": items}
