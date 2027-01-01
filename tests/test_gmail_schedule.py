import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import MagicMock
import db
from gmail_sync import extract_schedule, scan_gmail
from test_gmail_sync import mock_email

NOW=datetime(2026,12,31,tzinfo=timezone.utc)
RECEIVED="2026-12-30T23:00:00+00:00"
JOB={"id":1,"company":"Example Bank","title":"Software Developer","status":"Interview",
     "url":"https://example.test/jobs/software_R-0000999001"}

class TestScheduleExtraction(unittest.TestCase):
    def parse(self,body,subject="Interview update"):
        return extract_schedule(subject,body,RECEIVED,now=NOW,local_tz=timezone.utc)
    def test_explicit_dates(self):
        result=self.parse("Your interview has been scheduled for January 15, 2027 at 10:30 AM EST.")
        self.assertEqual(result["interview_at"],"2027-01-15T15:30")
        self.assertEqual(result["source_timezone"],"EST")
        result=self.parse("Your interview is confirmed: 2027-01-15T10:30-05:00")
        self.assertEqual(result["interview_at"],"2027-01-15T15:30")
        result=self.parse("Date: January 15, 2027 at 10:30 AM ET.","Interview confirmed")
        self.assertEqual(result["interview_at"],"2027-01-15T15:30")
        result=self.parse("Your interview is confirmed for July 15, 2027 at 10:30 AM ET.")
        self.assertEqual(result["interview_at"],"2027-07-15T14:30")
    def test_no_guessing(self):
        for body in (
            "Your interview has been scheduled for January 15, 2027 at 10:30 AM.",
            "Your interview has been scheduled for January 15 at 10:30 AM EST.",
            "Your interview is scheduled tomorrow at 10:30 AM EST.",
            "Please schedule your interview using this link. January 15, 2027 at 10 AM EST.",
            "Your interview is confirmed for January 15, 2027 at 10 AM EST or 11 AM EST.",
            "Your interview is scheduled for January 15, 2027 at 10 AM PST.",
            "Your interview has been canceled. Interview previously scheduled for January 15, 2027 at 10 AM EST.",
            "Your interview is confirmed for January 10, 2025 at 10 AM EST.",
            "Your interview is confirmed. Submit paperwork January 15, 2027 at 10 AM EST.",
            "Your interview is confirmed for March 14, 2027 at 2:30 AM ET.",
        ):
            with self.subTest(body=body):
                self.assertIsNone(self.parse(body))
    def test_assessment_deadline(self):
        result=self.parse("Please complete your coding assessment by January 18, 2027.","Assessment")
        self.assertEqual(result["follow_up_date"],"2027-01-18")
        self.assertEqual(result["kind"],"assessment")
        self.assertIsNone(self.parse("Please complete your assessment by January 18, 2027 at 10:30 AM.","Assessment"))
    def test_same_status_schedule_scan(self):
        service=MagicMock()
        future=(datetime.now(timezone.utc)+timedelta(days=7)).strftime("%Y-%m-%dT12:00+00:00")
        mock_email(service,[("Interview R-0000999001",f"Your interview is confirmed: {future}")])
        result=scan_gmail([JOB],service=service)
        self.assertEqual(len(result["suggestions"]),1)
        self.assertEqual(result["suggestions"][0]["schedule"]["kind"],"interview")
        self.assertIsNone(result["suggestions"][0]["suggested_status"])
        self.assertTrue(result["suggestions"][0]["auto_eligible"])

class TestSchedulePersistence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"jobs.sqlite3"
        db.init_db(self.path)
        self.job=db.create_job(self.path,{"company":"Example Bank","title":"Software Developer",
          "location":"","url":"https://example.test/jobs/R-0000999001","status":"Interview",
          "deadline":None,"work_term":"","notes":"","analysis":{}})
        self.future=(datetime.now()+timedelta(days=10)).strftime("%Y-%m-%dT12:30")
        self.received=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
    def tearDown(self):
        self.tmp.cleanup()
    def record(self,kind="interview",message_id="x"):
        return {"message_id":message_id,"auto_eligible":True,"job_id":self.job["id"],
          "suggested_status":None,"received_at":self.received,
          "schedule":{"kind":kind,"interview_at":self.future if kind=="interview" else None,
              "follow_up_date":self.future[:10] if kind=="assessment" else None,
              "evidence":"Explicit date", "source_timezone":"EST"}}
    def scan(self,*records):
        return {"suggestions":list(records),"review":[],"scanned":1,"truncated":False}
    def apply(self,*records):
        return db.gmail_apply_scan(self.path,self.scan(*records),db.list_jobs(self.path),allow_auto=True)
    def test_opt_in_and_dedupe(self):
        self.assertFalse(self.apply(self.record())["updates"])
        db.gmail_set_enabled(self.path,True)
        result=self.apply(self.record())
        self.assertEqual(result["updates"][0]["kind"],"schedule")
        self.assertEqual(db.get_job(self.path,self.job["id"])["interview_at"],self.future)
        self.assertEqual(db.get_job(self.path,self.job["id"])["next_action"],"Prepare for interview")
        self.assertFalse(self.apply(self.record())["updates"])
        self.assertEqual(len(db.gmail_automation(self.path)["updates"]),1)
    def test_manual_schedule_protected_and_cleared(self):
        db.gmail_set_enabled(self.path,True)
        other=(datetime.now()+timedelta(days=12)).strftime("%Y-%m-%dT14:00")
        db.update_job(self.path,self.job["id"],{"interview_at":other})
        self.assertTrue(self.apply(self.record())["review"])
        db.update_job(self.path,self.job["id"],{"interview_at":None})
        self.assertTrue(self.apply(self.record())["review"])
        self.assertIsNone(db.get_job(self.path,self.job["id"])["interview_at"])
    def test_assessment_no_overwrite(self):
        db.gmail_set_enabled(self.path,True)
        db.update_job(self.path,self.job["id"],{"next_action":"Prepare résumé"})
        self.assertTrue(self.apply(self.record("assessment"))["review"])
        self.assertEqual(db.get_job(self.path,self.job["id"])["next_action"],"Prepare résumé")
    def test_same_email_status_and_schedule(self):
        # Simulate previously applied, then one email confirms interview and time.
        db.update_job(self.path,self.job["id"],{"status":"Received"})
        self.received=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat()
        db.gmail_set_enabled(self.path,True)
        status={**self.record(),"suggested_status":"Interview"}
        status.pop("schedule")
        result=self.apply(self.record(),status)
        self.assertEqual(len(result["updates"]),2)
        job=db.get_job(self.path,self.job["id"])
        self.assertEqual(job["status"],"Interview")
        self.assertEqual(job["interview_at"],self.future)
        self.assertEqual(len(db.gmail_automation(self.path)["updates"]),2)
    def test_dismissed_message_ignored(self):
        db.gmail_set_enabled(self.path,True)
        db.gmail_dismiss(self.path,"x")
        self.assertFalse(self.apply(self.record())["updates"])

if __name__=="__main__": unittest.main()
