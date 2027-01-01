import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import create_app
import db

def notification(message_id="mail1"):
    return {"message_id":message_id,"job_id":1,"current_status":"Applied","suggested_status":"Received",
            "kind":"Application received","company":"Example","title":"Developer","subject":"Application receipt",
            "received_at":"2026-12-30T20:30:00+00:00","evidence":"We received your application.",
            "auto_eligible":True}

class DismissTests(unittest.TestCase):
    def test_dismiss_persists_after_restart_and_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"jobs.sqlite"
            scan={"suggestions":[notification()],"review":[notification(),"not-a-record"] ,"scanned":1,"truncated":False}
            scan["review"]=[notification(),notification("mail2")]
            with patch("main.gmail_sync.scan_gmail",return_value=scan) as scanner:
                with TestClient(create_app(path)) as client:
                    client.post("/api/jobs",json={"company":"Example","title":"Developer","status":"Applied"})
                    client.post("/api/gmail/scan",json={"confirmed":True})
                    response=client.post("/api/gmail/dismiss",json={"confirmed":True,"message_id":"mail1"})
                    self.assertEqual(response.status_code,200)
                    state=client.get("/api/gmail/automation").json()
                    self.assertEqual(state["suggestions"],[])
                    self.assertEqual([x["message_id"] for x in state["review"]],["mail2"])
                with TestClient(create_app(path)) as client:
                    self.assertEqual(client.get("/api/gmail/automation").json()["suggestions"],[])
                    client.post("/api/gmail/scan",json={"confirmed":True})
                    self.assertEqual(scanner.call_args.kwargs["exclude_message_ids"],{"mail1"})
                    state=client.get("/api/gmail/automation").json()
                    self.assertEqual(state["suggestions"],[])
                    self.assertEqual([x["message_id"] for x in state["review"]],["mail2"])
                db.gmail_set_enabled(path,True)
                result=db.gmail_apply_scan(path,scan,db.list_jobs(path),allow_auto=True)
                self.assertEqual(result["updates"],[])
                self.assertEqual(db.list_jobs(path)[0]["status"],"Applied")
    def test_invalid_dismiss_request(self):
        with tempfile.TemporaryDirectory() as temp, TestClient(create_app(Path(temp)/"test.db")) as client:
            self.assertEqual(client.post("/api/gmail/dismiss",json={"message_id":"mail1"}).status_code,422)
            self.assertEqual(client.post("/api/gmail/dismiss",json={"confirmed":True,"message_id":"bad id"}).status_code,422)

if __name__=="__main__":unittest.main()
