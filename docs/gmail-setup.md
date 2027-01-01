# Optional Gmail integration

JobScope can suggest or, with separate opt-in consent, automatically apply status updates from recent recruiting emails. This is a **read-only, opt-in integration** with Google's Gmail API, not the assistant's existing mail connector. The app does not require Gmail to work.

## What it can and cannot do
- When you click **Scan Gmail**, JobScope searches up to 50 recent messages from the last 30 days, using recruiting subjects plus terms for your tracked employers or requisitions.
- It uses **Received** for both application receipts and explicit review notices, and recognizes actual interview invitations, assessments, offers, rejections and referrals. It matches exact requisition IDs where possible and otherwise requires exact company/title matches.
- By default, suggestions are reviewed manually. Conditional messages (e.g., if selected) are not treated as confirmed interviews. Uncertain and conflicting messages go to review. Older emails cannot regress an existing status.
- The Gmail read-only scope permits mailbox-wide reading; the application limits its queries and does not send, delete, archive, modify or mark messages read. It does not download attachments. Message evidence stays local; it is not sent to an AI model.
- Enable **Automatic Gmail checks** explicitly to scan immediately and every five minutes while the local JobScope server is running. It does not run when the server is closed. You can turn this off whenever you want. Eligible exact-match, explicit forward status changes are applied locally. Uncertain matches, conflicting decisions, messages older than a manual status edit and assessment/referral messages require review. Applied message IDs and short evidence excerpts are stored in the local database to avoid duplicate updates.

## Step 1: Set up a Google desktop OAuth client

Follow [Google's official Gmail API Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python). In your own Google account:

1. Open the Google Cloud console and create or select a project called JobScope.
2. Enable the Gmail API in that project.
3. Open Google Auth Platform (or the OAuth consent configuration). Configure the app's branding/contact details. For personal testing, use External audience and add your own Gmail address as a test user. Use the read-only Gmail scope, `https://www.googleapis.com/auth/gmail.readonly`.
4. Create an OAuth client of application type **Desktop app**, then download the client JSON file.
5. In your local JobScope directory create `data/gmail` and rename the downloaded JSON to `client_secret.json`. Its exact path should be `C:\Dev\JobScope\data\gmail\client_secret.json`.

**Never share the JSON, access token, or refresh token in chat or upload them to GitHub.** The app stores the token locally at `data/gmail/token.json`. Git ignores the complete data folder.

Google treats Gmail read-only as a restricted scope. External test-mode refresh tokens generally expire after seven days; reconnect if needed. Public distribution of an app requesting a restricted scope may require Google's verification and applicable security requirements. See [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) and [OAuth token expiration](https://developers.google.com/identity/protocols/oauth2).

## Step 2: Install optional Gmail libraries

In the VS Code terminal in JobScope:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-gmail.txt
```

## Step 3: Authorize on your computer

Open a separate VS Code terminal and run:

```powershell
.\.venv\Scripts\python.exe gmail_sync.py connect
```

This opens Google's real consent page. Read and approve the requested read-only scope if you're comfortable. Do not paste credentials anywhere else. Once the terminal confirms, refresh JobScope and open **Email updates**.

## Step 4: Scan and review
Click **Scan Gmail**, then look at suggested updates. If you prefer fewer clicks, turn on automatic checks and confirm consent after reviewing the explanation. Recent automatic changes appear in the update history; you can still manually edit a job or disable automation. Open each original message when needed and approve a suggested status change only if it is correct. Unmatched emails require manual review. Keep accurate posting URLs containing requisition IDs in the tracker to improve matching.

Disconnect disables automatic checks and removes JobScope's locally saved token. Existing tracked jobs and prior local update history are preserved. To fully revoke the OAuth grant, also use your [Google Account connected apps](https://myaccount.google.com/connections) and remove JobScope.

## Verification
The Gmail API calls used for live reading have not been exercised because this requires your own authorization. The status detection, matching, API, background worker, duplicate detection and manual-edit safeguards were tested with simulated email responses, without accessing your actual mailbox.


## Import past applications

Choose **Discover past applications** to search up to 50 recent recruitment
confirmation messages from the last 90 days, including untracked employers.
JobScope requires a concrete job title, plausible recruitment sender, and explicit
receipt wording; it skips general bank/account applications, hackathon entries,
referrals and matches already tracked. The discovery preview does not create
any jobs. Select only correct candidates and confirm **Import selected**.

Reviewed imports start as **Received**, with the actual requisition ID when
available. A posting URL is stored only when a direct, untracked job link
containing that requisition appears in the receipt; otherwise the URL is blank.
You can add a public job link or correct the requisition in the job editor.
Private tracking/referral links are not imported. Candidate previews are
temporarily held in memory for 15 minutes and expire after restart or another
discovery. Imported jobs are stored locally and deduplicated using requisition
IDs, direct links, or exact company/title matches. No messages are modified.

Dismissed messages are recorded permanently by message ID in the local SQLite database, including after restarts. They are excluded from future status scans and receipt discovery. The original Gmail message is untouched.


## Automatic schedule entries from confirmed email

When automatic Gmail checks are enabled, JobScope also recognizes a confirmed,
exact-matched interview with one explicit future date, year, time and timezone
in the message. A numeric ISO timestamp offset or EST/EDT/UTC/ET is supported;
the time is converted to the computer's local timezone. A clearly stated
assessment due date can create a follow-up date and the next action
**Complete assessment**, but only if no conflicting action or follow-up exists.

Ordinary interview invitations, booking links, offered time slots, relative
dates, missing years or timezones, cancellations, rescheduling notices, conflicting
emails and past dates do not create schedule entries. If a different schedule is
already set, it is never silently replaced. Clearing a manually set schedule
also prevents an older email from re-adding it. Review and correct these cases
yourself. Auto-generated schedules have their own local history entry; the same
email may also update the application's status without duplicating either entry.
Calendar attachments are not opened, and the app does not read or write Google
Calendar. All live email reads require your Gmail connection; no actual inbox
was accessed in the automated tests.
