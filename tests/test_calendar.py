"""Calendar dates and next actions persist without breaking existing job rows."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from main import create_app

class CalendarTests(unittest.TestCase):
    def test_create_patch_and_clear(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite")) as client:
                data={"company":"Example","title":"Developer","status":"Interview","deadline":"2027-01-17","interview_at":"2027-01-03T10:30","follow_up_date":"2027-01-04","next_action":"Send follow-up"}
                response=client.post("/api/jobs",json=data)
                self.assertEqual(response.status_code,201)
                job=response.json()
                self.assertEqual(job["interview_at"],data["interview_at"])
                self.assertEqual(job["follow_up_date"],data["follow_up_date"])
                self.assertEqual(job["next_action"],data["next_action"])
                response=client.patch("/api/jobs/"+str(job["id"]),json={"interview_at":None,"follow_up_date":None,"next_action":""})
                self.assertEqual(response.status_code,200)
                self.assertIsNone(response.json()["interview_at"])
                self.assertIsNone(response.json()["follow_up_date"])
                self.assertEqual(response.json()["status"],"Interview")
                self.assertIn("interview_at",client.get("/api/export").text)
    def test_invalid_local_time(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite")) as client:
                for value in ["2027-02-30T10:00","2027-01-03T26:00","2027-01-03T10:30Z","2027-01-03"]:
                    self.assertEqual(client.post("/api/jobs",json={"company":"Example","title":"Developer","interview_at":value}).status_code,422)
    def test_legacy_database_migration(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"legacy.sqlite"
            with sqlite3.connect(path) as conn:
                conn.execute("""CREATE TABLE jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,company TEXT NOT NULL,title TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',url TEXT NOT NULL DEFAULT '',deadline TEXT,
                work_term TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'Saved',notes TEXT NOT NULL DEFAULT '',
                analysis TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
                conn.execute("INSERT INTO jobs(company,title,status,created_at,updated_at) VALUES('Example','Developer','Applied','2026-12-27','2026-12-27')")
            with TestClient(create_app(path)) as client:
                job=client.get("/api/jobs").json()[0]
                self.assertEqual(job["status"],"Applied")
                self.assertIsNone(job["interview_at"])
                self.assertIsNone(job["follow_up_date"])
                self.assertEqual(job["next_action"],"")
                self.assertEqual(client.patch("/api/jobs/1",json={"follow_up_date":"2027-01-05","next_action":"Check status"}).status_code,200)
                self.assertEqual(client.get("/api/jobs/1").json()["next_action"],"Check status")

if __name__=="__main__": unittest.main()
