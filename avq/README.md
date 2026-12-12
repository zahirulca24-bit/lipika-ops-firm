# AVENQUIS AVQ-CODEX-01 | Local pilot

From PowerShell in the existing checkout

    Set-Location -LiteralPath 'D:\Lipika Ops'
    .\.venv\Scripts\python.exe -I -B avq\test_pilot.py
    .\.venv\Scripts\python.exe -I -B avq\controller.py status
    .\.venv\Scripts\python.exe -I -B avq\controller.py enable
    .\.venv\Scripts\python.exe -I -B avq\controller.py run --key sample-1
    .\.venv\Scripts\python.exe -I -B avq\controller.py disable

Use a different key for a new manual request. Only mock can run. No dotenv loading.
Optional local API, in a private shell with an ephemeral token, never echo the variable

    $env:AVQ_PILOT_TOKEN = [guid]::NewGuid().ToString('N')
    .\.venv\Scripts\python.exe -I -B avq\controller.py serve

Stop with Ctrl+C. Remove-Item Env:AVQ_PILOT_TOKEN clears the temporary variable.
No server is mounted in production. Use same-origin integration only after auth review.

## Scheduled Tasks API
Loopback port 8765. Every request requires Authorization Bearer with the pilot token.
Paths relative to /api/avq/tasks

- GET base returns timezone and tasks array with id, schedule, enabled, locked, mode (blocked/external/pilot), latest (null or run).
- GET /{id}/runs returns newest first. A run has run_id, task, source, key, started, status, attempts and when complete finished. Successful mock result is 55. Timestamps have Dhaka offset.
- POST /{id}/enable or /disable returns status enabled or disabled. No body. Disable prevents future runs. Busy tasks reject changes.
- POST /{id}/run requires Idempotency-Key matching [a-z0-9-]{1,64}. Waits for completion. HTTP 200 returns a run. Check status done/error/timeout. GET can show running.
- 401 unauthorized, 404 unknown task/action, 422 invalid key, 409 detail.status busy/blocked/disabled/duplicate. Duplicate includes original run_id. No arbitrary command input.

## Schedule and feasibility
tick evaluates the current Dhaka minute once. No daemon or catch-up. Null HH:MM means unset.
sessions maps approved YYYY-MM-DD dates to [open, close] local time strings. Missing days skip.
Audit and regulatory each have two daily slots. Positions and watchlist use hourly offsets from first inside [open,close). Candle must be strictly after close. AI has one slot per session day, no retries. Dot owns email and Drive. No approved calendar or production handler is installed.

Local data/avq-pilot uses directory locks and atomic JSON replacement. Scheduled keys deduplicate per minute and manual keys per request, including failures. Crashes can leave a lock and running record. Verify no worker survives before operator recovery. No distributed guarantees. Never use this storage across runners. Before activation require shared atomic claims, a date-only AI limit across manual and scheduled triggers, durable logs, approved holiday sessions, delayed-trigger reconciliation and explicit handoff from the existing DSE workflow. No database changes here.

Render Free sleeps after 15 idle minutes and loses local files on spin-down. 750 free hours per workspace per month. Use an external trigger after approval. Public repo standard GitHub-hosted runners have free Actions compute. Avoid paid runners and reassess on visibility change. Scheduled triggers can be late. Existing local dse-daily.yml invokes scripts.run_dse directly at 17:30 Dhaka Sun-Thu and on dispatch. It needs the unavailable tables. Do not activate it alongside a dispatcher.
https://render.com/docs/free
https://docs.github.com/en/billing/concepts/product-billing/github-actions

## Isolated results 2026-12-12
7/7 unittest cases passed. Scheduled mock with injected clock, actual child process returned 55, restart duplicate refused, competing lock refused, two real timeout attempts, simulated transient failure recovered, calendar boundaries and blocked tasks checked, in-process HTTP contract exercised including auth and disable. Temporary file state only. No live deployment or external integration tested.
