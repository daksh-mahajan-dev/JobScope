# v1.0 verification
- 28 automated tests passed (14 analyzer checks and 14 API/database checks).
- 12 synthetic posting cases, 36 exact field checks (36/36 matched); development fixtures, not independent validation.
- JavaScript syntax checked with Node.
- Local server started successfully; API and persistence were exercised using FastAPI's TestClient.
- Live OpenAI call not tested (no API key or billing authorization). Mocked integration and no-key fallback tested.
- Browser workflow could not be verified: the environment has no working Chromium binary; its separate cloud browser could not connect to the localhost app. User should test the full browser flow after installing dependencies on Windows.
- Build and tests were executed on Python 3.12, not the user's Python 3.14. The source uses standard Python 3.12+ syntax and common dependencies.

- Follow-up on Windows: dashboard launched; save operation exposed an asynchronous event-reference bug. Patched form reset and added one passing JavaScript regression test. Awaiting user confirmation of the patched browser save flow.

## v1.1 URL-import upgrade
- Windows v1 dashboard displayed, real Borealis posting analyzed, sample and real job saved, status survived a reload (user confirmed).
- Corrected overly specific “Git” inference from generic code management tooling.
- 40 Python tests passed, including 12 new URL parsing/import/persistence/SSRF checks.
- Two JavaScript regression tests passed (save reset and URL import/prefill).
- Network responses were fixture-based, not a live employer-site test. Attempted public RBC URL in build environment but DNS could not resolve; Windows testing is needed. A JS-only/blocked page gets a manual-paste fallback.

## v1.2 product-interface redesign
- 42 Python tests passed, including new DOM control/ID checks; two JavaScript regression tests passed.
- Core text and status color pairs tested at 4.8:1 or higher.
- Application data and API remain compatible. No database migration required.
- Updated layout needs visual verification on the user's Windows browser.

## v1.3 Chrome extension
- 48 Python tests passed, including temporary capture storage, expiry, one-use behavior, URL sanitization and manual-save integration.
- 4 JavaScript regression scripts passed, including mock Chrome action, local transport, and capture-draft prefill with AI disabled.
- Manifest permissions are limited to activeTab, scripting, and the local server; no automatic content scripts.
- Real Chrome extension installation and live job-page capture need testing on the local Windows installation (mock Chrome APIs are not real-browser proof).

## v1.4 optional Gmail
- 58 Python tests and four JavaScript regression scripts passed.
- Added conservative classification, requisition/title/company matching, restricted searches, contradiction handling and explicit manual application of status suggestions.
- Google OAuth and Gmail API calls are untested live; require user's local authorization and optional dependencies. No mailbox access was attempted in development.
