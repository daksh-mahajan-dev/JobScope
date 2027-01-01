import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from main import create_app

class DefaultsTests(unittest.TestCase):
    def test_new_jobs_get_four_month_default_and_explicit_terms_win(self):
        with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp)/"jobs.sqlite")) as client:
            for title,extra,expected in [
                ("Developer",{},"4 months"),
                ("Analyst",{"work_term":"8 months"},"8 months"),
                ("Researcher",{"work_term":""},"")]:
                response=client.post("/api/jobs",json={"company":"Example","title":title,**extra})
                self.assertEqual(response.status_code,201)
                self.assertEqual(response.json()["work_term"],expected)
            analysis=client.post("/api/analyze",json={"posting":"Join our company and work on software projects with other developers."}).json()
            self.assertIsNone(analysis["work_term"]["value"])

if __name__=="__main__": unittest.main()
