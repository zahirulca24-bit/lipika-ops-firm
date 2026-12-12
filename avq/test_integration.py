"""Run directly with python -I -B. No external HTTP or project data."""
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from secrets import token_hex
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from avq.controller import Controller

BASE = "/api/avq/tasks"


class Integration(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.controller = Controller(temp.name)
        self.token = token_hex(24)

    def client(self, enabled=True):
        env = {"AVQ_PILOT_API": str(int(enabled)), "AVQ_PILOT_TOKEN": self.token}
        with patch.dict(os.environ, env), patch("dotenv.load_dotenv", return_value=False), \
                patch("avq.controller.Controller", return_value=self.controller) as factory:
            app = runpy.run_module("app.main")["app"]
            self.assertEqual(factory.call_count, int(enabled))
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def test_default_off(self):
        async with self.client(False) as c:
            self.assertEqual((await c.get(BASE)).status_code, 404)
            self.assertEqual((await c.get("/health")).json(), {"ok": True})

    async def test_missing_token(self):
        self.token = ""
        with self.assertRaisesRegex(ValueError, "pilot token required"):
            self.client()

    async def test_routes(self):
        async with self.client() as c:
            self.assertEqual((await c.get("/health")).status_code, 200)
            self.assertEqual((await c.get("/")).status_code, 200)
            self.assertEqual((await c.get(BASE)).status_code, 401)
            self.assertEqual((await c.post(BASE+"/mock/enable")).status_code, 401)
            c.headers["Authorization"] = "Bearer " + self.token
            async def post(action, code, name="mock"):
                response = await c.post(f"{BASE}/{name}/{action}")
                self.assertEqual(response.status_code, code)
                return response.json()
            self.assertEqual((await c.get(BASE+"/mock/runs")).json(), [])
            await post("run", 422)
            c.headers["Idempotency-Key"] = "integration-01"
            self.assertEqual((await post("run",409))["detail"]["status"],"disabled")
            self.assertEqual((await post("enable",200))["status"],"enabled")
            row = await post("run",200)
            self.assertEqual((row["status"],row["result"]),("done",55))
            print("Mock run",row,flush=True)
            self.assertEqual((await post("run",409))["detail"],
                             {"status":"duplicate","run_id":row["run_id"]})
            self.assertEqual((await c.get(BASE+"/mock/runs")).json(), [row])
            self.assertEqual((await post("disable",200))["status"],"disabled")
            status = (await c.get(BASE)).json()
            self.assertEqual(status["timezone"],"Asia/Dhaka")
            mock = next(t for t in status["tasks"] if t["id"]=="mock")
            self.assertEqual(mock["latest"],row)
            self.assertFalse(mock["enabled"])
            self.assertEqual((await post("run",409,"dse_daily"))["detail"]["status"],"blocked")
            await post("run",404,"unknown")


if __name__ == "__main__":
    unittest.main(verbosity=2)
