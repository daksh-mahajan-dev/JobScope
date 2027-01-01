import tempfile
import time
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

import db
from main import create_app


class TestAutomation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"jobs.sqlite3"
        db.init_db(self.path)
        self.job=db.create_job(self.path,{
            "company":"Example","title":"Software Developer","location":"","url":"https://example.test/R-1234567",
            "deadline":None,"work_term":"","status":"Applied","notes":"","analysis":{}})
    def tearDown(self):
        self.tmp.cleanup()
    def scan(self, status="Received", **changes):
        return {"suggestions":[{"job_id":self.job["id"],"suggested_status":status,
                                "message_id":"m1","auto_eligible":True,
                                "received_at":(datetime.now(timezone.utc)-timedelta(days=1)).isoformat(),
                                "subject":"Application update","evidence":"Thank you for applying",**changes}],
                "review":[],"scanned":1,"truncated":False}
    def test_disabled_and_enabled_dedupe(self):
        before=db.list_jobs(self.path)
        out=db.gmail_apply_scan(self.path,self.scan(),before,allow_auto=True)
        self.assertEqual(len(out["suggestions"]),1)
        self.assertEqual(db.get_job(self.path,self.job["id"])["status"],"Applied")
        db.gmail_set_enabled(self.path,True)
        out=db.gmail_apply_scan(self.path,self.scan(),before,allow_auto=True)
        self.assertEqual(out["updates"][0]["status"],"Received")
        self.assertEqual(db.get_job(self.path,self.job["id"])["status"],"Received")
        self.assertFalse(db.gmail_apply_scan(self.path,self.scan(),db.list_jobs(self.path),allow_auto=True)["updates"])
        self.assertEqual(len(db.gmail_automation(self.path)["updates"]),1)
    def test_manual_change_and_regression(self):
        db.gmail_set_enabled(self.path,True)
        before=db.list_jobs(self.path)
        db.update_job(self.path,self.job["id"],{"status":"Saved"})
        self.assertFalse(db.gmail_apply_scan(self.path,self.scan(),before,allow_auto=True)["updates"])
        # Not even a new scan may override a manual status edit with an older email.
        self.assertFalse(db.gmail_apply_scan(self.path,self.scan(),db.list_jobs(self.path),allow_auto=True)["updates"])
    def test_no_auto_when_uncertain(self):
        db.gmail_set_enabled(self.path,True)
        result=db.gmail_apply_scan(self.path,self.scan(auto_eligible=False),db.list_jobs(self.path),allow_auto=True)
        self.assertFalse(result["updates"])
        self.assertEqual(len(result["suggestions"]),1)
    def test_interview_default_action_via_scan_api(self):
        db.gmail_set_enabled(self.path,True)
        with patch("gmail_sync.scan_gmail",return_value=self.scan("Interview")):
            client=TestClient(create_app(self.path))
            response=client.post("/api/gmail/scan",json={"confirmed":True})
            self.assertEqual(response.status_code,200)
            job=client.get("/api/jobs").json()[0]
            self.assertEqual(job["status"],"Interview")
            self.assertEqual(job["next_action"],"Prepare for interview")
            self.assertIsNone(job["interview_at"])
            self.assertEqual(response.json()["updates"][0]["next_action"],"Prepare for interview")

    def test_interview_does_not_replace_existing_action(self):
        db.gmail_set_enabled(self.path,True)
        db.update_job(self.path,self.job["id"],{"next_action":"Complete assessment"})
        result=db.gmail_apply_scan(self.path,self.scan("Interview"),db.list_jobs(self.path),allow_auto=True)
        self.assertEqual(result["updates"][0]["status"],"Interview")
        self.assertEqual(db.get_job(self.path,self.job["id"])["next_action"],"Complete assessment")

    def test_interview_respects_cleared_action(self):
        db.gmail_set_enabled(self.path,True)
        db.update_job(self.path,self.job["id"],{"next_action":"Call recruiter"})
        db.update_job(self.path,self.job["id"],{"next_action":""})
        db.gmail_apply_scan(self.path,self.scan("Interview"),db.list_jobs(self.path),allow_auto=True)
        self.assertEqual(db.get_job(self.path,self.job["id"])["next_action"],"")

    def test_interview_preserves_existing_followup_date(self):
        db.gmail_set_enabled(self.path,True)
        followup=(datetime.now()+timedelta(days=5)).date().isoformat()
        db.update_job(self.path,self.job["id"],{"follow_up_date":followup})
        db.gmail_apply_scan(self.path,self.scan("Interview"),db.list_jobs(self.path),allow_auto=True)
        job=db.get_job(self.path,self.job["id"])
        self.assertEqual(job["follow_up_date"],followup)
        self.assertEqual(job["next_action"],"")

    def test_manual_interview_defaults_and_respects_clear(self):
        client=TestClient(create_app(self.path))
        url="/api/jobs/"+str(self.job["id"])
        result=client.patch(url,json={"status":"Interview"}).json()
        self.assertEqual(result["next_action"],"Prepare for interview")
        self.assertEqual(client.patch(url,json={"next_action":""}).json()["next_action"],"")
        future=(datetime.now()+timedelta(days=5)).strftime("%Y-%m-%dT12:30")
        self.assertEqual(client.patch(url,json={"interview_at":future}).json()["next_action"],"")
        other=client.post("/api/jobs",json={"company":"Another","title":"Analyst","status":"Interview"}).json()
        self.assertEqual(other["next_action"],"Prepare for interview")
        other=client.post("/api/jobs",json={"company":"Another","title":"Developer","interview_at":future,"next_action":"Bring portfolio"}).json()
        self.assertEqual(other["next_action"],"Bring portfolio")

    def test_api_and_worker(self):
        with patch("gmail_sync.connection_status", return_value={"connected":True,"configured":True,"dependencies_installed":True}), patch("gmail_sync.scan_gmail",return_value=self.scan()) as scan:
            with TestClient(create_app(self.path)) as client:
                self.assertFalse(client.get("/api/gmail/automation").json()["enabled"])
                self.assertEqual(client.post("/api/gmail/automation",json={"enabled":True}).status_code,422)
                self.assertEqual(client.post("/api/gmail/automation",json={"enabled":True,"confirmed":True}).status_code,200)
                for _ in range(30):
                    state=client.get("/api/gmail/automation").json()
                    if state["updates"]: break
                    time.sleep(.05)
                self.assertEqual(state["updates"][0]["status"],"Received")
                self.assertTrue(scan.called)
                self.assertEqual(client.get("/api/jobs").json()[0]["status"],"Received")
                self.assertEqual(client.post("/api/gmail/automation",json={"enabled":False,"confirmed":True}).status_code,200)
                self.assertFalse(client.get("/api/gmail/automation").json()["enabled"])

if __name__=="__main__":
    unittest.main()
