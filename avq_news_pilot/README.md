# AVENQUIS AVQ-06 / AVQ-07 — Python pilot
Python 3.11+; standard library only. No API key, scheduler, hosting or database migration. Extract into a NEW folder, e.g. D:\Lipika Ops\avq_news_pilot. Do not overwrite existing files.

From that folder in PowerShell (use existing Python interpreter):
```powershell
..\.venv\Scripts\python.exe -m unittest -v test_news
..\.venv\Scripts\python.exe -m avq_news.collector audit_opp --sources sources.json --output data\audit
..\.venv\Scripts\python.exe -m avq_news.collector reg_watch --sources sources.json --output data\regulatory
```
Each invocation produces JSON, Excel-readable CSV, raw HTML evidence and source log. SQLite deduplication persists across runs in the same output directory. Unknown dates and eligibility are blank; all records are candidates, not verified notices. Source URLs are initial homepage seeds, not validated notice endpoints. Replace with approved exact listing URLs after inspecting the existing PBD-001 source register. No PDF/XLSX native export, pagination, document extraction, or Telegram sending in this pilot. Do not treat zero rows as success. Exit 2 = all sources failed; 3 = review required; 0 = candidates found, still require review. Partial source failures are logged. Raw HTML is untrusted; do not render it as active HTML in the frontend.

Controller integration: use existing audit_opp and reg_watch task IDs. Run the commands above as subprocesses with explicit working directory and persistent output path. Capture JSON stdout and exit code; map candidate results to review workflow, not verified opportunities. Existing controller handles locks, schedules and central log. Keep disabled until real source pilot passes. No changes to existing app/main.py or controller.py are included because actual local source is unavailable. Avoid running old Apps Script and new collectors simultaneously until ownership and dedupe are reconciled. Render ephemeral disk is not durable; use an approved persistent destination before production.

Evidence: RED.txt, TEST_RESULTS.txt, LIVE_RESULT.txt, LIVE_REG_RESULT.txt. Local fixture tests passed; live network DNS failed in build environment. No live coverage claim. PBD-001 Notion record reviewed; existing BPPA parser had zero rows and regulatory parser false positives. This package is an isolated replacement candidate, not a verified repair of the existing code.
