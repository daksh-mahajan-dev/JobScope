import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

import db
import gmail_sync
from main import create_app
from test_gmail_sync import mock_email
from unittest.mock import MagicMock

BMO_SUBJECT="We’ve Received Your Application for Application Developer, Summer 2027 (Co-op/Internship) - 4 Months - R279999902"
BMO_FROM="BMO HR <hr.notifications@bmo.com>"
RBC_FROM="RBC <rbc@myworkday.com>"
RBC_BODY="We have received your application for the 2027 Business Systems Analyst (4-16 months) role (Req ID R-0000999002 )"

class TestDiscovery(unittest.TestCase):
    def test_actual_subject_and_body_shapes(self):
        bmo=gmail_sync.extract_receipt(BMO_SUBJECT,BMO_FROM,"Thank you for your interest in BMO. We have received your application.")
        self.assertEqual(bmo["company"],"BMO")
        self.assertEqual(bmo["requisition_id"],"R279999902")
        self.assertEqual((bmo["work_term"],bmo["work_term_source"]),("4 months","receipt title"))
        self.assertEqual(bmo["title"],"Application Developer, Summer 2027 (Co-op/Internship) - 4 Months")
        rbc=gmail_sync.extract_receipt("Thank You For Applying!",RBC_FROM,RBC_BODY)
        self.assertEqual(rbc["company"],"RBC")
        self.assertEqual(rbc["requisition_id"],"R-0000999002")
        self.assertEqual((rbc["work_term"],rbc["work_term_source"]),("4-16 months","receipt title"))
        self.assertEqual(rbc["title"],"2027 Business Systems Analyst (4-16 months)")
        self.assertEqual(rbc["url"],"")
    def test_work_term_fallback_distinguished_from_receipt(self):
        candidate=gmail_sync.extract_receipt("We've received your application for Software Developer - R279999901",BMO_FROM,"")
        self.assertEqual((candidate["work_term"],candidate["work_term_source"]),("4 months","default"))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"db.sqlite3"
            db.init_db(path)
            job=db.import_gmail_receipt(path,candidate)
            self.assertEqual(job["work_term"],"4 months")
            self.assertIn("defaults to 4 months",job["notes"])

    def test_non_employment_and_forward_rejected(self):
        self.assertIsNone(gmail_sync.extract_receipt("We've received your application for a credit card",BMO_FROM,""))
        self.assertIsNone(gmail_sync.extract_receipt("Thank you for applying to Student Hackathon", "Hackathon <student@gmail.com>",""))
        self.assertIsNone(gmail_sync.extract_receipt("Fwd: "+BMO_SUBJECT,BMO_FROM,""))
        self.assertIsNone(gmail_sync.extract_receipt(BMO_SUBJECT,"BMO HR <person@gmail.com>",""))
    def test_url_preservation_no_tracking(self):
        safe="https://rbc.wd3.myworkdayjobs.com/job/example_R-0000999002"
        candidate=gmail_sync.extract_receipt("Application confirmation",RBC_FROM,RBC_BODY+" "+safe)
        self.assertEqual(candidate["url"],safe)
        candidate=gmail_sync.extract_receipt("Application confirmation",RBC_FROM,RBC_BODY+" "+safe+"?shared_id=private")
        self.assertEqual(candidate["url"],"")
    def test_duplicate_by_existing_id_or_url(self):
        bmo=gmail_sync.extract_receipt(BMO_SUBJECT,BMO_FROM,"")
        self.assertIsNotNone(gmail_sync.receipt_duplicate(bmo,[{"id":1,"company":"BMO","title":"Different title","url":"https://bmo.wd3.myworkdayjobs.com/job/R279999902-1"}]))
    def test_bounded_gmail_read(self):
        service=MagicMock()
        messages=mock_email(service,[(BMO_SUBJECT,"Thank you for your interest in BMO.")])
        original=messages.get.side_effect
        def get(**kwargs):
            response=original(**kwargs)
            response.execute.return_value["payload"]["headers"][1]["value"]=BMO_FROM
            return response
        messages.get.side_effect=get
        result=gmail_sync.discover_receipts([],service=service,days=999,max_messages=999)
        self.assertEqual(len(result["candidates"]),1)
        self.assertEqual(messages.list.call_args.kwargs["maxResults"],50)
        self.assertIn("newer_than:90d",messages.list.call_args.kwargs["q"])
        messages.send.assert_not_called()
        messages.modify.assert_not_called()
    def test_reviewed_import_api_and_replay(self):
        candidate={**gmail_sync.extract_receipt(BMO_SUBJECT,BMO_FROM,""),"message_id":"m"}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"db.sqlite3"
            with patch("gmail_sync.discover_receipts",return_value={"candidates":[candidate],"scanned":1,"truncated":False}):
                with TestClient(create_app(path)) as client:
                    self.assertEqual(client.post("/api/gmail/discover",json={}).status_code,422)
                    result=client.post("/api/gmail/discover",json={"confirmed":True}).json()
                    self.assertFalse(client.get("/api/jobs").json())
                    candidate_id=result["candidates"][0]["candidate_id"]
                    self.assertEqual(client.post("/api/gmail/import",json={"candidate_ids":[candidate_id]}).status_code,422)
                    unknown=client.post("/api/gmail/import",json={"confirmed":True,"candidate_ids":["invented"]}).json()
                    self.assertFalse(unknown["imported"])
                    out=client.post("/api/gmail/import",json={"confirmed":True,"candidate_ids":[candidate_id]}).json()
                    job=out["imported"][0]
                    self.assertEqual(job["status"],"Received")
                    self.assertEqual(job["requisition_id"],"R279999902")
                    self.assertEqual(job["work_term"],"4 months")
                    self.assertFalse(client.post("/api/gmail/import",json={"confirmed":True,"candidate_ids":[candidate_id]}).json()["imported"])
                    self.assertEqual(len(client.get("/api/jobs").json()),1)
                    # Later manually saving another posting carrying the same ID cannot duplicate it.
                    response=client.post("/api/jobs",json={"company":"BMO","title":"Different title","url":"https://bmo.wd3.myworkdayjobs.com/job/R279999902"})
                    self.assertEqual(response.status_code,409)
                    self.assertEqual(client.patch("/api/jobs/"+str(job["id"]),json={"requisition_id":"R279999903","next_action":"Follow up"}).status_code,200)

if __name__=="__main__":
    unittest.main()
