# JobScope
**An evidence-first co-op job analyzer and application tracker.**

JobScope turns a public job URL or copied job posting into a reviewable preflight checklist, then saves the opportunity to a local application dashboard. It was designed for students who need to check work-term length, deadlines, required documents, and qualifications before applying.

## Run on Windows (VS Code)

1. Extract the ZIP to `C:\Dev`. Open the `JobScope` folder in VS Code. The folder should contain `main.py`, `analyzer.py`, `db.py`, `requirements.txt`, and `static`.
2. Open the terminal (Ctrl + backtick). Confirm the prompt says `PS C:\Dev\JobScope>`.
3. If you already created the `.venv` folder, skip creating it. Otherwise run:

   ```powershell
   py -3.14 -m venv .venv
   ```

4. Install dependencies once:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

5. Start JobScope:

   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```

6. Open **http://127.0.0.1:8000** in Chrome. Leave the terminal running. Press Ctrl+C in that terminal to stop the server.

If port 8000 is already being used, start with ` .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001` and open port 8001 instead.

macOS/Linux can use `python3 -m venv .venv`, followed by `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python main.py`.

**No sign-up, API key, or paid service is required for local rules mode.**

## Updating an existing copy
Stop the server with Ctrl+C, extract the updated ZIP to `C:\Dev` and replace matching source files. This archive contains no database or virtual environment. Existing `data/jobscope.sqlite3` and `.venv` remain in place. Restart with `.\.venv\Scripts\python.exe main.py` and refresh Chrome with Ctrl+F5.

## Chrome extension — one click from a posting
See [extension instructions](../extension/README.md). After loading the unpacked extension and pinning it, click its toolbar icon on a public job description. It shows a compact quick-import popup with editable fields, notes and status. Import directly, or open the full preflight analyzer when needed. You can double-click **Start JobScope.cmd** to launch the local app.

## Optional Gmail updates
See [the Gmail setup guide](gmail-setup.md). Once you have opted into local Google read-only authorization, enable Auto-sync on Applications to check relevant recruiting messages every five minutes while JobScope is running. Clearly matched, explicit notifications can advance statuses to Received, Interview, Offer or Rejected. Uncertain messages remain for review. Dismissed notifications are remembered by Gmail message ID in SQLite and never resurface on later scans. It cannot send, edit or delete email. Auto-sync is off by default and can be paused any time.

### Import past applications
Use **Find past applications** in Gmail updates to search recent receipt emails for jobs not already tracked. Review and select the results, then import them as Received. Requisition IDs and confirmed details are retained; no posting URL or deadline is fabricated. This is a one-time read-only scan, separate from automatic status checks, and no record is created until you choose Import.

## Design
The v1.13 interface combines tracking, overview and Gmail controls on one Applications page, with a separate Preflight page for detailed analysis, direct URL import, a graphite and emerald dark color system, and evidence disclosure on demand. See [design notes](design-notes.md) for research, decisions and verification.

## Try it
- Click **Analyze a posting**. Paste a public job URL and click **Import & analyze** to read the page, or click **Try sample** to load a fictional developer internship.
- Analyze: see the term length, cutoff date, possible eligibility issues, required documents, skills, and evidence quotations.
- Review the proposed company/title/deadline/term fields and click **Save opportunity**.
- Visit Applications. Search/filter, update the application status, edit notes, or export a CSV that opens in Excel.
- The calendar and Next actions card summarize saved deadlines, scheduled interviews and follow-ups; click any event or use the one + Schedule button to choose an application and edit dates. When Gmail auto-sync is enabled, clearly confirmed interview times or assessment due dates can populate the local calendar, subject to exact matching and timezone checks. Ambiguity or a conflicting existing date requires manual review. Interview times are kept in local wall-clock time, not synced to Google Calendar. Expand Pipeline breakdown for status counts.
- Visit `http://127.0.0.1:8000/docs` for interactive API documentation.

## Optional AI mode
The default analyzer uses local Python rules. It is **not** a language model. You can optionally enable an OpenAI Responses API integration to extract additional structured findings; fake or unmatched quotations are discarded. The model never submits applications or automatically decides eligibility. Its interpretations still need review.

1. Read the [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart). API access and billing are separate from ChatGPT subscriptions.
2. Create your own API key through the [API platform](https://platform.openai.com/api-keys). Never share it, paste it into chat, or commit it to GitHub.
3. In your local PowerShell terminal, set the key by replacing the placeholder on your computer:

   ```powershell
   $env:OPENAI_API_KEY = "YOUR_OWN_KEY"
   $env:OPENAI_MODEL = "gpt-6.1-terra"
   .\.venv\Scripts\python.exe main.py
   ```

   The placeholder is not a working key. The environment variable applies to the current terminal. An optional alternative is to use your own secure environment configuration. Do not save your key in any source file.
4. Enable **Optional AI extraction** only when you explicitly want to send the posting to OpenAI. Paste public descriptions only; AI requests may incur token charges. See [model details](https://developers.openai.com/api/docs/models/gpt-6.1-terra).
5. If AI fails, the app returns local results and a warning.

The implementation uses the documented [Responses API JSON Schema format](https://developers.openai.com/api/docs/guides/structured-outputs), with `store: false`. The API adapter was tested with mocked responses and missing-key fallback; a live paid request was **not** made. Model access and billing depend on your account.

## Code map
| File | What it does |
|---|---|
| `main.py` | FastAPI routes, validation, JSON responses, and web server |
| `analyzer.py` | Pure Python extraction, date parsing, document rules, skill and eligibility hints |
| `ai_analyzer.py` | Optional API request, structured-output parsing and quote checks |
| `url_importer.py` | Public HTTP requests, HTML/structured metadata extraction, safe URL validation |
| `captures.py` | Temporary, single-use extension draft handoff |
| `extension/` | Chrome Manifest V3 extension and click-triggered page capture |
| `gmail_sync.py` | Optional local read-only Gmail OAuth, recruiting-email matching and past receipt discovery |
| `static/calendar.js` | Local calendar, status-aware date markers and next actions |
| `db.py` | SQLite schema, inserts, queries, updates, deletes, dashboard and CSV export |
| `static/index.html` | Page layout and form controls |
| `static/style.css` | Responsive visual design |
| `static/app.js` | Browser requests and rendering, forms, tracker interactions |
| `tests/test_jobscope.py` | Automated analyzer, API and database tests |
| `benchmark.py` | Repeatable checks on labeled fictional scenarios |

## Test and measure

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe benchmark.py
```

Initial v1 verification: 28 automated tests passed on Python 3.12 with FastAPI installed. 12 fictional postings were evaluated across three fields (deadline, work term, and mandatory document set), with 36/36 exact field checks. These are hand-constructed development cases, not independent real-world validation. Do not describe the 100% result as model accuracy or real-world accuracy.

v1.9: 86 Python tests and 9 focused JavaScript regression scripts passed, including mocked Gmail lifecycle/discovery/import, deduplication, permanent dismissal, conservative status and schedule extraction, calendar dates and legacy DB migration. Local HTTP capture/import/persistence was verified on the test server. The user verified v1.6 and successfully authorized and scanned Gmail; automatic email scheduling still requires a live test with actual interview/assessment messages on the user’s computer. No live mailbox was used for the automated tests. URL import tests used synthetic page/Workday fixtures and mocked network responses; live employer page access is unverified.

For a stronger portfolio metric, collect 30 public postings, label each independently before running JobScope, compare against field-level answers, and time the same manual versus assisted review tasks. Use the template in `docs/learning-guide.md`. Do not invent time savings.

## Privacy, limitations and deployment
- The app runs on localhost, not a publicly hosted server. The database is created in `data/jobscope.sqlite3`; it is excluded from Git.
- URL import makes a public GET request to the user-provided URL without cookies or credentials. Private/tracking query parameters are removed; private networks and non-standard ports are blocked. Sites that require sign-in, block requests or render only JavaScript may require manual paste. Company/domain suggestions must be verified.
- Rules mode does not send posting text externally. AI mode sends the public posting text to OpenAI only after explicit selection; the local profile is not sent. Avoid private job links, résumés, application forms, personal identifiers or API keys.
- It does **not** sign in to WaterlooWorks, scrape restricted portals, submit/rank jobs, or guarantee eligibility.
- The rules analyzer handles common explicit wording. Missing or ambiguous dates and requirements require human verification. Year and term checks are hints, not a complete hiring determination.
- The v1 dashboard, analysis, saved record and status persistence were verified on Windows with the user. v1.1 URL import and automatic prefill passed fixture-based and JavaScript tests; live employer website access must still be tested on Windows.
- v1.3 adds a click-only Chrome extension with activeTab and a local host permission. No background browsing, portal login or automated applications. The extension forwards the visible posting text to the local server and awaits manual review.
- Do not publish your own populated database or private job data. Publish only source code and fictional examples. Credit AI assistance honestly and understand the code before discussing it in interviews.

## GitHub
Before publishing, inspect `.gitignore`, keep the database and all tokens out, and run the tests. Create your repository from the JobScope folder, not from `C:\Dev`. Use a private repository until you confirm the contents are safe to share. See the learning guide for commits and interview practice.


### v1.10
New opportunities default to four months when the posting does not specify a term. Explicit posting durations are retained, and the field is editable. Interview preparation appears in Next actions even when no interview time is available. An undated task does not create a calendar event.

Verification: 93 Python tests and 9 JavaScript regression scripts passed for v1.10. Browser rendering could not be checked on the build computer because its Chromium binary was unavailable; live Gmail automation still requires the user’s local test.

### v1.11 visual polish
Graphite surfaces with a brighter mint accent, contrasting metric cards, real status colours, an integrated Gmail switch, and stronger table typography. No new navigation, storage or Gmail permission changes.

Verification: 95 Python tests and 9 JavaScript regression scripts passed, including contrast checks for all seven statuses and core colours. Live browser preview was unavailable on the build computer.

### v1.12
The tracker sits directly after the metrics. Applications are grouped by actual status (interviews and offers first, then saved, applied, received and closed). Empty groups are omitted, and filters and email/status changes automatically recompute each group.

Verification: 95 Python tests and 10 JavaScript regression scripts passed, including grouped rendering, movement between groups, and filtering. Browser preview remains unavailable in the build environment.

### v1.13 evidence-parser improvements
Recognizes slash-formatted dates, calendar-month ranges and approximate exact-date durations, alternate/disjoint and open-ended work terms, PLUM screenshot and video interview requirements, and more technical skill vocabulary. Suppresses false reference-link and waived-resume detections. 103 Python tests and 11 JavaScript regression scripts pass. See [real-posting benchmark](benchmark-real-postings.md) for baseline, retest, holdout and limitations.
