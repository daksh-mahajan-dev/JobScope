"""JobScope's HTTP API: receives requests, calls functions, returns JSON."""
from __future__ import annotations
from pathlib import Path
import os
import threading
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware
import db
from analyzer import analyze_rules, normalize, field, DATE_RE, date_value
from ai_analyzer import analyze_with_ai
from url_importer import import_posting, sanitize_url, URLImportError
from captures import CaptureStore, build_draft
import gmail_sync

ROOT=Path(__file__).resolve().parent
Status=Literal["Saved","Applied","Received","Interview","Offer","Rejected","Withdrawn"]

class Profile(BaseModel):
    year: int | None=Field(default=None,ge=1,le=6)
    grad_year: int | None=Field(default=None,ge=2020,le=2100)
    months: int | None=Field(default=None,ge=1,le=24)
    known_skills: list[str]=Field(default_factory=list,max_length=80)

class GmailActionRequest(BaseModel):
    confirmed: Literal[True]

class GmailAutomationRequest(GmailActionRequest):
    enabled: bool = Field(strict=True)

class GmailDismissRequest(GmailActionRequest):
    message_id: str = Field(min_length=1,max_length=100,pattern=r"^[a-zA-Z0-9_-]+$")

class GmailImportRequest(GmailActionRequest):
    candidate_ids: list[str] = Field(min_length=1,max_length=50)

class DraftFields(BaseModel):
    company: str=Field(default="",max_length=180)
    title: str=Field(default="",max_length=180)
    location: str=Field(default="",max_length=180)
    deadline: date | None=None
    work_term: str=Field(default="4 months",max_length=100)
    status: Status="Saved"
    notes: str=Field(default="",max_length=5000)

class CaptureRequest(BaseModel):
    url: str=Field(min_length=8,max_length=3000)
    posting: str=Field(min_length=80,max_length=30000)
    title: str=Field(default="",max_length=180)
    company: str=Field(default="",max_length=180)
    location: str=Field(default="",max_length=180)
    source: str=Field(default="",max_length=100)
    draft_fields: DraftFields | None=None

class ImportRequest(BaseModel):
    url: str=Field(min_length=8,max_length=2000)

class AnalyzeRequest(BaseModel):
    posting: str=Field(min_length=20,max_length=30000)
    use_ai: bool=False
    profile: Profile=Field(default_factory=Profile)

def clean_url(value):
    if value:
        parsed=urlsplit(value)
        if parsed.scheme not in ("http","https") or not parsed.netloc:
            raise ValueError("Use an http:// or https:// URL.")
    return value

def local_interview(value):
    if value is None or value=="":
        return None
    try:
        if len(value)!=16 or value[10]!="T":
            raise ValueError()
        return datetime.strptime(value,"%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M")
    except (ValueError,TypeError):
        raise ValueError("Interview time must be a local date and time (YYYY-MM-DDTHH:MM).")

class JobCreate(BaseModel):
    company:str=Field(min_length=1,max_length=180)
    title:str=Field(min_length=1,max_length=180)
    location:str=Field(default="",max_length=180)
    url:str=Field(default="",max_length=2000)
    deadline:date | None=None
    work_term:str=Field(default="4 months",max_length=100)
    status:Status="Saved"
    notes:str=Field(default="",max_length=5000)
    analysis:dict[str,Any]=Field(default_factory=dict)
    requisition_id:str=Field(default="",max_length=100)
    interview_at:str|None=Field(default=None,max_length=16)
    follow_up_date:date|None=None
    next_action:str=Field(default="",max_length=500)
    @field_validator("interview_at")
    @classmethod
    def valid_interview_at(cls,value): return local_interview(value)
    @field_validator("company","title")
    @classmethod
    def nonblank(cls,value):
        if not value.strip(): raise ValueError("Cannot be blank")
        return value.strip()
    @field_validator("url")
    @classmethod
    def valid_url(cls,value): return clean_url(value.strip())

class JobPatch(BaseModel):
    requisition_id:str|None=Field(default=None,max_length=100)
    company:str | None=Field(default=None,min_length=1,max_length=180)
    title:str | None=Field(default=None,min_length=1,max_length=180)
    location:str | None=Field(default=None,max_length=180)
    url:str | None=Field(default=None,max_length=2000)
    deadline:date | None=None
    work_term:str | None=Field(default=None,max_length=100)
    status:Status | None=None
    notes:str | None=Field(default=None,max_length=5000)
    interview_at:str|None=Field(default=None,max_length=16)
    follow_up_date:date|None=None
    next_action:str|None=Field(default=None,max_length=500)
    @field_validator("interview_at")
    @classmethod
    def valid_interview_at(cls,value): return local_interview(value)
    @field_validator("company","title")
    @classmethod
    def nonblank(cls,value):
        if value is not None and not value.strip(): raise ValueError("Cannot be blank")
        return value.strip() if value else value
    @field_validator("url")
    @classmethod
    def valid_url(cls,value): return clean_url(value.strip()) if value is not None else None

def create_app(database: Path | None=None):
    path=database or Path(os.environ.get("JOBSCOPE_DB",str(ROOT/"data"/"jobscope.sqlite3")))
    db.init_db(path)
    capture_store=CaptureStore()
    receipt_lock=threading.Lock()
    receipt_cache={}

    stop=threading.Event()
    wake=threading.Event()
    scan_lock=threading.Lock()

    def run_gmail_scan(*, automatic=False):
        with scan_lock:
            enabled=db.gmail_automation(path)["enabled"]
            if automatic and not enabled:
                return None
            jobs=db.list_jobs(path)
            try:
                scan=gmail_sync.scan_gmail(jobs,path.parent,days=30,max_messages=50,exclude_message_ids=db.gmail_dismissed_ids(path))
                result=db.gmail_apply_scan(path,scan,jobs,allow_auto=enabled and not stop.is_set())
                return {**result,"automation":db.gmail_automation(path)}
            except gmail_sync.GmailSyncError as exc:
                db.gmail_record_error(path,str(exc))
                raise

    def poll_gmail():
        # Start immediately on server restart only if previously enabled;
        # future scans stop when server stops or automation is disabled.
        while not stop.is_set():
            if db.gmail_automation(path)["enabled"]:
                try:
                    run_gmail_scan(automatic=True)
                except gmail_sync.GmailSyncError:
                    pass
                except Exception:
                    db.gmail_record_error(path,"Gmail background check could not finish.")
            wake.wait(300)
            wake.clear()

    @asynccontextmanager
    async def lifespan(_):
        stop.clear()
        wake.clear()
        worker=threading.Thread(target=poll_gmail,name="jobscope-gmail",daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            wake.set()
            worker.join(timeout=0.5)

    app=FastAPI(title="JobScope",description="Evidence-based job preflight and co-op tracker",version="1.13.0",lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])
    app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")

    @app.get("/",include_in_schema=False)
    def home(): return FileResponse(ROOT/"static"/"index.html")

    @app.get("/api/gmail/status")
    def gmail_status():
        return gmail_sync.connection_status(path.parent)

    @app.post("/api/gmail/scan")
    def gmail_scan(request: GmailActionRequest):
        try:
            return run_gmail_scan()
        except gmail_sync.GmailSyncError as exc:
            raise HTTPException(400,str(exc)) from exc

    @app.post("/api/gmail/discover")
    def gmail_discover(request: GmailActionRequest):
        try:
            # Serialize read-only Gmail operations and never create jobs here.
            with scan_lock:
                result=gmail_sync.discover_receipts(db.list_jobs(path),path.parent,exclude_message_ids=db.gmail_dismissed_ids(path))
            with receipt_lock:
                receipt_cache.clear()
                candidates=[]
                dismissed=db.gmail_dismissed_ids(path)
                for candidate in result["candidates"]:
                    if candidate.get("message_id") in dismissed: continue
                    token=secrets.token_urlsafe(24)
                    receipt_cache[token]=(time.monotonic()+900,candidate)
                    candidates.append({**candidate,"candidate_id":token})
                return {**result,"candidates":candidates}
        except gmail_sync.GmailSyncError as exc:
            raise HTTPException(400,str(exc)) from exc

    @app.post("/api/gmail/import")
    def gmail_import(request: GmailImportRequest):
        imported=[]; skipped=[]
        with receipt_lock:
            for token in dict.fromkeys(request.candidate_ids):
                cached=receipt_cache.pop(token,None)
                if not cached or cached[0] < time.monotonic():
                    skipped.append({"candidate_id":token,"reason":"Candidate expired or already processed. Discover again."})
                    continue
                if cached[1].get("message_id") in db.gmail_dismissed_ids(path):
                    skipped.append({"candidate_id":token,"reason":"Previously dismissed email."})
                    continue
                try:
                    imported.append(db.import_gmail_receipt(path,cached[1]))
                except ValueError as exc:
                    skipped.append({"candidate_id":token,"reason":str(exc)})
        return {"imported":imported,"skipped":skipped}

    @app.post("/api/gmail/dismiss")
    def dismiss_gmail(request: GmailDismissRequest):
        return db.gmail_dismiss(path,request.message_id)

    @app.get("/api/gmail/automation")
    def gmail_automation():
        return db.gmail_automation(path)

    @app.post("/api/gmail/automation")
    def gmail_automation_update(request: GmailAutomationRequest):
        if request.enabled:
            status=gmail_sync.connection_status(path.parent)
            if not status["connected"] or not status["dependencies_installed"]:
                raise HTTPException(400,"Connect Gmail and install its optional libraries before enabling automatic checks.")
        state=db.gmail_set_enabled(path,request.enabled)
        if request.enabled:
            wake.set()
        return state

    @app.post("/api/gmail/disconnect")
    def gmail_disconnect(request: GmailActionRequest):
        try:
            db.gmail_set_enabled(path,False)
            gmail_sync.disconnect(path.parent)
            with receipt_lock: receipt_cache.clear()
            return {"disconnected":True}
        except gmail_sync.GmailSyncError as exc:
            raise HTTPException(400,str(exc)) from exc

    @app.get("/api/config")
    def config(): return {"ai_available":bool(os.environ.get("OPENAI_API_KEY","").strip())}

    @app.post("/api/extension-captures",status_code=201)
    def create_capture(request: CaptureRequest):
        try: draft=build_draft(request.model_dump(mode="json"))
        except URLImportError as exc: raise HTTPException(400,str(exc)) from exc
        return {"token":capture_store.put(draft)}

    @app.get("/api/extension-captures/{token}")
    def read_capture(token: str):
        draft=capture_store.take(token)
        if draft is None: raise HTTPException(404,"Capture expired or was already opened. Click the extension again.")
        return draft

    @app.post("/api/extension-lookup")
    def extension_lookup(request: ImportRequest):
        try: url,_=sanitize_url(request.url)
        except URLImportError as exc: raise HTTPException(400,str(exc)) from exc
        return {"job":db.find_job_by_url(path,url)}

    @app.post("/api/import-url")
    def from_url(request: ImportRequest):
        try: return import_posting(request.url)
        except URLImportError as exc: raise HTTPException(400,str(exc)) from exc

    @app.post("/api/analyze")
    def analyze(request: AnalyzeRequest):
        result=analyze_rules(request.posting,request.profile.model_dump())
        if request.use_ai:
            try:
                findings,dropped=analyze_with_ai(request.posting)
                result["mode"]="ai+rules"
                result["ai_findings"]=findings
                # AI can fill missing labels only if the value occurs in its verified quote.
                for finding in findings:
                    category=finding["category"]
                    if category in ("company","title","location") and not result[category]["value"] and normalize(finding["value"]) in normalize(finding["evidence"]):
                        result[category]=field(finding["value"][:180],finding["evidence"])
                    if category=="deadline" and result["deadline"]["value"] is None:
                        dates=[date_value(m.group()) for m in DATE_RE.finditer(finding["evidence"])]
                        if len(dates)==1 and dates[0]:
                            result["deadline"]=field(dates[0],finding["evidence"])
                            result["warnings"].append("Deadline suggested by AI from a quoted date; confirm it is the actual cutoff.")
                if dropped: result["warnings"].append(f"Discarded {dropped} AI finding(s) without exact source evidence.")
            except RuntimeError as exc:
                result["warnings"].append(str(exc))
                result["mode"]="rules (AI unavailable)"
        return result

    @app.get("/api/jobs")
    def list_jobs(): return db.list_jobs(path)

    @app.post("/api/jobs",status_code=201)
    def add_job(job: JobCreate):
        try:
            return db.create_job(path,job.model_dump(mode="json"))
        except ValueError as exc: raise HTTPException(409,str(exc)) from exc

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: int):
        item=db.get_job(path,job_id)
        if item is None: raise HTTPException(404,"Job not found")
        return item

    @app.patch("/api/jobs/{job_id}")
    def update_job(job_id: int, job: JobPatch):
        changes=job.model_dump(mode="json",exclude_unset=True)
        if any(v is None and k not in ("deadline","interview_at","follow_up_date") for k,v in changes.items()):
            raise HTTPException(422,"Dates can be cleared with null; use an empty string for optional text.")
        item=db.update_job(path,job_id,changes)
        if item is None: raise HTTPException(404,"Job not found")
        return item

    @app.delete("/api/jobs/{job_id}",status_code=204)
    def remove_job(job_id: int):
        if not db.delete_job(path,job_id): raise HTTPException(404,"Job not found")
        return Response(status_code=204)

    @app.get("/api/stats")
    def stats(): return db.stats(path)

    @app.get("/api/export")
    def export(): return Response(db.export_csv(path),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=jobscope.csv"})

    return app

app=create_app()

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8000)
