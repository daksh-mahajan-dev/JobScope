import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import create_app
from analyzer import analyze_rules
from url_importer import URLImportError, sanitize_url, public_addresses, extract_html, import_posting, workday_endpoint

DESCRIPTION="""<p>We are hiring a summer co-op developer for 4 months.</p>
<h2>Must-have:</h2><ul><li>Currently enrolled in computer science</li><li>Knowledge of Python and code management tooling.</li></ul>
<h2>Required Documents:</h2><p>Submit your resume and academic transcript in one PDF.</p>"""
JOB={"@context":"https://schema.org","@type":"JobPosting","title":"Developer Intern","hiringOrganization":{"name":"Northstar (fictional)"},
     "jobLocation":{"address":{"addressLocality":"Toronto","addressRegion":"ON"}},"description":DESCRIPTION,"validThrough":"2027-01-18T23:59:00"}
HTML="<html><head><script type='application/ld+json'>"+json.dumps(JOB)+"</script></head><body><p>Page shell</p></body></html>"

class URLTests(unittest.TestCase):
    def test_referral_token_removed(self):
        url,removed=sanitize_url("https://jobs.example.com/dev?id=23&shared_id=secret&utm_campaign=test#view")
        self.assertEqual(url,"https://jobs.example.com/dev?id=23");self.assertTrue(removed)
    def test_reject_local_and_non_http(self):
        for url in ["file:///tmp/data","http://localhost/a","https://user:password@example.com/a","https://example.com:8080/a"]:
            with self.assertRaises(URLImportError):sanitize_url(url)
    def test_private_ip_resolution_blocked(self):
        with patch("socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",80))]):
            with self.assertRaises(URLImportError):public_addresses("example.com",80)
    def test_mixed_dns_blocked(self):
        with patch("socket.getaddrinfo",return_value=[(2,1,6,"",("1.1.1.1",80)),(2,1,6,"",("10.0.0.2",80))]):
            with self.assertRaises(URLImportError):public_addresses("example.com",80)
    def test_structured_job(self):
        result=extract_html(HTML,"https://example.com/job/42")
        self.assertEqual(result["title"],"Developer Intern")
        self.assertEqual(result["company"],"Northstar (fictional)")
        self.assertEqual(result["location"],"Toronto, ON")
        self.assertIn("resume and academic transcript",result["description"])
    @patch("url_importer.fetch_public",return_value=(HTML,"text/html","https://example.com/job/42"))
    def test_import_and_analyze(self,fetch):
        result=import_posting("https://example.com/job/42?shared_id=private")
        self.assertEqual(result["url"],"https://example.com/job/42")
        parsed=analyze_rules(result["posting"],{"months":4})
        self.assertEqual(parsed["company"]["value"],"Northstar (fictional)")
        self.assertEqual(parsed["deadline"]["value"],"2027-01-18")
        self.assertEqual(parsed["work_term"]["value"],{"min":4,"max":4})
        skills={s["name"] for s in parsed["skills"]}
        self.assertIn("Version control",skills);self.assertNotIn("Git",skills)
    def test_multiple_postings_rejected(self):
        html="<script type='application/ld+json'>"+json.dumps([JOB,{**JOB,"title":"Different posting"}])+"</script>"
        with self.assertRaises(URLImportError):extract_html(html,"https://example.com/jobs")
    def test_shell_page_rejected(self):
        with self.assertRaises(URLImportError):extract_html("<h1>Find your next job</h1><p>Please enable JavaScript</p>","https://example.com")
    def test_workday_path(self):
        self.assertEqual(workday_endpoint("https://northstar.wd3.myworkdayjobs.com/en-US/EarlyTalent/job/Toronto/Developer_R123"),("https://northstar.wd3.myworkdayjobs.com/wday/cxs/northstar/EarlyTalent/job/Toronto/Developer_R123","northstar"))
    @patch("url_importer.fetch_public")
    def test_workday_json(self,fetch):
        workday={"jobPostingInfo":{"title":"Software Intern","jobDescription":DESCRIPTION,"location":"Toronto","endDate":"2027-01-18"}}
        fetch.return_value=json.dumps(workday),"application/json","https://northstar.wd3.myworkdayjobs.com/wday/cxs/northstar/EarlyTalent/job/Toronto/Developer_R123"
        result=import_posting("https://northstar.wd3.myworkdayjobs.com/en-US/EarlyTalent/job/Toronto/Developer_R123")
        self.assertEqual(result["title"],"Software Intern");self.assertTrue(result["company_suggested"])
        self.assertEqual(result["source"],"Public Workday job data")
    @patch("url_importer.fetch_public",return_value=(HTML,"text/html","https://example.com/job/42"))
    def test_api_import_saves_url(self,fetch):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite3")) as client:
                imported=client.post("/api/import-url",json={"url":"https://example.com/job/42"}).json()
                r=client.post("/api/jobs",json={"company":imported["company"],"title":imported["title"],"url":imported["url"]})
                self.assertEqual(r.status_code,201)
                self.assertEqual(client.get("/api/jobs").json()[0]["url"],"https://example.com/job/42")
    def test_api_rejects_bad_url(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite3")) as client:
                self.assertEqual(client.post("/api/import-url",json={"url":"http://localhost/job"}).status_code,400)
if __name__=="__main__":unittest.main()
