"""SQLite persistence. SQL placeholders prevent SQL injection."""
from __future__ import annotations
import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

STATUSES = ("Saved","Applied","Received","Interview","Offer","Rejected","Withdrawn")

@contextmanager
def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn=sqlite3.connect(path,timeout=10)
    conn.row_factory=sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def init_db(path: Path):
    with connect(path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL, title TEXT NOT NULL,
            location TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
            deadline TEXT, work_term TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Saved',
            notes TEXT NOT NULL DEFAULT '', analysis TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")

        columns={r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
        if "requisition_id" not in columns:
            conn.execute("ALTER TABLE jobs ADD COLUMN requisition_id TEXT NOT NULL DEFAULT ''")
        if "manual_status_at" not in columns:
            conn.execute("ALTER TABLE jobs ADD COLUMN manual_status_at TEXT")
        for name,definition in (("interview_at","TEXT"),("follow_up_date","TEXT"),("next_action","TEXT NOT NULL DEFAULT ''")):
            if name not in columns:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
        for name in ("manual_interview_edit_at","manual_followup_edit_at"):
            if name not in columns:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} TEXT")
        # v1.8.2 simplifies the pipeline; no job is removed and timestamps stay intact.
        conn.execute("UPDATE jobs SET status='Received' WHERE status='Under review'")
        conn.execute("""CREATE TABLE IF NOT EXISTS gmail_automation (
            id INTEGER PRIMARY KEY CHECK (id=1), enabled INTEGER NOT NULL DEFAULT 0,
            last_checked TEXT, last_error TEXT, last_scan TEXT NOT NULL DEFAULT '{}'
        )""")
        conn.execute("INSERT OR IGNORE INTO gmail_automation(id) VALUES(1)")
        conn.execute("""CREATE TABLE IF NOT EXISTS gmail_events (
            message_id TEXT PRIMARY KEY, job_id INTEGER NOT NULL,
            payload TEXT NOT NULL, applied_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS gmail_schedule_events (
            message_id TEXT PRIMARY KEY, job_id INTEGER NOT NULL,
            payload TEXT NOT NULL, applied_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS gmail_dismissed (
            message_id TEXT PRIMARY KEY, dismissed_at TEXT NOT NULL
        )""")

def gmail_dismissed_ids(path):
    with connect(path) as conn:
        return {row["message_id"] for row in conn.execute("SELECT message_id FROM gmail_dismissed")}

def gmail_dismiss(path,message_id):
    """Remember a dismissed email forever in the local database, not Gmail."""
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR IGNORE INTO gmail_dismissed(message_id,dismissed_at) VALUES(?,?)",
                     (message_id,datetime.now(timezone.utc).isoformat()))
        row=conn.execute("SELECT last_scan FROM gmail_automation WHERE id=1").fetchone()
        scan=json.loads(row["last_scan"])
        for key in ("suggestions","review"):
            scan[key]=[item for item in scan.get(key,[]) if item.get("message_id")!=message_id]
        conn.execute("UPDATE gmail_automation SET last_scan=? WHERE id=1",(json.dumps(scan),))
    return {"dismissed":True}


def normalize_legacy_status(record):
    """Render historical Gmail events with the simplified status vocabulary."""
    result=dict(record)
    for key in ("status","previous_status","current_status","suggested_status"):
        if result.get(key)=="Under review":
            result[key]="Received"
    if result.get("kind")=="Application under review":
        result["kind"]="Application received"
    return result

def gmail_automation(path):
    with connect(path) as conn:
        row=conn.execute("SELECT * FROM gmail_automation WHERE id=1").fetchone()
        scan={"suggestions":[],"review":[],"scanned":0,"truncated":False}
        scan.update(json.loads(row["last_scan"]))
        dismissed={r["message_id"] for r in conn.execute("SELECT message_id FROM gmail_dismissed")}
        for key in ("suggestions","review"):
            scan[key]=[normalize_legacy_status(item) for item in scan[key] if item.get("message_id") not in dismissed]
        scan["suggestions"]=[item for item in scan["suggestions"] if not item.get("suggested_status") or item.get("suggested_status")!=item.get("current_status")]
        updates=[normalize_legacy_status(json.loads(r["payload"])) for r in conn.execute(
            "SELECT payload,applied_at FROM gmail_events UNION ALL SELECT payload,applied_at FROM gmail_schedule_events ORDER BY applied_at DESC LIMIT 30")]
        return {"enabled":bool(row["enabled"]),"last_checked":row["last_checked"],
                "last_error":row["last_error"],"last_scan":scan,"updates":updates,
                **scan,"interval_seconds":300}

def gmail_set_enabled(path, enabled):
    with connect(path) as conn:
        conn.execute("UPDATE gmail_automation SET enabled=?, last_error=NULL WHERE id=1",(int(enabled),))
    return gmail_automation(path)

def gmail_record_error(path, error):
    with connect(path) as conn:
        conn.execute("UPDATE gmail_automation SET last_checked=?, last_error=? WHERE id=1",
                     (datetime.now(timezone.utc).isoformat(),str(error)[:500]))

def _default_interview_action(row, received_at):
    """Never replace a user-entered action, existing due date, or later manual edit."""
    return (not str(row["next_action"] or "").strip() and not row["follow_up_date"] and
            bool(received_at) and (not row["manual_followup_edit_at"] or
            received_at>row["manual_followup_edit_at"]))

def gmail_apply_scan(path, scan, jobs_before, *, allow_auto):
    """Persist only short evidence and successful transitions; never overwrite a raced edit."""
    from gmail_sync import valid_transition
    timestamp=datetime.now(timezone.utc).isoformat()
    before={j["id"]:j for j in jobs_before}
    pending=[]
    review=list(scan.get("review",[]))
    updates=[]
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        enabled=bool(conn.execute("SELECT enabled FROM gmail_automation WHERE id=1").fetchone()["enabled"])
        dismissed={r["message_id"] for r in conn.execute("SELECT message_id FROM gmail_dismissed")}
        schedule_seen={r["message_id"] for r in conn.execute("SELECT message_id FROM gmail_schedule_events")}
        review=[item for item in review if item.get("message_id") not in dismissed and not (item.get("schedule") and item.get("message_id") in schedule_seen)]
        for item in scan.get("suggestions",[]):
            record=dict(item)
            message_id=record.get("message_id")
            if message_id in dismissed:
                continue
            if not message_id:
                pending.append(record); continue
            schedule=record.get("schedule")
            if schedule:
                if message_id in schedule_seen:
                    continue
                if not (enabled and allow_auto) or not record.get("auto_eligible"):
                    pending.append(record); continue
                job_id=record.get("job_id")
                old=before.get(job_id)
                row=conn.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
                reason=None
                kind=schedule.get("kind")
                schedule_dt=schedule.get("interview_at")
                due=schedule.get("follow_up_date")
                if row is None or not old:
                    reason="Job disappeared during scan."
                elif row["updated_at"] not in (old["updated_at"],timestamp) or row["status"]!=old["status"]:
                    reason="Job changed while Gmail was scanning."
                elif not record.get("received_at"):
                    reason="Email date could not be verified."
                elif row["status"] in ("Offer","Rejected","Withdrawn"):
                    reason="Schedule conflicts with a terminal application status."
                elif kind=="interview" and schedule_dt:
                    if row["interview_at"]==schedule_dt:
                        continue
                    if row["interview_at"]:
                        reason="An interview is already scheduled; confirm changes manually."
                    elif row["manual_interview_edit_at"] and record["received_at"]<=row["manual_interview_edit_at"]:
                        reason="Email predates a manual interview edit."
                    elif datetime.fromisoformat(schedule_dt)<=datetime.now():
                        continue
                elif kind=="assessment" and due:
                    if row["follow_up_date"]==due and row["next_action"]=="Complete assessment":
                        continue
                    if row["follow_up_date"] or row["next_action"]:
                        reason="A follow-up or next action is already set; review the assessment manually."
                    elif row["manual_followup_edit_at"] and record["received_at"]<=row["manual_followup_edit_at"]:
                        reason="Email predates a manual follow-up edit."
                    elif date.fromisoformat(due)<date.today():
                        continue
                else:
                    reason="Could not determine the schedule."
                if reason:
                    review.append({**record,"reason":reason}); continue
                default_action=kind=="interview" and _default_interview_action(row,record["received_at"])
                if kind=="interview":
                    if default_action:
                        conn.execute("UPDATE jobs SET interview_at=?,next_action='Prepare for interview',updated_at=? WHERE id=?",(schedule_dt,timestamp,job_id))
                    else:
                        conn.execute("UPDATE jobs SET interview_at=?,updated_at=? WHERE id=?",(schedule_dt,timestamp,job_id))
                else:
                    conn.execute("UPDATE jobs SET follow_up_date=?,next_action='Complete assessment',updated_at=? WHERE id=?",(due,timestamp,job_id))
                payload={"kind":"schedule","label":"Interview scheduled" if kind=="interview" else "Assessment deadline",
                         "message_id":message_id,"job_id":job_id,"company":row["company"],"title":row["title"],
                         "status":row["status"],"subject":record.get("subject","")[:250],"date":record["received_at"],
                         "received_at":record["received_at"],"evidence":schedule.get("evidence","")[:220],
                         "interview_at":schedule_dt,"follow_up_date":due,"schedule":schedule}
                if default_action:
                    payload["next_action"]="Prepare for interview"
                conn.execute("INSERT INTO gmail_schedule_events(message_id,job_id,payload,applied_at) VALUES(?,?,?,?)",
                             (message_id,job_id,json.dumps(payload),timestamp))
                schedule_seen.add(message_id); updates.append(payload)
                continue
            if conn.execute("SELECT 1 FROM gmail_events WHERE message_id=?",(message_id,)).fetchone():
                continue
            if not (enabled and allow_auto):
                pending.append(record); continue
            if not record.get("auto_eligible") or not record.get("suggested_status"):
                pending.append(record); continue
            job_id=record.get("job_id")
            proposed=record["suggested_status"]
            old=before.get(job_id)
            row=conn.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
            reason=None
            if row is None or not old:
                reason="Job disappeared during scan."
            elif row["updated_at"] not in (old["updated_at"],timestamp) or row["status"]!=old["status"]:
                reason="Job changed while Gmail was scanning."
            elif not record.get("received_at"):
                reason="Email date could not be verified."
            elif row["manual_status_at"] and record["received_at"] <= row["manual_status_at"]:
                reason="Email predates a manual status edit."
            elif not valid_transition(row["status"],proposed):
                reason="Status would conflict or regress."
            else:
                # Even unambiguous older notifications must not override a newer event.
                latest=conn.execute("SELECT payload FROM gmail_events WHERE job_id=? ORDER BY applied_at DESC LIMIT 1",(job_id,)).fetchone()
                if latest:
                    received=json.loads(latest["payload"]).get("received_at")
                    if received and record["received_at"] <= received:
                        reason="Email is older than the last recorded Gmail update."
            if reason:
                review.append({**record,"reason":reason})
                continue
            payload={"message_id":message_id,"job_id":job_id,"company":row["company"],
                     "title":row["title"],"status":proposed,"previous_status":row["status"],
                     "subject":record.get("subject","")[:250],"date":record["received_at"],
                     "received_at":record["received_at"],"evidence":record.get("evidence","")[:220]}
            if proposed=="Interview" and _default_interview_action(row,record["received_at"]):
                conn.execute("UPDATE jobs SET status=?,next_action='Prepare for interview',updated_at=? WHERE id=?",(proposed,timestamp,job_id))
                payload["next_action"]="Prepare for interview"
            else:
                conn.execute("UPDATE jobs SET status=?,updated_at=? WHERE id=?",(proposed,timestamp,job_id))
            conn.execute("INSERT INTO gmail_events(message_id,job_id,payload,applied_at) VALUES(?,?,?,?)",
                         (message_id,job_id,json.dumps(payload),timestamp))
            updates.append(payload)
        result={**scan,"suggestions":pending,"review":review}
        conn.execute("UPDATE gmail_automation SET last_checked=?,last_error=NULL,last_scan=? WHERE id=1",
                     (timestamp,json.dumps(result)))
    return {**result,"updates":updates}

def row_dict(row):
    if row is None:
        return None
    item=dict(row)
    item["analysis"]=json.loads(item["analysis"])
    return item

def list_jobs(path):
    with connect(path) as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM jobs ORDER BY deadline IS NULL, deadline, id DESC")]

def get_job(path, job_id):
    with connect(path) as conn:
        return row_dict(conn.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone())

def find_job_by_url(path, url):
    with connect(path) as conn:
        row=conn.execute("SELECT id, company, title, location, url, deadline, work_term, status, notes FROM jobs WHERE lower(url)=lower(?) ORDER BY id DESC LIMIT 1",(url,)).fetchone()
        return dict(row) if row else None

def create_job(path, job):
    timestamp=datetime.now(timezone.utc).isoformat()
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        from gmail_sync import receipt_duplicate, _requisitions
        req_ids=_requisitions(" ".join(str(job.get(k) or "") for k in ("url","requisition_id","title")))
        existing_jobs=[row_dict(r) for r in conn.execute("SELECT * FROM jobs")]
        existing_req=receipt_duplicate({**job,"requisition_id":" ".join(req_ids)}, existing_jobs if req_ids else [j for j in existing_jobs if j.get("notes","").startswith("Imported from reviewed Gmail")])
        if existing_req:
            raise ValueError(f"Already saved (job #{existing_req['id']}). Edit the original instead.")
        if job["url"]:
            existing=conn.execute("SELECT id FROM jobs WHERE lower(url)=lower(?)",(job["url"],)).fetchone()
        else:
            existing=conn.execute("SELECT id FROM jobs WHERE lower(company)=lower(?) AND lower(title)=lower(?) AND coalesce(deadline,'')=coalesce(?, '')",(job["company"],job["title"],job["deadline"])).fetchone()
        if existing:
            raise ValueError(f"Already saved (job #{existing['id']}). Edit the original instead.")
        cursor=conn.execute("""INSERT INTO jobs (company,title,location,url,deadline,work_term,status,notes,analysis,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",(job["company"],job["title"],job["location"],job["url"],job["deadline"],job["work_term"],job["status"],job["notes"],json.dumps(job["analysis"]),timestamp,timestamp))
        next_action=job.get("next_action","")
        if (job["status"]=="Interview" or job.get("interview_at")) and not str(next_action or "").strip() and not job.get("follow_up_date"):
            next_action="Prepare for interview"
        conn.execute("UPDATE jobs SET interview_at=?,follow_up_date=?,next_action=?,requisition_id=? WHERE id=?",
                     (job.get("interview_at"),job.get("follow_up_date"),next_action,job.get("requisition_id",""),cursor.lastrowid))
        return row_dict(conn.execute("SELECT * FROM jobs WHERE id=?",(cursor.lastrowid,)).fetchone())

def import_gmail_receipt(path, candidate):
    """Create exactly one reviewed receipt; check duplicates atomically."""
    from gmail_sync import receipt_duplicate, receipt_work_term
    timestamp=datetime.now(timezone.utc).isoformat()
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        jobs=[row_dict(r) for r in conn.execute("SELECT * FROM jobs")]
        existing=receipt_duplicate(candidate,jobs)
        if existing:
            raise ValueError(f"Already tracked as job #{existing['id']}.")
        req=candidate.get("requisition_id") or ""
        term,term_source=receipt_work_term(candidate["title"])
        notes="Imported from reviewed Gmail application receipt."
        if term_source=="default":
            notes+=" Work term defaults to 4 months; verify against the posting."
        cursor=conn.execute("""INSERT INTO jobs(company,title,url,requisition_id,work_term,status,created_at,updated_at,notes)
            VALUES(?,?,?,?,?,'Received',?,?,?)""",
            (candidate["company"],candidate["title"],candidate.get("url") or "",req,term,
             timestamp,timestamp,notes))
        return row_dict(conn.execute("SELECT * FROM jobs WHERE id=?",(cursor.lastrowid,)).fetchone())


def update_job(path, job_id, changes):
    allowed={"company","title","location","url","deadline","work_term","status","notes","requisition_id","interview_at","follow_up_date","next_action"}
    updates={k:v for k,v in changes.items() if k in allowed}
    updates["updated_at"]=datetime.now(timezone.utc).isoformat()
    if "status" in updates:
        updates["manual_status_at"]=updates["updated_at"]
    with connect(path) as conn:
        row=conn.execute("SELECT status,interview_at,follow_up_date,next_action,manual_followup_edit_at FROM jobs WHERE id=?",(job_id,)).fetchone()
        if row:
            if "interview_at" in updates and row["interview_at"]!=updates["interview_at"]:
                updates["manual_interview_edit_at"]=updates["updated_at"]
            manual_followup_changed=any(k in updates and row[k]!=updates[k] for k in ("follow_up_date","next_action"))
            if manual_followup_changed:
                updates["manual_followup_edit_at"]=updates["updated_at"]
            interview_change=(updates.get("status")=="Interview" and row["status"]!="Interview" or
                              bool(updates.get("interview_at")) and updates["interview_at"]!=row["interview_at"])
            if (interview_change and not manual_followup_changed and not row["manual_followup_edit_at"]
                and not str(updates.get("next_action",row["next_action"]) or "").strip()
                and not updates.get("follow_up_date",row["follow_up_date"])):
                updates["next_action"]="Prepare for interview"
        conn.execute("UPDATE jobs SET "+", ".join(f"{k}=?" for k in updates)+" WHERE id=?",[*updates.values(),job_id])
        return row_dict(conn.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone())

def delete_job(path, job_id):
    with connect(path) as conn:
        return conn.execute("DELETE FROM jobs WHERE id=?",(job_id,)).rowcount > 0

def stats(path, today=None):
    today=today or date.today()
    jobs=list_jobs(path)
    counts={status:sum(j["status"]==status for j in jobs) for status in STATUSES}
    next_week=(today+timedelta(days=7)).isoformat()
    upcoming=[j for j in jobs if j["deadline"] and today.isoformat() <= j["deadline"] <= next_week and j["status"]=="Saved"]
    overdue=[j for j in jobs if j["deadline"] and j["deadline"]<today.isoformat() and j["status"]=="Saved"]
    return {"total":len(jobs),"counts":counts,"upcoming":upcoming,"overdue":overdue}

def export_csv(path):
    stream=io.StringIO()
    writer=csv.writer(stream)
    fields=["company","title","location","url","deadline","work_term","status","notes","requisition_id","interview_at","follow_up_date","next_action","created_at"]
    writer.writerow(fields)
    # Protect Excel users from formulas in text fields.
    def safe(value):
        s=str(value or "")
        return "'"+s if s.lstrip().startswith(("=","+","-","@","\t","\r")) else s
    for job in list_jobs(path):
        writer.writerow([safe(job.get(key)) for key in fields])
    return "\ufeff"+stream.getvalue()
