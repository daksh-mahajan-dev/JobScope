"""Run: python -m unittest discover -s tests -v"""
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import db
from analyzer import analyze_rules, evidence_is_real
from main import create_app

POSTING="""Company: Northstar Analytics (fictional)
Job Title: Summer Software Developer Intern
Location: Toronto
Duration: 4–8 months
Application Deadline: January 18, 2027
Applications close at 11:59 PM on the day prior to the deadline.
Must-have:
Currently enrolled at a Canadian post-secondary institution studying computer science.
Knowledge of Python, SQL, Git and unit testing.
Strong skills in Excel and PowerPoint.
Nice-to-have:
Familiarity with Agile development and UML.
Required Documents:
Submit your resume and academic transcript in one PDF document.
A cover letter is optional."""
PROFILE={"year":1,"grad_year":2031,"months":4,"known_skills":["Python"]}
class AnalyzerTests(unittest.TestCase):
    def setUp(self): self.result=analyze_rules(POSTING,PROFILE)
    def test_company_and_title(self):
        self.assertEqual(self.result["company"]["value"],"Northstar Analytics (fictional)")
        self.assertEqual(self.result["title"]["value"],"Summer Software Developer Intern")
    def test_cutoff_previous_day(self):
        self.assertEqual(self.result["deadline"]["value"],"2027-01-17")
    def test_conflicting_deadlines(self):
        result=analyze_rules("Application Deadline: 2027-02-01\nApply by January 29, 2027.")
        self.assertEqual(result["deadline"]["value"],"2027-01-29")
        self.assertTrue(any("Multiple" in w for w in result["warnings"]))
    def test_missing_deadline_unknown(self):
        self.assertIsNone(analyze_rules("Application Deadline: January 17")["deadline"]["value"])
    def test_work_term(self):
        self.assertEqual(self.result["work_term"]["value"],{"min":4,"max":8})
        self.assertEqual(self.result["eligibility"][0]["status"],"matches")
    def test_work_term_mismatch(self):
        self.assertEqual(analyze_rules("Duration: 12–16 months",PROFILE)["eligibility"][0]["status"],"possible mismatch")
    def test_unrelated_months_not_duration(self):
        self.assertIsNone(analyze_rules("Experience using Python for 6 months.")["work_term"]["value"])
    def test_document_combination(self):
        docs={d["name"]:d["level"] for d in self.result["documents"]}
        self.assertEqual(docs["Combined PDF"],"required")
        self.assertEqual(docs["Academic transcript"],"required")
        self.assertEqual(docs["Cover letter"],"optional")
    def test_required_and_preferred_skills(self):
        skills={s["name"]:s for s in self.result["skills"]}
        self.assertEqual(skills["Python"]["level"],"required")
        self.assertEqual(skills["UML"]["level"],"preferred")
        self.assertEqual(skills["Python"]["profile_match"],"listed")
        self.assertEqual(skills["SQL"]["profile_match"],"not listed")
    def test_year_mismatch(self):
        checks=analyze_rules("Applicants must be third-year students.",PROFILE)["eligibility"]
        self.assertTrue(any(c["label"]=="Year of study" and c["status"]=="possible mismatch" for c in checks))
    def test_graduation_mismatch(self):
        checks=analyze_rules("Expected graduation between 2027 and 2029.",PROFILE)["eligibility"]
        self.assertTrue(any(c["label"]=="Graduation window" and c["status"]=="possible mismatch" for c in checks))
    def test_quote_validation(self):
        self.assertTrue(evidence_is_real("Knowledge of Python, SQL, Git and unit testing.",POSTING))
        self.assertFalse(evidence_is_real("10 years required",POSTING))
    def test_no_claim_of_final_eligibility(self):
        self.assertEqual(self.result["eligibility"][-1]["status"],"review")
    def test_two_line_metadata(self):
        r=analyze_rules("Company:\nExample Co\nApplication Deadline:\n2027-03-01")
        self.assertEqual(r["company"]["value"],"Example Co")
        self.assertEqual(r["deadline"]["value"],"2027-03-01")

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"test.sqlite3"
        self.client=TestClient(create_app(self.path))
        self.job={"company":"Northstar","title":"Developer","deadline":"2027-01-17","work_term":"4 months","status":"Saved","analysis":{"documents":[{"name":"Résumé / CV","level":"required","evidence":"Submit resume"}]}}
    def tearDown(self):
        self.client.close();self.temp.cleanup()
    def save(self):
        response=self.client.post("/api/jobs",json=self.job)
        self.assertEqual(response.status_code,201)
        return response.json()
    def test_home_and_config(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.assertIn("ai_available",self.client.get("/api/config").json())
    def test_analyze_endpoint(self):
        r=self.client.post("/api/analyze",json={"posting":POSTING,"profile":PROFILE})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["mode"],"rules")
    def test_invalid_posting(self):
        self.assertEqual(self.client.post("/api/analyze",json={"posting":"short"}).status_code,422)
    @patch.dict(os.environ,{"OPENAI_API_KEY":""})
    def test_ai_key_missing_falls_back(self):
        r=self.client.post("/api/analyze",json={"posting":POSTING,"use_ai":True}).json()
        self.assertEqual(r["mode"],"rules (AI unavailable)")
    @patch("main.analyze_with_ai",return_value=([{"category":"company","value":"Northstar","evidence":"Northstar Developer"}],1))
    def test_ai_suggestions_mocked(self,mock):
        r=self.client.post("/api/analyze",json={"posting":"Northstar Developer\nInternship duration: 4 months.","use_ai":True}).json()
        self.assertEqual(r["mode"],"ai+rules")
        self.assertEqual(r["company"]["value"],"Northstar")
        self.assertTrue(any("Discarded" in w for w in r["warnings"]))
    def test_create_read_persistence(self):
        saved=self.save()
        rebuilt=TestClient(create_app(self.path))
        self.assertEqual(rebuilt.get("/api/jobs").json()[0]["id"],saved["id"])
        self.assertEqual(rebuilt.get("/api/jobs/"+str(saved["id"])).json()["analysis"],self.job["analysis"])
        rebuilt.close()
    def test_duplicate(self):
        self.save()
        self.assertEqual(self.client.post("/api/jobs",json=self.job).status_code,409)
    def test_status_update(self):
        job=self.save()
        res=self.client.patch("/api/jobs/"+str(job["id"]),json={"status":"Interview"})
        self.assertEqual(res.json()["status"],"Interview")
        self.assertEqual(self.client.get("/api/stats").json()["counts"]["Interview"],1)
    def test_invalid_status(self):
        job=self.save()
        self.assertEqual(self.client.patch("/api/jobs/"+str(job["id"]),json={"status":"Unknown"}).status_code,422)
    def test_clear_deadline(self):
        job=self.save()
        r=self.client.patch("/api/jobs/"+str(job["id"]),json={"deadline":None})
        self.assertIsNone(r.json()["deadline"])
    def test_delete_and_404(self):
        job=self.save()
        self.assertEqual(self.client.delete("/api/jobs/"+str(job["id"])).status_code,204)
        self.assertEqual(self.client.get("/api/jobs/"+str(job["id"])).status_code,404)
        self.assertEqual(self.client.get("/api/jobs").json(),[])
    def test_invalid_url_and_blank_company(self):
        self.assertEqual(self.client.post("/api/jobs",json={**self.job,"url":"javascript:alert(1)"}).status_code,422)
        self.assertEqual(self.client.post("/api/jobs",json={**self.job,"company":"  "}).status_code,422)
    def test_deadline_dashboard(self):
        self.save()
        summary=db.stats(self.path,date(2027,1,12))
        self.assertEqual(len(summary["upcoming"]),1)
        self.assertEqual(len(summary["overdue"]),0)
        self.assertEqual(len(db.stats(self.path,date(2027,1,18))["overdue"]),1)
    def test_export_and_formula_protection(self):
        self.job["notes"]="=1+1"
        self.save()
        r=self.client.get("/api/export")
        self.assertEqual(r.status_code,200)
        self.assertIn("attachment",r.headers["content-disposition"])
        self.assertIn("'=1+1",r.text)
if __name__=="__main__":unittest.main()
