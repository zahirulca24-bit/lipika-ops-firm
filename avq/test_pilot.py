import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tempfile
import unittest
import subprocess
from datetime import datetime
from secrets import token_hex
import asyncio
import httpx
from controller import Controller, create_api, slot


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Controller(tmp.name)
        self.c.control("mock", "enable")
        self.now = datetime.fromisoformat("2026-12-13T03:00:00+00:00")

    def test_real_process_and_restart(self):
        self.c.config["tasks"]["mock"]["time"] = "09:00"
        row = self.c.tick(self.now)["mock"]
        print(row, flush=True)
        self.assertEqual((row["status"], row["result"]), ("done", 55))
        other = Controller(self.c.root)
        other.config = self.c.config
        self.assertEqual(other.tick(self.now)["mock"]["status"], "duplicate")
        self.assertEqual(other.history("mock"), [row])

    def test_lock(self):
        def nested(timeout):
            self.assertEqual(Controller(self.c.root).control("mock","manual","b")["status"], "busy")
            return 55
        self.c.worker = nested
        self.assertEqual(self.c.control("mock","manual","a")["status"], "done")

    def test_timeout(self):
        def slow(timeout):
            subprocess.run([sys.executable, "-I", "-B", "-S", "-c", "import time;time.sleep(5)"],
                           timeout=timeout, env={k:v for k,v in __import__("os").environ.items()
                                                if k.lower() in ("systemroot","windir")})
        self.c.worker = slow
        self.c.config["tasks"]["mock"]["timeout"] = 0.2
        row = self.c.control("mock","manual","slow")
        self.assertEqual(row["attempts"], ["timeout","timeout"])
        self.assertFalse((self.c.root / "mock.lock").exists())

    def test_retry(self):
        values = iter([False,True])
        def flaky(timeout):
            if not next(values):
                raise RuntimeError("redacted")
            return 55
        self.c.worker = flaky
        self.assertEqual(self.c.control("mock","manual","retry")["attempts"], ["error","done"])

    def test_blocked(self):
        self.assertEqual(self.c.tick(self.now), {})
        for name in self.c.config["tasks"]:
            if name != "mock":
                for action in ("enable","manual"):
                    self.assertEqual(self.c.control(name,action,"x")["status"], "blocked")

    def test_sessions(self):
        sessions = {"2026-12-13":["09:00","12:00"]}
        for name in ("dse_position","dse_watchlist"):
            spec = dict(self.c.config["tasks"][name], first="09:00")
            self.assertIsNone(slot(spec,self.now,{}))
            self.assertTrue(slot(spec,self.now,sessions))
            self.assertTrue(slot(spec,self.now.replace(hour=4),sessions))
            self.assertIsNone(slot(spec,self.now.replace(minute=1),sessions))
            self.assertIsNone(slot(spec,self.now.replace(hour=6),sessions))
        daily = dict(rule="after_close",time="12:00")
        self.assertIsNone(slot(daily,self.now.replace(hour=6),sessions))
        daily["time"]="12:01"
        self.assertTrue(slot(daily,self.now.replace(hour=6,minute=1),sessions))
        for rule in ("twice","once_session_day"):
            spec = dict(rule=rule,time="09:00",morning="09:00",evening="18:00")
            hits = [h for h in range(24) if slot(spec,self.now.replace(hour=h),sessions)]
            self.assertEqual(hits,[3,12] if rule=="twice" else [3])

    def test_api(self):
        asyncio.run(self.api_requests())

    async def api_requests(self):
        token = token_hex(24)
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_api(self.c,token)), base_url="http://test")
        base = "/api/avq/tasks"
        self.assertEqual((await client.get(base)).status_code,401)
        client.headers["Authorization"] = "Bearer " + token
        self.assertEqual(len((await client.get(base)).json()["tasks"]),8)
        self.assertEqual((await client.post(base+"/mock/run")).status_code,422)
        client.headers["Idempotency-Key"]="pilot-1"
        self.assertEqual((await client.post(base+"/mock/disable")).status_code,200)
        self.assertEqual((await client.post(base+"/mock/run")).status_code,409)
        self.assertEqual((await client.post(base+"/mock/enable")).status_code,200)
        self.assertEqual((await client.post(base+"/mock/run")).json()["result"],55)
        self.assertEqual((await client.post(base+"/mock/run")).status_code,409)
        self.assertEqual((await client.post(base+"/dse_ai/run")).status_code,409)
        self.assertEqual(len((await client.get(base+"/mock/runs")).json()),1)


        await client.aclose()


if __name__ == "__main__":
    unittest.main(verbosity=2)

