"""Supabase REST adapter. Unique indexes arbitrate claims across processes."""
import base64
import json
import os
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx

PROJECT = "yjtkkmazejkckmksahtu"
URL = f"https://{PROJECT}.supabase.co"
TZ = ZoneInfo("Asia/Dhaka")


def settings():
    if os.getenv("AVQ_SUPABASE_URL") or os.getenv("AVQ_SUPABASE_ROLE_KEY"):
        url = os.getenv("AVQ_SUPABASE_URL", "")
        key = os.getenv("AVQ_SUPABASE_ROLE_KEY")
    else:
        url = os.getenv("SUPABASE_URL", "")
        key = os.getenv("SUPABASE_ROLE_KEY") or os.getenv("SUPABASE_SERVICE_KEY")
    url = url.strip().rstrip("/")
    if url != URL or not key:
        raise ValueError("AVQ project mismatch or missing key")
    headers = {"apikey": key, "Prefer": "return=representation"}
    if not key.startswith("sb_secret_"):
        try:
            claims = json.loads(base64.urlsafe_b64decode(key.split(".")[1] + "==="))
            valid = claims.get("ref") == PROJECT and claims.get("role") == "service_role"
        except Exception:
            valid = False
        if not valid:
            raise ValueError("AVQ service role mismatch")
        headers["Authorization"] = "Bearer " + key
    return headers


def mapped(row):
    data = dict(run_id=UUID(row["run_id"]).hex, task=row["task_id"], source=row["source"],
                key=row["run_key"], started=row["started_at"], status=row["status"],
                attempts=row["attempts"])
    for field, name in (("finished_at","finished"), ("result","result"), ("message","message")):
        if row.get(field) is not None:
            data[name] = row[field]
    return data


class TaskStore:
    def __init__(self, client=None):
        self.client = client or httpx.Client(headers=settings(), timeout=10, trust_env=False)

    def request(self, method, params=None, body=None):
        response = self.client.request(method, URL + "/rest/v1/task_runs", params=params, json=body)
        response.raise_for_status()
        return response.json()

    def history(self, task):
        rows = []
        while True:
            page = self.request("GET", {"task_id":"eq."+task, "order":"started_at.desc,run_id.desc",
                "select":"run_id,task_id,source,run_key,started_at,finished_at,status,attempts,result,message",
                "limit":100, "offset":len(rows)})
            rows.extend(mapped(r) for r in page)
            if len(page) < 100:
                return rows

    def claim(self, row, owner, ttl):
        if row["task"] != "mock":
            raise ValueError("only mock claims enabled")
        # Only recover this controller's expired leases. PostgreSQL evaluates now.
        self.request("PATCH", {"task_id":"eq.mock","status":"eq.running","lease_until":"lte.now",
                               "requested_by":"eq.avq03"},
                     dict(status="timeout", finished_at="now", lease_until=None,
                          lease_owner=None, message="expired mock lease"))
        start = datetime.now(TZ)
        due = (datetime.strptime(row["key"], "%Y%m%d-%H%M").replace(tzinfo=TZ)
               if row["source"] == "scheduled" else None)
        data = dict(run_id=row["run_id"], task_id=row["task"], source=row["source"],
                    run_key=row["key"], business_date=(due or start).date().isoformat(),
                    scheduled_for=due.isoformat() if due else None, requested_by="avq03",
                    status="running", lease_owner=owner,
                    lease_until=(start + timedelta(seconds=ttl)).isoformat())
        try:
            saved = self.request("POST", body=data)[0]
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 409 or exc.response.json().get("code") != "23505":
                raise
            prior = self.request("GET", {"task_id":"eq.mock","source":"eq."+row["source"],
                                         "run_key":"eq."+row["key"],"select":"run_id"})
            if prior:
                return dict(status="duplicate", run_id=UUID(prior[0]["run_id"]).hex)
            return dict(status="busy")
        row.update(mapped(saved))
        return None

    def finish(self, row, owner):
        if row["status"] not in ("done","timeout","error"):
            raise ValueError("invalid outcome")
        changed = self.request("PATCH", {"run_id":"eq."+row["run_id"], "task_id":"eq.mock",
            "lease_owner":"eq."+owner, "status":"eq.running", "lease_until":"gt.now"},
            dict(status=row["status"], finished_at="now", attempts=row["attempts"],
                 result=row.get("result"), lease_owner=None, lease_until=None))
        if not changed:
            raise RuntimeError("lease lost")
        return mapped(changed[0])

    def legacy(self, task, status, message, key=None, source="manual"):
        if status not in ("done","error","skipped","timeout"):
            raise ValueError("use claim for running tasks")
        now = datetime.now(TZ)
        return mapped(self.request("POST", body=dict(task_id=task, source=source,
            run_key=key or uuid4().hex, business_date=now.date().isoformat(),
            status=status, started_at=now.isoformat(), finished_at=now.isoformat(),
            message=message[:500], requested_by="legacy", attempts=[] if status=="skipped" else [status]))[0])

