"""Synthetic regression cases for formats discovered in the 23-posting benchmark."""
import unittest
from analyzer import analyze_rules

class RealFormats(unittest.TestCase):
    def test_numeric_deadline(self):
        r=analyze_rules("Application Deadline: 01/15/2027")
        self.assertEqual(r["deadline"]["value"],"2027-01-15")
        self.assertTrue(any("month/day/year" in w for w in r["warnings"]))
    def test_month_range(self):
        self.assertEqual(analyze_rules("Term: May – August 2027")["work_term"]["value"],{"min":4,"max":4})
        self.assertEqual(analyze_rules("Term: September 2027 – August 2028")["work_term"]["value"],{"min":12,"max":12})
    def test_dates_approximate(self):
        r=analyze_rules("Start Date: 05/03/2027\nEnd Date: 08/20/2027")
        self.assertEqual(r["work_term"]["value"],{"min":4,"max":4,"approximate":True})
        self.assertEqual(analyze_rules("Expected start date to end date: May 3, 2027 – August 27, 2027")["work_term"]["value"]["max"],4)
    def test_conflicting_title_does_not_override_label(self):
        r=analyze_rules("Title: Example internship (12–16 months)\nTerm: 16 months")
        self.assertEqual(r["work_term"]["value"],{"min":16,"max":16})
        self.assertTrue(any("Different work-term" in w for w in r["warnings"]))
    def test_disjoint_terms_dont_treat_gap_as_eligible(self):
        r=analyze_rules("12-16 month internship\n3-4 month internship",{"months":8})
        self.assertEqual(r["work_term"]["value"]["ranges"],[[3,4],[12,16]])
        self.assertEqual(r["eligibility"][0]["status"],"possible mismatch")
    def test_open_ended_term_needs_review(self):
        r=analyze_rules("Internship durations (3-6+ months).",{"months":4})
        self.assertEqual(r["work_term"]["value"],{"min":3,"max":None,"typical_max":6})
        self.assertEqual(r["eligibility"][0]["status"],"review")
    def test_resume_replacement_and_references(self):
        r=analyze_rules("We do not\u202frequire\u202fresumes.\nComplete your PLUM Profile and save a screenshot.\nComplete a short one-way video interview.\nUpload the PLUM screenshot in place of your resume.\nPlease reference this link for benefits and eligibility requirements.")
        self.assertEqual({d["name"] for d in r["documents"]},{"PLUM Profile screenshot","One-way video interview"})
    def test_skills(self):
        r=analyze_rules("Basic Qualifications:\nFigma, FigJam, HTML5, CSS3, Snowflake, Git, AWS, TypeScript, NodeJS, Linux, SQL, testing; Word, Excel, PowerPoint and Outlook.")
        skills={s["name"]:s["level"] for s in r["skills"]}
        for name in ("Figma","FigJam","HTML/CSS","Snowflake","Git","AWS","TypeScript","Node.js","Linux","SQL","Testing","Word","Excel","PowerPoint","Outlook"):
            self.assertEqual(skills[name],"required")

if __name__=="__main__":unittest.main()
