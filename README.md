# JobScope

A local-first co-op application analyzer and tracker designed to help students spend less time interpreting job postings and more time applying.

![JobScope dashboard](jobscope-dashboard.png)
*Demo workspace with fictional applications.*
## Why I built it
During my first co-op search, I was repeatedly hunting for deadlines, work-term lengths and required documents across employer websites. JobScope brings these into a single evidence-backed review, then keeps application statuses organized.

## Features

- **One-click import:** a Chrome Manifest V3 extension captures the visible posting and sends it to the local app.
- **Evidence-backed extraction:** Python rules identify dates, term lengths, required application items and skills; missing or ambiguous values remain reviewable.
- **Application pipeline:** save, organize and search opportunities in a SQLite database; export a CSV and track interviews and follow-ups on a calendar.
- **Optional Gmail synchronization:** read-only OAuth, requisition and title matching, conservative status updates and explicit handling of uncertain messages.
- **Local-first:** no account or paid API is required for rules mode. Optional integrations are opt-in.

## Tech stack

Python · FastAPI · SQLite · JavaScript · HTML/CSS · Chrome Manifest V3 · Gmail API/OAuth

```
Public posting / Chrome extension
             |
          FastAPI
             |
  Extraction and validation
             |
           SQLite
             |
   Dashboard / local calendar
             ^
      Optional Gmail API
```

## Results

| Measure | Result |
|---|---:|
| Personal timing pilot (4 postings) | ~360 s manually → 11 s assisted (~97% less time) |
| Public-posting benchmark | 23 postings, 5 employers, 230 local API requests |
| Held-out field checks | 18/18 across 6 postings |
| Local API processing, p95 | 14.49 ms (excludes page retrieval/UI) |
| Automated checks | 103 Python tests + 11 JavaScript regression scripts |

The personal timing pilot is a single-person sequential comparison, not a controlled user study. The holdout is small and shares employer templates with the development set. Missing values are evaluated as unknown rather than guessed. These results do not establish universal extraction accuracy. See [benchmark report](docs/benchmark-real-postings.md) and [CSV results](docs/benchmark-real-postings.csv).

## Run locally (Windows)

Open PowerShell in the repository folder:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use **Try sample** on the Preflight page for a fictional posting. The API docs are available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

For setup on other systems, see the [full setup guide](docs/setup.md). The [Chrome extension](extension/README.md) and [Gmail integration](docs/gmail-setup.md) are optional. Use a separate Google Cloud Desktop OAuth client; never commit credentials or tokens.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

JavaScript regression scripts can be run with Node.js; see the `tests/test_*js` files. Test fixtures are synthetic. No mailbox is contacted by automated tests.

## Privacy and limitations

JobScope does not submit applications, guarantee eligibility or access private job portals. Its default rules mode runs locally. Private network URL imports are blocked, Gmail is read-only, and the database and credentials are intentionally excluded from Git. Review extracted evidence against original job postings before applying.

This is an AI-assisted student project, developed through iterative product design, testing, debugging and validation. The repository contains source and non-identifying benchmark data only.
