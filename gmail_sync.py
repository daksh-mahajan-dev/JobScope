"""Optional, local-only Gmail recruiting-email review for JobScope.

Setup: enable Gmail API in your own Google Cloud project, configure Google Auth
consent (External/testing; add your Gmail as a test user), create a Desktop app
OAuth client, and save its downloaded JSON as data/gmail/client_secret.json.
Install: python -m pip install google-auth-oauthlib google-api-python-client
Connect: python gmail_sync.py connect (opens Google's consent page).
Disconnect: python gmail_sync.py disconnect; revoke Google's grant separately
at https://myaccount.google.com/connections if desired.
Google guide: https://developers.google.com/workspace/gmail/api/quickstart/python

Only a Gmail read-only scope is requested. This scope permits mailbox-wide
reading; actual queries are restricted to recent recruiting subjects. No messages
are written, no messages or attachments are downloaded to disk, and callers must
confirm any suggested status changes themselves.
"""
import argparse
import base64
from datetime import datetime, timezone, timedelta, date
from email.utils import parseaddr
from html.parser import HTMLParser
from urllib.parse import urlsplit
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


class GmailSyncError(RuntimeError):
    """Safe, user-facing integration error."""


def _paths(data_dir):
    root = Path(data_dir) / "gmail"
    return root / "client_secret.json", root / "token.json"


def connection_status(data_dir=DEFAULT_DATA_DIR):
    client, token = _paths(data_dir)
    dependencies = all(importlib.util.find_spec(name) is not None for name in
                       ("google", "google_auth_oauthlib", "googleapiclient"))
    return {"configured": client.is_file(), "connected": token.is_file(),
            "dependencies_installed": dependencies}


def _write_token(token, credentials):
    token.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=token.parent, prefix=".oauth-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(credentials.to_json())
        os.replace(temporary, token)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _libraries():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise GmailSyncError("Install Google libraries: python -m pip install google-auth-oauthlib google-api-python-client") from exc
    return Request, Credentials, InstalledAppFlow, build


def connect(data_dir=DEFAULT_DATA_DIR):
    """Run only on the user's behalf after an explicit local connect request."""
    client, token = _paths(data_dir)
    if not client.is_file():
        raise GmailSyncError("Save your Google Desktop OAuth client JSON in data/gmail/client_secret.json first.")
    _, _, InstalledAppFlow, _ = _libraries()
    try:
        if "installed" not in json.loads(client.read_text(encoding="utf-8")):
            raise GmailSyncError("Use an OAuth client of application type Desktop app, not Web application.")
        flow = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES)
        credentials = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=180,
                                            open_browser=True, access_type="offline", prompt="consent")
        _write_token(token, credentials)
    except GmailSyncError:
        raise
    except Exception as exc:
        raise GmailSyncError("Google authorization did not complete. Check the desktop client, test user and consent screen.") from exc
    return connection_status(data_dir)


def disconnect(data_dir=DEFAULT_DATA_DIR):
    _, token = _paths(data_dir)
    try: token.unlink(missing_ok=True)
    except OSError as exc: raise GmailSyncError("Could not remove the local Gmail token.") from exc
    return connection_status(data_dir)


def _get_service(data_dir):
    _, token = _paths(data_dir)
    if not token.is_file():
        raise GmailSyncError("Gmail isn't connected. Run python gmail_sync.py connect first.")
    Request, Credentials, _, build = _libraries()
    try:
        credentials = Credentials.from_authorized_user_file(str(token), SCOPES)
        if not credentials.valid:
            if not (credentials.expired and credentials.refresh_token):
                raise GmailSyncError("Gmail authorization expired. Reconnect through Google's consent screen.")
            credentials.refresh(Request())
            _write_token(token, credentials)
        return build("gmail", "v1", credentials=credentials, cache_discovery=False)
    except GmailSyncError:
        raise
    except Exception as exc:
        raise GmailSyncError("Unable to access Gmail. Check network and reconnect if Google authorization expired.") from exc


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").casefold()))


# Deliberately conservative: decisions, not future possibilities. Status is
# inferred from the wording, never from the sender or a lone keyword.
RULES = (
    ("Rejected", "Rejection", (
        r"\b(?:we (?:will|have decided to|are going to) not (?:be )?(?:move|moving|proceed|proceeding|continue|continuing)|we (?:are|will be) unable to (?:proceed|move forward|offer you)|we (?:have )?decided to (?:pursue|proceed with|move forward with) other candidates|we (?:will be|are) moving forward with other candidates|your application (?:has been|was|is) (?:unsuccessful|rejected|not selected)|you (?:were|have been) not selected|you (?:were not|have not been) selected|not selected (?:for|to)|regret to inform you that.{0,100}(?:not|unsuccessful)|position has been filled|we are unable to offer you)\b",
    )),
    ("Offer", "Offer", (
        r"\b(?:we are (?:pleased|delighted|excited) to offer you (?:a|the|this|employment)|we would like to offer you (?:a|the|this)|(?:formal|official|written) offer of employment|your offer letter is (?:attached|available|ready)|pleased to extend (?:an|a|this) (?:employment |job |formal )?offer)\b",
    )),
    ("Interview", "Interview", (
        r"\b(?:we (?:would like|are pleased|are excited) to invite you to (?:an? |participate in an? )?interview|(?:please|kindly) (?:schedule|book|confirm|select a time for) (?:an? |your )?interview|your interview (?:has been|is) (?:confirmed|scheduled)|interview invitation|invitation to (?:an? |your )?interview|we would like to schedule (?:an? |your )?interview)\b",
    )),
    (None, "Assessment", (
        r"\b(?:please (?:complete|take|submit) (?:your |the |this |an? )?(?:online |coding |technical |skills |video )?assessment|we (?:would like|are pleased) to invite you to (?:complete|take) (?:an? |the |your )?(?:online |coding |technical )?assessment|(?:online |coding |technical )?assessment invitation|invitation to (?:complete|take) (?:an? |the )?assessment)\b",
    )),
    ("Received", "Application received", (
        r"\b(?:your application is (?:currently |now )?under review|your application is (?:currently |now )?being reviewed|we are (?:currently |now )?reviewing your application)\b",
    )),
    ("Received", "Application received", (
        r"\b(?:thank you for (?:applying|submitting your application)|we (?:have )?received your application|your application (?:was|has been) (?:received|submitted)|application (?:received|confirmation)|successfully submitted your application)\b",
    )),
    (None, "Referral", (
        r"\b(?:you (?:have been|were) referred|referred you for|employee referral invitation|you have a referral)\b",
    )),
)
CONDITIONAL = re.compile(r"\b(?:if|once|when|should)\s+(?:you|your application)\s+(?:are|is|be|have been|get|qualify|we)\b|\bif selected\b|\bif successful\b|\bmay be invited\b|\bmay receive\b", re.I)


def _lines_to_review(text):
    """Remove obvious quoted text and signatures, and bound work."""
    clean = []
    for line in (text or "")[:50000].splitlines():
        if re.match(r"\s*(?:On .{0,250}wrote:|[- ]*Original Message[- ]*|[- ]*Forwarded message[- ]*|From: .+)$", line, re.I):
            break
        if not line.lstrip().startswith(">"):
            clean.append(line.strip())
    return " ".join(clean)


def classify_email(subject, body=""):
    """Return one conservative classification with a short local evidence excerpt."""
    if re.match(r"\s*(?:re|fw|fwd):", subject or "", re.I):
        # A reply/forward subject can repeat an outdated recruiting decision.
        subject = ""
    text = _lines_to_review(body)
    parts = re.split(r"(?<=[.!?;])\s+|\n+", text) + [subject or ""]
    for status, kind, patterns in RULES:
        for part in parts:
            for pattern in patterns:
                for match in re.finditer(pattern, part, re.I):
                    # Avoid positive status decisions based solely on conditional
                    # boilerplate such as "if selected, please confirm an interview".
                    if CONDITIONAL.search(part):
                        continue
                    start = max(0, match.start() - 60)
                    end = min(len(part), start + 220)
                    return {"suggested_status": status, "kind": kind,
                            "evidence": " ".join(part[start:end].split()),
                            "explicit": bool(part != subject and not re.search(r"\b(?:if|unless|whether|may|might|could|would be|will be considered|not yet|position has been filled)\b", part, re.I))}
    return None


# Workday and similar ATS requisitions. Exact bounded match only; no bare
# numbers that could match dates, phone numbers, or unrelated job postings.
REQ_RE = re.compile(r"(?<![A-Za-z0-9])(?:R[-_]?\d{6,}|[A-Z]{2,5}\d{5,})(?![A-Za-z0-9])", re.I)


def _requisitions(text):
    return {re.sub(r"[^a-z0-9]", "", value.casefold()) for value in REQ_RE.findall(text or "")}


def _phrase(phrase, haystack):
    return bool(phrase and f" {phrase} " in f" {haystack} ")


def match_job(jobs, subject, sender, body):
    """Return (job or None, reason); ambiguity is never silently resolved."""
    # Match requisitions against subject/body, not a spoofable sender name.
    evidence = subject + "\n" + _lines_to_review(body)
    ids = _requisitions(evidence)
    exact = [job for job in jobs if ids & _requisitions(" ".join(str(job.get(x) or "") for x in ("url", "title", "requisition_id", "job_id")))]
    if len(exact) == 1 and len(ids) == 1:
        return exact[0], "Exact requisition ID"
    if exact or len(ids) > 1:
        return None, "Multiple requisitions or matching jobs; choose manually."
    if ids:
        return None, "An email requisition does not match a tracked job."
    normalized = _norm(evidence)
    display, address = parseaddr(sender)
    domain = address.partition("@")[2].partition(".")[0].casefold()
    company_text = _norm(evidence + " " + display + " " + domain)
    candidates = []
    for job in jobs:
        title, company = _norm(job.get("title")), _norm(job.get("company"))
        if len(title.split()) < 2 or len(company) < 2:
            continue
        if _phrase(title, normalized) and _phrase(company, company_text):
            candidates.append(job)
    if len(candidates) == 1:
        return candidates[0], "Exact company and job title"
    return None, ("Several tracked jobs match; choose manually." if candidates else
                  "No exact requisition or company/title match.")


def _sender_matches_job(sender, job):
    """Restrict auto changes to employer/recognized recruiting-platform domains.
    This is a conservative sender heuristic, not authentication of an employer.
    """
    from urllib.parse import urlsplit
    _, address = parseaddr(sender)
    domain = address.partition("@")[2].casefold().strip(".")
    if not domain or "." not in domain:
        return False
    free=("gmail.com","outlook.com","hotmail.com","yahoo.com","icloud.com","aol.com")
    if any(domain==x or domain.endswith("."+x) for x in free):
        return False
    common_multi_suffix={"co.uk","org.uk","com.au","co.nz","co.in","co.jp"}
    def registrable(host):
        parts=host.casefold().strip(".").split(".")
        if len(parts)<2: return ""
        count=3 if ".".join(parts[-2:]) in common_multi_suffix else 2
        return ".".join(parts[-count:]) if len(parts)>=count else ""
    ats=("myworkday.com","myworkdayjobs.com","workday.com","greenhouse.io",
         "lever.co","ashbyhq.com","icims.com","smartrecruiters.com","successfactors.com")
    if any(domain==x or domain.endswith("."+x) for x in ats):
        return True
    host=urlsplit(job.get("url") or "").hostname or ""
    if host and registrable(host) and registrable(domain)==registrable(host):
        return True
    brand=_norm(job.get("company")).split()
    if brand and len(brand[0])>=3 and brand[0] not in ("the","group","company"):
        company_label=registrable(domain).split(".")[0]
        return company_label in (brand[0],"".join(brand))
    return False


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "blockquote"):
            self.skip += 1
        elif not self.skip:
            self.text.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "blockquote"):
            self.skip = max(0, self.skip - 1)
        elif not self.skip:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)


def _body(payload):
    plain, html = [], []

    def visit(part):
        if part.get("filename") or any(h.get("name", "").lower() == "content-disposition" and "attachment" in h.get("value", "").lower() for h in part.get("headers", [])):
            return
        raw = part.get("body", {}).get("data", "")
        mime = part.get("mimeType", "")
        if raw and len(raw) <= 250000 and mime in ("text/plain", "text/html"):
            try:
                content = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8", errors="replace")
            except (ValueError, TypeError):
                content = ""
            if mime == "text/plain":
                plain.append(content)
            else:
                parser = _HTMLText()
                parser.feed(content)
                html.append("".join(parser.text))
        for child in part.get("parts", []):
            visit(child)

    visit(payload)
    return "\n".join(plain or html)[:50000]


def _message_fields(message):
    payload = message.get("payload") or {}
    headers = {item["name"].casefold(): item.get("value", "") for item in payload.get("headers", [])}
    try:
        received = datetime.fromtimestamp(int(message.get("internalDate", "")) / 1000, timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        received = None
    return (headers.get("subject", ""), headers.get("from", ""),
            _body(payload) or message.get("snippet", ""), received)


def _job_search_terms(jobs):
    # Search only recruiting messages mentioning at least one tracked employer
    # or requisition. Never include the user's private notes or URLs.
    terms=[]
    for job in jobs[:100]:
        company=" ".join(re.findall(r"[\w&.-]+",str(job.get("company") or "")))[:120]
        host=(urlsplit(str(job.get("url") or "")).hostname or "").lower()
        if company:
            terms.append('"' + company + '"')
        if host:
            parts=host.split(".")
            brand=parts[0] if host.endswith(".myworkdayjobs.com") else parts[-2] if len(parts)>1 else ""
            if brand and brand not in {"workday","greenhouse","lever","linkedin","indeed","jobs","careers","co","com","org"}:
                terms.append("from:"+brand)
                terms.append('"' + brand + '"')
        ids=REQ_RE.findall(" ".join(str(job.get(k) or "") for k in ("url","title","requisition_id")))
        terms.extend('"' + i + '"' for i in ids)
    return list(dict.fromkeys(terms))[:60]

STATUS_ORDER = {"Saved": 0, "Applied": 1, "Received": 2, "Interview": 3, "Offer": 4}

def valid_transition(current, proposed):
    if not proposed or current == proposed or current in ("Offer", "Rejected", "Withdrawn"):
        return False
    if proposed == "Rejected":
        return current in STATUS_ORDER
    return current in STATUS_ORDER and proposed in STATUS_ORDER and STATUS_ORDER[proposed] > STATUS_ORDER[current]

# Only explicit full dates with a year and explicit timezone for a time.
_MONTHS = r"January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
_HUMAN_DATE = r"(?P<month>"+_MONTHS+r")\.?\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?[,]?\s+(?P<year>20\d{2})"
_DATE_TIME = re.compile(_HUMAN_DATE+r"\s*(?:,|at|Time:|[-–—])?\s*(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>AM|PM)?\s*(?P<zone>EST|EDT|UTC|ET)(?![A-Za-z])",re.I)
_ISO_DATETIME = re.compile(r"(?<![\d-])(?P<stamp>20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2}))(?![\d:])",re.I)
_ISO_DATE = re.compile(r"(?<![\d-])20\d{2}-\d{2}-\d{2}(?![\d-])")
_INTERVIEW_CONFIRMED = re.compile(r"\b(?:your interview (?:has been |is |was )?(?:confirmed|scheduled)|interview (?:confirmation|confirmed|scheduled)|we (?:have )?(?:confirmed|scheduled) your interview|your (?:upcoming )?interview will (?:be held|take place))\b",re.I)
_ASSESSMENT_DUE = re.compile(r"\b(?:complete|submit|finish|take) (?:your |the |this |an? )?(?:online |coding |technical |skills |video )?assessment\b.{0,85}?\b(?:by|before|due|deadline)\b|\bassessment (?:deadline|due date|is due)\b",re.I)
_UNCERTAIN_TIME = re.compile(r"\b(?:choose|select|pick|available|availability|options|time slots?|tentative|cancelled|canceled|cancellation|reschedul(?:e|ed|ing)|if selected|if you are selected|subject to change)\b",re.I)

def _et_offset(value):
    # Canada/Eastern's modern DST transition rule. Ambiguous/missing
    # transition hours are intentionally not guessed.
    from calendar import monthcalendar, SUNDAY
    year=value.year
    sundays=lambda m: [week[SUNDAY] for week in monthcalendar(year,m) if week[SUNDAY]]
    spring=datetime(year,3,sundays(3)[1],2)
    autumn=datetime(year,11,sundays(11)[0],2)
    if spring<=value<spring+timedelta(hours=1) or autumn-timedelta(hours=1)<=value<autumn:
        return None
    return timezone(timedelta(hours=-4 if spring+timedelta(hours=1)<=value<autumn else -5))

def _human_date(match):
    month=match["month"].rstrip(".")[:3].title()
    return datetime.strptime(f"{month} {match['day']} {match['year']}","%b %d %Y")

def _localize(value,local_tz=None):
    return value.astimezone(local_tz) if local_tz is not None else value.astimezone()

def extract_schedule(subject,body,received_at,*,now=None,local_tz=None):
    """A reviewed explicit date; never invent a missing time, year or zone.

    Returns a schedule object or None plus no side effects. Ambiguous emails
    remain ordinary Interview/Assessment inbox suggestions.
    """
    if re.match(r"\s*(?:fw|fwd):",subject or "",re.I):
        return None
    if not received_at:
        return None
    try:
        received=datetime.fromisoformat(received_at)
        if received.tzinfo is None: return None
    except (ValueError,TypeError):
        return None
    now=now or datetime.now(timezone.utc)
    text=_lines_to_review(body)
    if _UNCERTAIN_TIME.search(text) or CONDITIONAL.search(text):
        return None
    interview=bool(_INTERVIEW_CONFIRMED.search(text) or _INTERVIEW_CONFIRMED.search(subject or ""))
    assessment=bool(_ASSESSMENT_DUE.search(text))
    if interview==assessment: # neither, or multiple distinct events
        return None
    candidates=[]
    for m in _ISO_DATETIME.finditer(text):
        try:
            dt=datetime.fromisoformat(m["stamp"].replace("Z","+00:00").replace("z","+00:00"))
            candidates.append((dt,m.group(),dt.strftime("%z"),m.span()))
        except ValueError: continue
    for m in _DATE_TIME.finditer(text):
        try:
            dt=_human_date(m)
            hour=int(m["hour"]); minute=int(m["minute"] or 0)
            ampm=(m["ampm"] or "").upper()
            if ampm:
                if not 1<=hour<=12: continue
                hour=hour%12+(12 if ampm=="PM" else 0)
            elif hour<=12: # ambiguous human 10 o'clock without AM/PM
                continue
            dt=dt.replace(hour=hour,minute=minute)
            zone=m["zone"].upper()
            tz={"EST":timezone(timedelta(hours=-5)),"EDT":timezone(timedelta(hours=-4)),"UTC":timezone.utc}.get(zone) if zone!="ET" else _et_offset(dt)
            if tz is None: continue
            candidates.append((dt.replace(tzinfo=tz),m.group(),zone,m.span()))
        except (ValueError,KeyError): continue
    # Reject multiple distinct timestamps; if one time and multiple date mentions,
    # avoid associating a nearby time with the wrong event.
    unique={c[0].astimezone(timezone.utc):c for c in candidates}
    if len(unique)>1:
        return None
    if unique:
        dt,quote,zone,span=next(iter(unique.values()))
        all_dates=list(re.finditer(_HUMAN_DATE,text,re.I))+list(_ISO_DATE.finditer(text))
        if any(not (span[0]<=m.start()<span[1]) for m in all_dates): return None
        outside=text[:span[0]]+" "+text[span[1]:]
        if re.search(r"\b\d{1,2}:\d{2}\b|\b\d{1,2}\s*(?:AM|PM)\b",outside,re.I): return None
        cue=_INTERVIEW_CONFIRMED.search(text) if interview else _ASSESSMENT_DUE.search(text)
        if cue and not (-80<=span[0]-cue.end()<=200): return None
        if re.search(r"\b(?:paperwork|application deadline|registration deadline)\b",text[max(0,span[0]-60):span[0]],re.I): return None
        if dt<=now or dt<=received: return None
        local=_localize(dt,local_tz)
        return {"kind":"interview" if interview else "assessment",
                "interview_at":local.strftime("%Y-%m-%dT%H:%M") if interview else None,
                "follow_up_date":local.date().isoformat() if assessment else None,
                "evidence":quote,"source_timezone":zone}
    if interview:
        return None
    # Date-only deadline is acceptable, but never discard an unsafely specified
    # time (e.g. 9am, 10:00 or unsupported timezone).
    if re.search(r"\b\d{1,2}:\d{2}\b|\b\d{1,2}\s*(?:AM|PM)\b|\b(?:PST|PDT|CST|CDT|GMT|BST)\b",text,re.I):
        return None
    dates=[]
    for m in re.finditer(_HUMAN_DATE,text,re.I):
        try: dates.append((_human_date(m).date(),m.group()))
        except ValueError: continue
    for m in _ISO_DATE.finditer(text):
        try: dates.append((date.fromisoformat(m.group()),m.group()))
        except ValueError: continue
    if len({d for d,_ in dates})!=1: return None
    d,quote=dates[0]
    if d<_localize(now,local_tz).date() or d<_localize(received,local_tz).date(): return None
    return {"kind":"assessment","interview_at":None,"follow_up_date":d.isoformat(),
            "evidence":quote,"source_timezone":"date only"}

def scan_gmail(jobs, data_dir=DEFAULT_DATA_DIR, *, days=30, max_messages=50, service=None, exclude_message_ids=None):
    """Bounded scan; never changes any job. 'service' permits offline unit tests."""
    days = max(1, min(int(days), 90))
    max_messages = max(1, min(int(max_messages), 100))
    if not jobs:
        return {"suggestions": [], "review": [], "scanned": 0, "truncated": False}
    service = service if service is not None else _get_service(data_dir)
    suggestions, review, seen, scanned = [], [], set(exclude_message_ids or ()), 0
    schedule_candidates=[]
    terms=_job_search_terms(jobs)
    if not terms:
        return {"suggestions": [], "review": [], "scanned": 0, "truncated": False}
    query = (f"newer_than:{days}d -in:sent -in:drafts "
             "{subject:application subject:applying subject:applied subject:interview subject:assessment subject:offer "
             "subject:recruiting subject:recruitment subject:referral subject:career subject:position "
             "subject:candidacy subject:next subject:recruiter subject:HireVue subject:congratulations} "
             "{"+" ".join(terms)+"}")
    try:
        messages = service.users().messages()
        result = messages.list(userId="me", q=query, maxResults=max_messages, includeSpamTrash=False).execute()
        for item in result.get("messages", [])[:max_messages]:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            message = messages.get(userId="me", id=item["id"], format="full").execute()
            scanned += 1
            if set(message.get("labelIds", [])) & {"SENT", "DRAFT", "SPAM", "TRASH"}:
                continue
            subject, sender, body, received = _message_fields(message)
            classification = classify_email(subject, body)
            schedule=extract_schedule(subject,body,received)
            if not classification and not schedule:
                continue
            if not classification:
                classification={"suggested_status":"Interview" if schedule["kind"]=="interview" else None,
                                "kind":"Interview" if schedule["kind"]=="interview" else "Assessment",
                                "explicit":True,"evidence":schedule["evidence"]}
            job, reason = match_job(jobs, subject, sender, body)
            record = {**classification, "message_id": item["id"], "subject": subject[:250],
                      "sender": sender[:250], "received_at": received, "reason": reason}
            if not job:
                review.append({**record, "job_id": None, **({"schedule":schedule} if schedule else {})})
                continue
            current, proposed = job.get("status"), classification["suggested_status"]
            record["auto_eligible"] = bool(classification["explicit"] and not re.match(r"\s*(?:fw|fwd):", subject, re.I) and reason in ("Exact requisition ID", "Exact company and job title") and _sender_matches_job(sender,job))
            if not record["auto_eligible"] and classification["suggested_status"]:
                reason += "; review wording or recruiting sender evidence before applying."
                record["reason"]=reason
            record.update(job_id=job.get("id"), company=job.get("company"),
                          title=job.get("title"), current_status=current)
            if schedule:
                schedule_record={**record,"suggested_status":None,
                    "kind":"Interview schedule" if schedule["kind"]=="interview" else "Assessment deadline",
                    "schedule":schedule,"evidence":schedule["evidence"],
                    "auto_eligible":bool(reason.startswith(("Exact requisition ID","Exact company and job title")) and
                                         _sender_matches_job(sender,job) and
                                         not re.match(r"\s*(?:fw|fwd):",subject,re.I))}
                already_set=(schedule["kind"]=="interview" and job.get("interview_at")==schedule["interview_at"] or
                    schedule["kind"]=="assessment" and job.get("follow_up_date")==schedule["follow_up_date"] and job.get("next_action")=="Complete assessment")
                if current in ("Offer","Rejected","Withdrawn"):
                    review.append({**schedule_record,"reason":"Schedule conflicts with a terminal application status."})
                elif not already_set:
                    schedule_candidates.append(schedule_record)
            if current == proposed:
                continue
            if schedule and proposed is None:
                continue
            # Older confirmations and interview invitations must not regress
            # status even if the user has not manually dismissed the email.
            if proposed and not valid_transition(current, proposed):
                record["reason"] += "; possible old or conflicting update."
                review.append(record)
                continue
            suggestions.append(record)
        # Distinct status decisions can form a valid historical sequence;
        # only a strictly chronological, non-regressive sequence is safe.
        grouped = {}
        retained = []
        for record in suggestions:
            if record["suggested_status"]:
                grouped.setdefault(record["job_id"], []).append(record)
            else:
                retained.append(record)
        for records in grouped.values():
            statuses = {x["suggested_status"] for x in records}
            if len(statuses) == 1:
                retained.append(max(records, key=lambda x: x.get("received_at") or ""))
                continue
            ordered = sorted(records, key=lambda x: x.get("received_at") or "")
            distinct = []
            for record in ordered:
                if not distinct or distinct[-1]["suggested_status"] != record["suggested_status"]:
                    distinct.append(record)
            consistent = (all(x.get("received_at") for x in distinct) and
                          all(a["received_at"] < b["received_at"] and
                              valid_transition(a["suggested_status"], b["suggested_status"])
                              for a,b in zip(distinct, distinct[1:])))
            if consistent:
                retained.append(ordered[-1])
            else:
                for record in records:
                    record["reason"] += "; multiple conflicting status decisions in this scan."
                    review.append(record)
        # A message can contain a status change and an explicit schedule.
        # Schedule candidates are independent and conflicting dates are reviewed.
        grouped_schedules={}
        terminal_jobs={r.get("job_id") for r in retained+review if r.get("suggested_status") in ("Rejected","Offer")}
        for record in schedule_candidates:
            grouped_schedules.setdefault((record["job_id"],record["schedule"]["kind"]),[]).append(record)
        for (job_id,_),records in grouped_schedules.items():
            values={(r["schedule"]["interview_at"],r["schedule"]["follow_up_date"]) for r in records}
            if len(values)>1 or job_id in terminal_jobs:
                review.extend({**r,"reason":"Conflicting schedule or application decisions; review manually."} for r in records)
            else:
                retained.insert(0,max(records,key=lambda r:r.get("received_at") or ""))
        return {"suggestions": retained, "review": review, "scanned": scanned,
                "truncated": bool(result.get("nextPageToken"))}
    except GmailSyncError:
        raise
    except Exception as exc:
        raise GmailSyncError("Gmail scan could not finish. No jobs were changed. Try again or reconnect.") from exc



_RECEIPT_TITLE=(
    r"\b(?:we(?:'ve| have) received your application|we received your application|your application (?:has been|was) received|thank you for (?:applying|submitting your application)) (?:for|to) (?:the )?(.{3,220}?)(?=\s+role\b|\s+position\b|\s+\(?(?:req(?:uisition)?(?: id)?[:#]?\s*)?R[-_]?\d{6,}|[.!?](?:\s|$)|$)",
)
_JOB_TITLE_CUE=re.compile(r"\b(?:intern(?:ship)?|co[- ]?op|developer|engineer|analyst|associate|specialist|assistant|manager|coordinator|technician|scientist|researcher|consultant|designer|accountant|officer|representative|trainee|student|software|data|customer service|recruiter)\b",re.I)

def _receipt_company(sender, subject, body):
    display,address=parseaddr(sender)
    domain=address.partition("@")[2].lower()
    if domain=="bmo.com" or domain.endswith(".bmo.com"):
        return "BMO"
    if (domain=="rbc.com" or domain.endswith(".rbc.com") or
        (domain=="myworkday.com" and address.partition("@")[0].lower()=="rbc")):
        return "RBC"
    # Require a company named in the actual message or sender display, with
    # a corresponding employer/ATS domain. Never infer from arbitrary domains.
    name=re.sub(r"\s*[-|:]?\s*(?:HR|Talent Acquisition|Recruitment|Recruiting|Careers|Human Resources)\s*$","",display,flags=re.I).strip()
    if len(name)<2 or len(name)>100 or _norm(name) in ("no reply","noreply","workday","recruiting","talent acquisition","career team"):
        return ""
    if _sender_matches_job(sender,{"company":name,"url":""}):
        return name
    return ""

def receipt_duplicate(candidate,jobs):
    ids=_requisitions(candidate.get("requisition_id",""))
    for job in jobs:
        job_ids=_requisitions(" ".join(str(job.get(k) or "") for k in ("requisition_id","url","title")))
        if ids and job_ids and ids & job_ids:
            return job
        if ids and job_ids and ids.isdisjoint(job_ids):
            continue
        if _norm(candidate.get("company"))==_norm(job.get("company")) and _norm(candidate.get("title"))==_norm(job.get("title")):
            return job
        if candidate.get("url") and candidate.get("url")==job.get("url"):
            return job
    return None

def _receipt_url(body,company,req,sender):
    # Preserve only an actual direct job URL with the exact requisition.
    # No referral query, redirect, tracking token, or guessed URLs.
    ids=_requisitions(req)
    if not ids:
        return ""
    for raw in re.findall(r"https://[^\s<>\"']+",body):
        raw=raw.rstrip(".,);]")
        try:
            u=urlsplit(raw)
            if (not u.hostname or u.username or u.password or u.query or u.fragment or
                u.port not in (None,443) or not re.search(r"/jobs?/",u.path,re.I) or
                not ids.intersection(_requisitions(u.path))):
                continue
            if _sender_matches_job("Recruiter <x@"+u.hostname+">",{"company":company,"url":""}):
                return raw[:2000]
        except ValueError:
            continue
    return ""

def receipt_work_term(title):
    """A user default is not evidence: report whether the title contained the duration."""
    matches=set()
    for match in re.finditer(r"\b(\d{1,2})(?:\s*[-–—]\s*(\d{1,2}))?\s+months?\b",title or "",re.I):
        low=int(match.group(1)); high=int(match.group(2) or low)
        if 1<=low<=high<=24:
            matches.add(f"{low}-{high} months" if low!=high else f"{low} months")
    if len(matches)==1:
        return next(iter(matches)), "receipt title"
    return "4 months", "default"

def extract_receipt(subject,sender,body,received_at=None):
    """Extract only explicit application receipts with concrete employer/role evidence."""
    if re.match(r"\s*(?:re|fw|fwd):",subject or "",re.I):
        return None
    clean=_lines_to_review(body)
    # Prefer explicit receipt words in subject or original body.
    evidence=(subject+"\n"+clean).replace("’","'").replace("‘","'")
    if not re.search(r"\b(?:received your application|application (?:has been |was )?received|thank you for (?:applying|submitting your application)|application confirmation)\b",evidence,re.I):
        return None
    company=_receipt_company(sender,subject,clean)
    if not company:
        return None
    # Parse title from receipt language, not unrelated text or metadata.
    title=""
    for text in (subject.replace("’","'"), clean.replace("’","'")):
        for pattern in _RECEIPT_TITLE:
            m=re.search(pattern,text,re.I)
            if m:
                prefix=text[max(0,m.start()-100):m.start()]
                if re.search(r"\b(?:if|unless|whether|once)\b[^.!?]*$",prefix,re.I):
                    continue
                title=m.group(1).strip(" \t-:–—,")
                break
        if title: break
    if not title:
        return None
    # BMO's title includes term length before the final requisition.
    title=re.sub(r"\s*[-–—]?\s*\(?(?:Req(?:uisition)?(?: ID)?[:#]?\s*)?(?:R[-_]?\d{6,}|[A-Z]{2,5}\d{5,})\)?\s*$","",title,flags=re.I).strip(" -–—:.,")
    if not title or len(title)>180 or _norm(title)==_norm(company):
        return None
    ids=REQ_RE.findall(evidence)
    canonical={re.sub(r"[^a-z0-9]","",i.casefold()):i.upper() for i in ids}
    if len(canonical)>1:
        return None
    req=next(iter(canonical.values()),"")
    # No credit-card, program or account receipt based merely on the word
    # 'application'. Require unmistakable employment-role vocabulary.
    if not _JOB_TITLE_CUE.search(title):
        return None
    if re.search(r"\b(?:hackathon|scholarship|university admission|credit card|bank account|visa application)\b",title,re.I):
        return None
    if CONDITIONAL.search(subject):
        return None
    work_term,term_source=receipt_work_term(title)
    return {"company":company,"title":title,"requisition_id":req,"work_term":work_term,"work_term_source":term_source,
            "url":_receipt_url(clean,company,req,sender),"received_at":received_at,
            "subject":subject[:250],"evidence":(subject if re.search(r"received|applying",subject,re.I) else clean[:220])[:250]}

def discover_receipts(jobs,data_dir=DEFAULT_DATA_DIR,*,days=90,max_messages=50,service=None,exclude_message_ids=None):
    """Explicit bounded discovery. No application rows created here."""
    days=max(1,min(int(days),90)); max_messages=max(1,min(int(max_messages),50))
    service=service if service is not None else _get_service(data_dir)
    query=(f"newer_than:{days}d -in:sent -in:drafts "
           '{subject:"received your application" subject:"application received" '
           'subject:"thank you for applying" subject:"application confirmation" '
           'subject:"application submitted" subject:"application for"}')
    candidates=[]; scanned=0; seen=set(exclude_message_ids or ())
    try:
        messages=service.users().messages()
        result=messages.list(userId="me",q=query,maxResults=max_messages,includeSpamTrash=False).execute()
        for item in result.get("messages",[])[:max_messages]:
            if item["id"] in seen: continue
            seen.add(item["id"])
            message=messages.get(userId="me",id=item["id"],format="full").execute()
            scanned+=1
            if set(message.get("labelIds",[])) & {"SENT","DRAFT","SPAM","TRASH"}: continue
            subject,sender,body,received=_message_fields(message)
            candidate=extract_receipt(subject,sender,body,received)
            if candidate and not receipt_duplicate(candidate,jobs+candidates):
                candidates.append({**candidate,"message_id":item["id"]})
        return {"candidates":candidates,"scanned":scanned,"truncated":bool(result.get("nextPageToken"))}
    except GmailSyncError:
        raise
    except Exception as exc:
        raise GmailSyncError("Gmail application discovery could not finish. No jobs were imported.") from exc

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Connect JobScope to Gmail (read-only).")
    parser.add_argument("command", choices=("connect", "disconnect", "status"))
    command = parser.parse_args().command
    try:
        output = {"connect": connect, "disconnect": disconnect,
                  "status": connection_status}[command]()
        print(json.dumps(output, indent=2))
    except GmailSyncError as error:
        parser.exit(1, str(error) + "\n")
