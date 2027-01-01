import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import create_app
from gmail_sync import _job_search_terms
class GmailAPITests(unittest.TestCase):
    def test_scan_requires_explicit_json(self):
        with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp)/"test.db")) as c:
            self.assertEqual(c.post("/api/gmail/scan",json={}).status_code,422)
    @patch("main.gmail_sync.scan_gmail",return_value={"suggestions":[{"job_id":1,"suggested_status":"Interview"}],"review":[],"scanned":1,"truncated":False})
    def test_scan_never_changes_status(self,scan):
        with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp)/"test.db")) as c:
            c.post("/api/jobs",json={"company":"Example Bank","title":"Intern","status":"Saved"})
            self.assertEqual(c.post("/api/gmail/scan",json={"confirmed":True}).status_code,200)
            self.assertEqual(c.get("/api/jobs").json()[0]["status"],"Saved")
    def test_query_uses_company_req_not_notes(self):
        terms=_job_search_terms([{"company":"Example Bank","title":"Developer","url":"https://example.com/job/R-0000123456","notes":"my private notes"}])
        self.assertIn('"Example Bank"',terms)
        self.assertIn('"R-0000123456"',terms)
        self.assertFalse(any("private" in term for term in terms))
if __name__=="__main__":unittest.main()
