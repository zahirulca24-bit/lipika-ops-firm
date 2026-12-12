# Lipika Ops: Final Automation Plan

## Quick takeaway

Pura system **dui jaygay bhag** kore chalbe:

- **Python (GitHub + Render + Supabase):** DSE data, regulatory website watch, audit opportunity list, dashboard
- **Google Apps Script (Gmail + Drive + Sheet):** client email check, attachment Drive e save, reply draft
- **Gemini / Groq (free API):** summary, letter draft, financial statement analysis, reply draft

Monthly ~100 reply er jonno Gmail/Apps Script enough. Supabase shudhu DSE data ar audit opportunity er jonno.

---

## 1. Architecture

| Component | Kaj | Tool | Cost |
|---|---|---|---|
| Code repo | Source code, version control | GitHub (private) | Free |
| Dashboard | Live status, task list, Apply/Skip | FastAPI on Render | Free (sleep ache) |
| Daily jobs | DSE collect, regulatory watch | GitHub Actions (scheduled) | Free tier |
| Database | DSE data, audit opportunities, decisions | Supabase Postgres | Free tier |
| Email/Drive | Inbox check, attachment save, draft reply | Google Apps Script | Free |
| LLM | Summary, letter, analysis, reply draft | Gemini + Groq | Free tier (limit check kora) |
| Secrets | API keys, DB URL | Render env vars, GitHub Secrets, Apps Script Properties | Free |

**Rule:** API key kokhono code ba GitHub e rakha jabe na. `.env` `.gitignore` e thakbe.

---

## 2. Phase-wise plan

### Phase 0: Setup
- [ ] Python 3.11+, Git, VS Code install
- [ ] GitHub CLI install + `gh auth login`
- [ ] Gemini API key (Google AI Studio)
- [ ] Groq API key (console.groq.com)
- [ ] Render account, GitHub connect
- [ ] Supabase account (Phase 2 er age)

**Output:** Sob tool ready.

### Phase 1: Skeleton + Dashboard
- [ ] Local FastAPI project (`C:\lipika-ops`)
- [ ] Dashboard page (`/`) + status API (`/api/status`) + health check (`/health`)
- [ ] GitHub private repo push
- [ ] Render Blueprint deploy (`render.yaml`, autoDeploy on)

**Output:** Live dashboard URL.
**Check:** local `127.0.0.1:8000` kaj kore, Render URL e dashboard dekha jay, `/health` ok.

### Phase 2: DSE Daily Data → Supabase
- [ ] Public GitHub repo review (license, last commit, issues, output format)
- [ ] Ba nijer DSE collector code (repo reuse na holeo chole)
- [ ] Supabase table: `dse_prices` (date, ticker, open, high, low, close, volume, source_fetched_at)
- [ ] Duplicate prevention (`date + ticker` unique)
- [ ] Holiday/weekend skip
- [ ] GitHub Actions daily schedule (Dhaka time)
- [ ] Failure log + dashboard e "last sync" ar row count

**Output:** Daily data automatically DB te jabe.
**Check:** 3 din continuous run, duplicate nai, failure hole dashboard e red dekhay.

**Note:** DSE site er terms ar robots.txt check kora. Data internal analysis er jonno, public redistribution er jonno na. Rate limit maintain kora (ekbar request, ekbar fetch).

### Phase 3: Regulatory Website Watch
- [ ] Monitor list: je site gulo update dekhte hobe (URL list)
- [ ] Hash/title comparison diye notun update detect
- [ ] Notun update hole Gemini/Groq diye 3-5 line summary
- [ ] Supabase table: `reg_updates` (site, title, url, summary, seen_at)
- [ ] Dashboard e "New since last check" section

**Output:** Notun rule/notice ashle list + summary.
**Check:** Ekta known site e manual change simulate kore detect hoy kina.

### Phase 4: LLM Letter + Financial Analysis
- [ ] Letter template library (audit letter type gulo)
- [ ] Input form/API: client name, period, purpose
- [ ] Financial statement analysis prompt (ratio, trend, flag)
- [ ] Output DOCX/markdown e download
- [ ] Human review checklist attached

**Output:** Draft letter ar analysis.
**Important:** Final audit opinion ar signature manager/partner korben. LLM draft, final nay.

### Phase 5: Email / Drive / Client Reply (Apps Script)
- [ ] Gmail label: `lipika-processed`
- [ ] Unread inbox check (time trigger, hourly)
- [ ] Attachment Drive folder e save
- [ ] Gemini diye reply draft (Gmail Drafts e)
- [ ] Processed log Google Sheet e
- [ ] Auto-send **off** rakha, manual review

**Output:** Email process hobe, draft ready thakbe.
**Check:** 5 test email e attachment save, draft thik, label add.

### Phase 6: Audit Opportunity Finder
- [ ] Source list (tender portal, RFP/notice site, others)
- [ ] Collector: new item fetch → Supabase `opportunities` table
- [ ] Gemini/Groq diye eligibility, deadline, value, match summary
- [ ] Dashboard e list: **Apply / Skip / Later** button
- [ ] Decision Supabase e save, history visible

**Output:** Shortlist + apni decision kore select korben.
**Check:** Dashboard theke status change hoye DB te save hoy.

---

## 3. Dashboard requirements

- Task list: Phase, name, status (planned / running / done / error)
- Last run time ar result
- DSE: last sync, row count, error
- Regulatory: new updates count
- Email: processed count, drafts waiting
- Opportunities: Apply / Skip / Later
- Auto refresh (30 sec)

---

## 4. Risks and how to handle

| Risk | Impact | Solution |
|---|---|---|
| DSE site change | Data collect bondho | Error alert, scraper update |
| Render free sleep | Dashboard slow first load | Accept, or paid plan later |
| Gemini/Groq limit | Summary fail | Dual provider fallback (Gemini ↔ Groq) |
| Client data leak | Serious | Minimum data pathano, API key secret, access control |
| Auto-send mistake | Reputation | Draft-only, manual send |
| LLM wrong analysis | Wrong advice | Human review mandatory |
| Website terms violation | Legal risk | robots.txt + terms check, rate limit |

---

## 5. Decisions needed (apnar uttor lagbe)

1. DSE repo link (reuse na nijer code?)
2. Gmail personal naki Google Workspace?
3. Drive folder ID
4. Regulatory site list (kon kon website monitor korte hobe?)
5. Audit opportunity source list
6. Render paid na free plan?

---

## 6. Build order (ekta ekta kore)

1. Phase 1 verify → "done"
2. Phase 5 (Apps Script) quick win, ajke kaj shuru hobe
3. Phase 2 (DSE + Supabase)
4. Phase 3 (Regulatory)
5. Phase 6 (Audit opportunity)
6. Phase 4 (Letter + analysis) — shobshesh, kebol amra template ready korar por

Each phase er shesh e: **build → push → auto deploy → live test → status "done"**.

---

## 7. Status tracker

| Phase | Name | Status |
|---|---|---|
| 0 | Setup | ⏳ Pending |
| 1 | Skeleton + Dashboard | ⏳ Code ready, verify baki |
| 2 | DSE → Supabase | ⏳ Not started |
| 3 | Regulatory watch | ⏳ Not started |
| 4 | Letter + analysis | ⏳ Not started |
| 5 | Email/Drive (Apps Script) | ⏳ Code ready, test baki |
| 6 | Audit opportunity | ⏳ Not started |

---

## Next step

Ekhon:
1. Phase 1 local ar Render deploy test korun
2. Apps Script test korun
3. Decision list er 1-5 er uttor din

Tarpor **"phase 2 chalao"** bolle DSE + Supabase er step-by-step PowerShell command dibo.
