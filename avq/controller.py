"""AVQ-CODEX-01. Local pilot only. No application imports or network handlers."""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

CONFIG = json.loads(Path(__file__).with_name("schedule.json").read_text("utf8"))
TZ = ZoneInfo(CONFIG["timezone"])
ROOT = Path(__file__).resolve().parents[1] / "data" / "avq-pilot"


def slot(task, now, sessions):
    """Return the Dhaka minute due, or None. Unknown trading days fail closed."""
    if now.tzinfo is None:
        raise ValueError("aware clock required")
    local = now.astimezone(TZ).replace(second=0, microsecond=0)
    day = local.date().isoformat()
    minute = local.strftime("%H:%M")
    rule = task["rule"]
    if rule == "external":
        return None
    if rule == "twice":
        due = minute in (task["morning"], task["evening"])
    elif rule == "daily":
        due = minute == task["time"]
    else:
        session = sessions.get(day)
        if not session:
            return None
        def at(value):
            return datetime.strptime(day + " " + value, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        start, end = map(at, session)
        if start >= end:
            return None
        if rule == "hourly":
            if not task["first"]:
                return None
            first = at(task["first"])
            due = start <= first <= local < end and (local - first) % timedelta(hours=1) == timedelta()
        elif rule in ("after_close", "once_session_day"):
            due = minute == task["time"] and (rule != "after_close" or local > end)
        else:
            return None
    return local.strftime("%Y%m%d-%H%M") if due else None


def save(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record), encoding="utf8")
    tmp.replace(path)


def mock_worker(timeout):
    # No shell, inherited credentials, application imports or caller-supplied commands.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-S", "-c", "print(sum(range(11)))"],
        env=env, capture_output=True, timeout=timeout, check=True)
    if result.stdout.strip() != b"55":
        raise RuntimeError("unexpected mock output")
    return 55


class Controller:
    def __init__(self, root=ROOT, worker=mock_worker, store=None):
        self.store = store
        self.root = Path(root)
        self.worker = worker
        self.config = json.loads(json.dumps(CONFIG))

    def enabled(self, name):
        return name == "mock" and (self.root / "mock.enabled").exists()

    def history(self, name):
        if name not in self.config["tasks"]:
            raise KeyError(name)
        rows = [json.loads(p.read_text("utf8")) for p in self.root.glob(name + "_*.json")]
        if self.store:
            merged = {r["run_id"]:r for r in rows}
            merged.update({r["run_id"]:r for r in self.store.history(name)})
            rows = merged.values()
        return sorted(rows, key=lambda r: datetime.fromisoformat(r["started"]), reverse=True)

    def status(self):
        items = []
        for name, spec in self.config["tasks"].items():
            rows = self.history(name)
            items.append(dict(id=name, schedule=spec, enabled=self.enabled(name),
                              locked=(self.root / (name + ".lock")).exists() or
                                     any(r["status"] == "running" for r in rows),
                              mode="pilot" if name == "mock" else
                              "external" if spec["rule"] == "external" else "blocked",
                              latest=rows[0] if rows else None))
        return dict(timezone=CONFIG["timezone"], tasks=items)

    def control(self, name, action, key=None):
        if name not in self.config["tasks"]:
            raise KeyError(name)
        if name != "mock":
            return {"status": "blocked"}
        self.root.mkdir(parents=True, exist_ok=True)
        if self.store and action in ("manual", "scheduled"):
            return self._execute(name, action, key)
        lock = self.root / (name + ".lock")
        try:
            lock.mkdir()
        except FileExistsError:
            return {"status": "busy"}
        try:
            flag = self.root / (name + ".enabled")
            if action in ("enable", "disable"):
                if action == "enable":
                    flag.touch()
                else:
                    flag.unlink(missing_ok=True)
                return {"status": action + "d"}
            return self._execute(name, action, key)
        finally:
            lock.rmdir()

    def _execute(self, name, action, key):
        if action not in ("manual", "scheduled") or not re.fullmatch("[a-z0-9-]{1,64}", key or ""):
            raise ValueError("invalid run request")
        if not self.enabled(name):
            return {"status": "disabled"}
        path = self.root / f"{name}_{action}_{key}.json"
        if path.exists():
            return {"status": "duplicate", "run_id": json.loads(path.read_text("utf8"))["run_id"]}
        spec = self.config["tasks"][name]
        timeout, retries = spec["timeout"], spec["retries"]
        if not (0 < timeout <= 30 and 0 <= retries <= 2):
            raise ValueError("invalid limits")
        row = dict(run_id=uuid4().hex, task=name, source=action, key=key,
                   started=datetime.now(TZ).isoformat(), status="running", attempts=[])
        if self.store:
            owner = str(uuid4())
            conflict = self.store.claim(row, owner, timeout * (1 + retries) + 60)
            if conflict:
                return conflict
        else:
            save(path, row)
        for _ in range(retries + 1):
            try:
                row["result"] = self.worker(timeout)
                outcome = "done"
            except subprocess.TimeoutExpired:
                outcome = "timeout"
            except Exception:
                outcome = "error"
            row["attempts"].append(outcome)
            if not self.store:
                save(path, row)
            if outcome == "done":
                break
        row.update(status=outcome, finished=datetime.now(TZ).isoformat())
        if self.store:
            return self.store.finish(row, owner)
        save(path, row)
        return row

    def tick(self, now):
        results = {}
        for name, spec in self.config["tasks"].items():
            if self.enabled(name):
                key = slot(spec, now, self.config["sessions"])
                if key:
                    results[name] = self.control(name, "scheduled", key)
        return results


def configured_controller():
    if os.getenv("AVQ_TASK_STORE", "local") == "local":
        return Controller()
    if os.getenv("AVQ_TASK_STORE") != "supabase":
        raise ValueError("invalid AVQ_TASK_STORE")
    from avq.persistent import TaskStore
    return Controller(store=TaskStore())


def create_router(controller, token):
    from fastapi import APIRouter, Depends, Header, HTTPException
    from secrets import compare_digest
    if not token or len(token) < 24:
        raise ValueError("pilot token required")

    def authorize(authorization: str = Header("")):
        if not compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            raise HTTPException(401)

    api = APIRouter(dependencies=[Depends(authorize)])
    base = "/api/avq/tasks"
    api.get(base)(controller.status)

    @api.get(base + "/{name}/runs")
    def runs(name: str):
        if name not in controller.config["tasks"]:
            raise HTTPException(404)
        return controller.history(name)

    @api.post(base + "/{name}/{action}")
    def change(name: str, action: str, idempotency_key: str = Header("")):
        if name not in controller.config["tasks"] or action not in ("run", "enable", "disable"):
            raise HTTPException(404)
        if action == "run" and not re.fullmatch("[a-z0-9-]{1,64}", idempotency_key):
            raise HTTPException(422, "invalid Idempotency-Key")
        result = controller.control(name, "manual" if action == "run" else action, idempotency_key)
        if result["status"] in ("busy", "duplicate", "blocked") or (
            action == "run" and result["status"] == "disabled"
        ):
            raise HTTPException(409, result)
        return result
    return api


def create_api(controller, token):
    from fastapi import FastAPI
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(create_router(controller, token))
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "enable", "disable", "run", "tick", "serve"])
    parser.add_argument("--key")
    args = parser.parse_args()
    if os.getenv("AVQ_TASK_STORE") == "supabase":
        sys.path.insert(0, str(ROOT.parents[1]))
        from dotenv import load_dotenv
        load_dotenv(ROOT.parents[1] / ".env")
    c = configured_controller()
    if args.action == "serve":
        import uvicorn
        uvicorn.run(create_api(c, os.getenv("AVQ_PILOT_TOKEN")), host="127.0.0.1", port=8765)
    elif args.action == "status":
        print(json.dumps(c.status(), indent=2))
    elif args.action == "tick":
        print(json.dumps(c.tick(datetime.now(TZ))))
    else:
        if args.action == "run" and not args.key:
            parser.error("--key required")
        print(json.dumps(c.control("mock", "manual" if args.action == "run" else args.action, args.key)))
