"""Static checks that the interface retains its required controls and IDs."""
import re
from html.parser import HTMLParser
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class IdParser(HTMLParser):
    def __init__(self): super().__init__();self.ids=[]
    def handle_starttag(self,tag,attrs):
        self.ids.extend(value for key,value in attrs if key=="id")
class LayoutTests(unittest.TestCase):
    def test_js_selectors_exist_and_ids_are_unique(self):
        parser=IdParser();parser.feed((ROOT/"static/index.html").read_text())
        self.assertEqual(len(set(parser.ids)),len(parser.ids))
        ids=set(re.findall(r'\$\("([^"]+)"\)',(ROOT/"static/app.js").read_text()))
        self.assertTrue(ids<=set(parser.ids),ids-set(parser.ids))
    def test_primary_workflows_have_controls(self):
        parser=IdParser();parser.feed((ROOT/"static/index.html").read_text())
        self.assertTrue({"quick-import-form","quick-url","posting-url","import-btn","posting","analyze-btn","save-form","job-table","status-filter","edit-form","use-ai"}<=set(parser.ids))
if __name__=="__main__":unittest.main()
