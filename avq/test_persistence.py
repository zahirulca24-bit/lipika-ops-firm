"""Default offline. --live writes only mock rows to the pinned project."""
import os
import sys
import tempfile
import threading
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
import json
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from avq.controller import Controller, mock_worker
from avq.persistent import TaskStore, settings, URL


def offline():
    rows = []
    def transport(req):
        assert req.url.path == "/rest/v1/task_runs"
        q = req.url.params
        if req.method == "POST":
            data = json.loads(req.content)
            data.setdefault("started_at","2026-12-12T12:00:00+00:00")
            data.setdefault("attempts",[])
            data.setdefault("run_id",str(uuid4()))
            if rows and rows[-1]["run_key"] == data["run_key"]:
                return httpx.Response(409,json={"code":"23505"})
            rows.append(data)
            return httpx.Response(201,json=[data])
        if req.method == "PATCH":
            if "lease_owner" not in q or q["lease_owner"] != "eq."+rows[-1]["lease_owner"]:
                return httpx.Response(200,json=[])
            assert q["lease_until"] == "gt.now" and q["status"] == "eq.running"
            rows[-1].update(json.loads(req.content))
            return httpx.Response(200,json=rows)
        return httpx.Response(200,json=rows)
    with tempfile.TemporaryDirectory() as tmp, httpx.Client(transport=httpx.MockTransport(transport)) as client:
        store = TaskStore(client)
        c = Controller(tmp,store=store)
        c.control("mock","enable")
        result = c.control("mock","manual","offline")
        assert result["result"] == 55 and result["status"] == "done"
        assert Controller(tmp,store=store).history("mock") == [result]
        assert c.control("mock","manual","offline")["status"] == "duplicate"
        with patch.dict(os.environ,{"AVQ_SUPABASE_URL":URL,"AVQ_SUPABASE_ROLE_KEY":"invalid"}), \
                patch("dotenv.load_dotenv"), patch("avq.persistent.TaskStore",return_value=store):
            from app.db import log_run
            assert log_run("mock","skipped","offline")["status"] == "skipped"
            try:
                settings()
            except ValueError:
                pass
            else:
                raise AssertionError("invalid credentials accepted")
        print("Offline mapping, mock, history, duplicate, legacy and credential guard PASS")


def live():
    env = dotenv_values(ROOT / ".env",interpolate=False)
    for key in ("SUPABASE_URL","SUPABASE_ROLE_KEY","SUPABASE_SERVICE_KEY",
                "AVQ_SUPABASE_URL","AVQ_SUPABASE_ROLE_KEY"):
        os.environ[key] = env.get(key) or ""
    settings()
    if len(sys.argv) == 3:
        with tempfile.TemporaryDirectory() as tmp:
            rows = Controller(tmp,store=TaskStore()).history("mock")
            assert any(r["run_id"] == sys.argv[2] and r["status"]=="done" and r["result"]==55 for r in rows)
            print("Fresh process history PASS",sys.argv[2])
        return
    prefix = "avq03-"+uuid4().hex
    start = threading.Barrier(2,timeout=20)
    loser = threading.Event()
    def work(timeout):
        if not loser.wait(25):
            raise RuntimeError("second contender did not return")
        return mock_worker(timeout)
    def contender(i):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore()
            try:
                c = Controller(tmp,worker=work,store=store)
                c.control("mock","enable")
                start.wait()
                row = c.control("mock","manual",prefix+str(i))
                if row["status"] == "busy":
                    loser.set()
                return row
            finally:
                store.client.close()
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(contender,[0,1]))
    assert sorted(r["status"] for r in rows)==["busy","done"]
    win = next(r for r in rows if r["status"]=="done")
    print("Concurrent winner",win["run_id"],"other busy")
    subprocess.run([sys.executable,"-I","-B",__file__,"--live",win["run_id"]],check=True)
    store = TaskStore()
    assert store.claim(win,str(uuid4()),30)["status"]=="duplicate"
    def claim(key,ttl):
        row = dict(task="mock",run_id=uuid4().hex,key=prefix+key,source="manual")
        owner = str(uuid4())
        assert store.claim(row,owner,ttl) is None
        return row,owner
    expired,_ = claim("expiry",4)
    time.sleep(5)
    row,owner = claim("reclaim",40)
    row.update(status="done",attempts=["done"],result=mock_worker(3))
    try:
        store.finish(row,str(uuid4()))
    except RuntimeError as exc:
        assert str(exc)=="lease lost"
    else:
        raise AssertionError("wrong owner accepted")
    assert store.finish(row,owner)["status"]=="done"
    assert any(r["run_id"]==expired["run_id"] and r["status"]=="timeout" for r in store.history("mock"))
    print("Duplicate, recovery, owner fencing and release PASS",expired["run_id"],row["run_id"])


if __name__=="__main__":
    if sys.argv[1:2]==["--live"]:
        live()
    else:
        offline()
