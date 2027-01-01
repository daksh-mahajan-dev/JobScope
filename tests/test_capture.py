import tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from captures import CaptureStore, build_draft
from url_importer import URLImportError
from main import create_app
from analyzer import analyze_rules

BODY="Internship work term: 4 months.\nRequired Documents: Resume and transcript in one PDF.\nApplication Deadline: January 17, 2027.\nMust-have: Python."
DATA={"url":"https://jobs.northstar.example/job/42?shared_id=private","company":"Northstar","title":"Developer Intern","location":"Toronto","posting":BODY}

class CaptureTests(unittest.TestCase):
    def test_draft_prefill_and_sanitization(self):
        draft=build_draft(DATA)
        self.assertEqual(draft["url"],"https://jobs.northstar.example/job/42")
        self.assertEqual(draft["source"],"Browser extension capture")
        parsed=analyze_rules(draft["posting"],{"months":4})
        self.assertEqual(parsed["company"]["value"],"Northstar")
        self.assertEqual(parsed["deadline"]["value"],"2027-01-17")
    def test_reject_application_form(self):
        with self.assertRaises(URLImportError):build_draft({**DATA,"url":"https://jobs.example.com/job/12/apply"})
    def test_one_use(self):
        store=CaptureStore()
        token=store.put({"posting":"example"})
        self.assertEqual(store.take(token),{"posting":"example"})
        self.assertIsNone(store.take(token))
    def test_expiry(self):
        clock=[0.0]
        store=CaptureStore(ttl_seconds=5,clock=lambda:clock[0])
        token=store.put({"posting":"example"})
        clock[0]=6.0
        self.assertIsNone(store.take(token))
    def test_bounded_store(self):
        store=CaptureStore(limit=1)
        first=store.put({"posting":"first"});second=store.put({"posting":"second"})
        self.assertIsNone(store.take(first));self.assertEqual(store.take(second),{"posting":"second"})
    def test_api_handoff_does_not_save_job(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite")) as client:
                response=client.post("/api/extension-captures",json=DATA)
                self.assertEqual(response.status_code,201)
                token=response.json()["token"]
                self.assertEqual(client.get("/api/jobs").json(),[])
                draft=client.get("/api/extension-captures/"+token).json()
                self.assertEqual(draft["title"],"Developer Intern")
                self.assertEqual(client.get("/api/extension-captures/"+token).status_code,404)
                analyzed=client.post("/api/analyze",json={"posting":draft["posting"]}).json()
                response=client.post("/api/jobs",json={"company":draft["company"],"title":draft["title"],"url":draft["url"],"analysis":analyzed})
                self.assertEqual(response.status_code,201)
                self.assertEqual(client.get("/api/jobs").json()[0]["company"],"Northstar")
    def test_popup_draft_fields_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite")) as client:
                fields={"company":"Northstar Inc.","title":"Developer","location":"Toronto","notes":"Follow up Friday","status":"Applied","deadline":"2027-01-17","work_term":"4 months"}
                response=client.post("/api/extension-captures",json={**DATA,"draft_fields":fields})
                self.assertEqual(response.status_code,201)
                token=response.json()["token"]
                draft=client.get("/api/extension-captures/"+token).json()
                self.assertEqual(draft["draft_fields"],fields)
                self.assertEqual(client.get("/api/jobs").json(),[])
                self.assertEqual(client.post("/api/extension-captures",json={**DATA,"draft_fields":{**fields,"status":"invalid"}}).status_code,422)
    def test_lookup_after_save_and_update(self):
        with tempfile.TemporaryDirectory() as temp:
            with TestClient(create_app(Path(temp)/"test.sqlite")) as client:
                url="https://jobs.northstar.example/job/42"
                self.assertIsNone(client.post("/api/extension-lookup",json={"url":url}).json()["job"])
                job=client.post("/api/jobs",json={"company":"Northstar","title":"Developer","url":url,"notes":"Follow up","status":"Applied"}).json()
                found=client.post("/api/extension-lookup",json={"url":url+"?shared_id=secret"}).json()["job"]
                self.assertEqual(found["id"],job["id"])
                self.assertEqual(found["notes"],"Follow up")
                self.assertEqual(found["status"],"Applied")
                self.assertNotIn("analysis",found)
                self.assertEqual(client.patch("/api/jobs/"+str(job["id"]),json={"notes":"Updated"}).status_code,200)
                self.assertEqual(client.post("/api/extension-lookup",json={"url":url}).json()["job"]["notes"],"Updated")
if __name__=="__main__":unittest.main()
