import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from gmail_sync import classify_email, connection_status, disconnect, match_job, scan_gmail, _sender_matches_job

JOB = {"id": 1, "company": "Example Bank", "title": "Software Developer", "status": "Saved",
       "url": "https://example.test/jobs/software_R-0000999001"}
OTHER = {"id": 2, "company": "Example Bank", "title": "Data Analyst", "status": "Applied",
         "url": "https://example.test/jobs/data_R-0000999002"}


def mock_email(service, records):
    messages = service.users().messages()
    messages.list.return_value.execute.return_value = {"messages": [{"id": str(i)} for i in range(len(records))]}
    def get(**kwargs):
        subject, body = records[int(kwargs["id"])]
        response = MagicMock()
        response.execute.return_value = {
            "id": kwargs["id"], "internalDate": "1760000000000",
            "payload": {"mimeType": "text/plain", "headers": [
                {"name": "Subject", "value": subject},
                {"name": "From", "value": "Example Bank <careers@example.test>"}],
                "body": {"data": base64.urlsafe_b64encode(body.encode()).decode()}}}
        return response
    messages.get.side_effect = get
    return messages


class TestGmailSync(unittest.TestCase):
    def test_statuses(self):
        cases = [
            ("Application confirmation", "Thank you for applying. If selected, please schedule an interview.", "Received"),
            ("Interview invitation", "We would like to invite you to an interview.", "Interview"),
            ("Update", "We have decided to pursue other candidates.", "Rejected"),
            ("Your job offer", "We are pleased to offer you a position.", "Offer"),
            ("Application confirmation", "Your application is currently under review.", "Received"),
            ("Application confirmation", "Thank you for applying. We will review your application.", "Received"),
        ]
        for subject, body, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify_email(subject, body)["suggested_status"], expected)

    def test_conditional_is_not_interview(self):
        self.assertIsNone(classify_email("Update", "If selected, we would like to invite you to an interview."))
        self.assertIsNone(classify_email("Update", "You may be invited to an interview."))
        self.assertIsNone(classify_email("Re: Interview invitation", "Thank you for your message."))

    def test_nonstatus(self):
        self.assertEqual(classify_email("Assessment invitation", "Please complete your coding assessment.")["kind"], "Assessment")
        self.assertIsNone(classify_email("Assessment invitation")["suggested_status"])
        self.assertEqual(classify_email("Referral", "You have been referred for a position.")["kind"], "Referral")

    def test_exact_matches(self):
        self.assertEqual(match_job([JOB, OTHER], "Application R-0000999001", "", "")[0], JOB)
        self.assertEqual(match_job([JOB, OTHER], "Software Developer", "Example Bank <x@example.test>", "")[0], JOB)
        self.assertIsNone(match_job([JOB, OTHER], "Application R-00009990010", "", "")[0])
        self.assertIsNone(match_job([JOB, OTHER], "Application", "Example Bank <x@example.test>", "")[0])
        self.assertIsNone(match_job([JOB, OTHER], "R-0000999001 and R-0000999002", "", "")[0])

    def test_plausible_recruiting_sender(self):
        self.assertTrue(_sender_matches_job("Example Bank <hr@example.test>", JOB))
        self.assertTrue(_sender_matches_job("Recruiting <no-reply@notification.myworkday.com>", JOB))
        self.assertFalse(_sender_matches_job("Example Bank <person@gmail.com>", JOB))
        self.assertFalse(_sender_matches_job("Example Bank <hr@example.evil.com>", JOB))
        self.assertFalse(_sender_matches_job("Example Bank <hr@myworkday.com.evil.test>", JOB))
        service=MagicMock()
        messages=mock_email(service,[("Application R-0000999001","Thank you for applying.")])
        original=messages.get.side_effect
        def get(**kwargs):
            response=original(**kwargs)
            response.execute.return_value["payload"]["headers"][1]["value"]="Example Bank <friend@gmail.com>"
            return response
        messages.get.side_effect=get
        result=scan_gmail([JOB], service=service)
        self.assertFalse(result["suggestions"][0]["auto_eligible"])

    def test_scan_read_only_and_reviews(self):
        service = MagicMock()
        messages = mock_email(service, [
            ("Application R-0000999001", "Thank you for applying."),
            ("Application update", "We have received your application."),
            ("Interview R-0000999002", "We would like to invite you to an interview."),
        ])
        results = scan_gmail([JOB, OTHER], service=service)
        self.assertEqual(results["scanned"], 3)
        self.assertEqual([x["suggested_status"] for x in results["suggestions"]], ["Received", "Interview"])
        self.assertIsNone(results["review"][0]["job_id"])
        self.assertEqual(JOB["status"], "Saved")
        self.assertEqual(OTHER["status"], "Applied")
        messages.list.assert_called_once()
        self.assertIn("Example Bank", messages.list.call_args.kwargs["q"])
        self.assertIn("R-0000999001", messages.list.call_args.kwargs["q"])
        self.assertEqual(messages.get.call_count, 3)
        messages.modify.assert_not_called()
        messages.send.assert_not_called()
        messages.delete.assert_not_called()

    def test_conflicting_updates(self):
        service = MagicMock()
        mock_email(service, [
            ("Application R-0000999001", "Thank you for applying."),
            ("Application R-0000999001", "We have decided to pursue other candidates."),
        ])
        results = scan_gmail([JOB], service=service)
        self.assertFalse(results["suggestions"])
        self.assertEqual(len(results["review"]), 2)

    def test_local_token_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(connection_status(tmp)["connected"])
            root = Path(tmp) / "gmail"
            root.mkdir()
            (root / "token.json").write_text("{}")
            self.assertTrue(connection_status(tmp)["connected"])
            self.assertFalse(disconnect(tmp)["connected"])


if __name__ == "__main__":
    unittest.main()
