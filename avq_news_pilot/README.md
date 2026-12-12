# AVENQUIS news pilot

Python 3.11+. Install the repository requirements. Run from avq_news_pilot. No scheduler or remote writes.

```powershell
..\.venv\Scripts\python.exe -m unittest -v test_news
..\.venv\Scripts\python.exe -m avq_news.collector audit_opp --sources sources.json --output data\audit
..\.venv\Scripts\python.exe -m avq_news.collector reg_watch --sources sources.json --output data\regulatory
```
Each invocation produces JSON, Excel-readable CSV, raw HTML evidence and source log. SQLite deduplication persists across runs in the same output directory. Unknown dates and eligibility are blank; all records are candidates, not verified notices. BPPA uses the services listing. ICAB uses the public member circular feed. NBR only accepts dated regulatory documents from the last 90 days. A new candidate can be an older document first seen locally. Review dates before relying on it. Empty sources require review. Keep the SQLite output outside Git. Treat saved HTML as untrusted.
