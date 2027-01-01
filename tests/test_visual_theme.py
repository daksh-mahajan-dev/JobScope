"""Checks for semantic colour coverage and basic text contrast."""
import re
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def contrast(a,b):
    def lum(hexcode):
        rgb=[int(hexcode[i:i+2],16)/255 for i in (1,3,5)]
        lin=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
        return sum(c*w for c,w in zip(lin,(.2126,.7152,.0722)))
    l1,l2=sorted((lum(a),lum(b)))
    return (l2+.05)/(l1+.05)

class VisualTheme(unittest.TestCase):
    def test_status_colours_have_legible_text(self):
        css=(ROOT/'static/style.css').read_text().split('/* Graphite + mint.')[1]
        tokens=dict(re.findall(r'(--[\w-]+):(#[0-9a-f]{6})[;}]',css))
        def resolve(value):
            return tokens[value[4:-1]] if value.startswith('var(') else value
        for status in ('Saved','Applied','Received','Interview','Offer','Rejected','Withdrawn'):
            match=re.search(r'\.status-select\[data-status="'+status+r'"\]\{background:([^;]+);color:([^;]+);',css)
            self.assertIsNotNone(match,status)
            bg,fg=map(resolve,match.groups())
            self.assertGreaterEqual(contrast(bg,fg),4.5,status)
        self.assertIn('select.dataset.status=job.status',(ROOT/'static/app.js').read_text())
    def test_core_dark_theme_contrast(self):
        for fg,bg in [('#abb5c3','#15191f'),('#f4f6f8','#0c0e12'),('#06251a','#3cedae'),('#92a0ad','#0e1217'),('#c6a9ff','#15191f'),('#ffd078','#15191f')]:
            self.assertGreaterEqual(contrast(fg,bg),4.5)

if __name__=='__main__': unittest.main()
