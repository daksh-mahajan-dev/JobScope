import json
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from main import create_app
import db

class StatusMigrationTest(unittest.TestCase):
    def test_legacy_review_status_migrates_and_history_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"jobs.sqlite3"
            db.init_db(path)
            with db.connect(path) as conn:
                conn.execute("INSERT INTO jobs(company,title,status,notes,created_at,updated_at) VALUES(?,?,?,?,?,?)",("Example","Developer","Under review","keep this","2026-12-30","2026-12-30"))
                event={"message_id":"mail1","status":"Under review","previous_status":"Received","evidence":"Your application is under review."}
                conn.execute("INSERT INTO gmail_events(message_id,job_id,payload,applied_at) VALUES(?,?,?,?)",("mail1",1,json.dumps(event),"2026-12-30"))
            with TestClient(create_app(path)) as client:
                row=client.get("/api/jobs/1").json()
                self.assertEqual(row["status"],"Received")
                self.assertEqual(row["notes"],"keep this")
                self.assertNotIn("Under review",client.get("/api/stats").json()["counts"])
                history=client.get("/api/gmail/automation").json()["updates"][0]
                self.assertEqual(history["status"],"Received")
                self.assertEqual(history["evidence"],"Your application is under review.")
                self.assertEqual(client.post("/api/jobs",json={"company":"Example","title":"Other","status":"Under review"}).status_code,422)
if __name__=="__main__":unittest.main()
