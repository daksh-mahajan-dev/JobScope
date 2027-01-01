"""Temporary, one-use handoff between the browser extension and local web app."""
from __future__ import annotations
import secrets
import time
from threading import Lock
from urllib.parse import urlsplit
from url_importer import sanitize_url, company_from_host, URLImportError

class CaptureStore:
    def __init__(self, ttl_seconds=600, limit=30, clock=time.monotonic):
        self.ttl=ttl_seconds; self.limit=limit; self.clock=clock
        self._items={}; self._lock=Lock()
    def _prune(self):
        now=self.clock()
        for token,(expiry,_) in list(self._items.items()):
            if expiry<=now: del self._items[token]
    def put(self,draft):
        with self._lock:
            self._prune()
            while len(self._items)>=self.limit:
                self._items.pop(next(iter(self._items)))
            token=secrets.token_urlsafe(24)
            self._items[token]=(self.clock()+self.ttl,draft)
            return token
    def take(self,token):
        with self._lock:
            self._prune()
            item=self._items.pop(token,None)
            return item[1] if item else None

def build_draft(data):
    url,removed=sanitize_url(data["url"])
    # A capture represents a job description, not an application form.
    p=urlsplit(url)
    if any(part.lower() in ("login","signin","sign-in","apply","application","applications","candidatehome","candidate-home") for part in p.path.split("/")):
        raise URLImportError("Open the job posting itself, not a sign-in or application form.")
    posting=data["posting"].strip()
    if len(posting)<80: raise URLImportError("The captured text is too short. Select the full job description and try again.")
    warnings=["Captured from the visible browser page. Confirm its requirements and any inferred metadata before saving."]
    if removed:warnings.append("Private/referral and tracking query parameters were removed from the saved URL.")
    company=data.get("company","").strip()[:180] or company_from_host(url)
    if company and not data.get("company","").strip():warnings.append("Company name suggested from the site address; verify it.")
    title=data.get("title","").strip()[:180]
    location=data.get("location","").strip()[:180]
    prefix=[]
    for label,value in (("Company",company),("Job Title",title),("Location",location)):
        if value:prefix.append(label+": "+value)
    full="\n".join(prefix)+"\n\n"+posting
    if len(full)>30000:warnings.append("The captured posting was truncated. Review the full page.")
    return {"draft_fields":data.get("draft_fields"),"url":url,"company":company,"title":title,"location":location,"posting":full[:30000],"source":"Browser extension capture","warnings":warnings}
