"""Regression tests with synthetic images and manifests only."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skill" / "jnu-award-defense"
SCRIPTS = SKILL / "scripts"

def call(name, *args):
    p = subprocess.run([sys.executable, str(SCRIPTS/name), *map(str,args)],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, json.loads(p.stdout)

class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()

    def test_pixel_guard(self):
        a = Image.new("RGB",(24,16),(255,255,255))
        before=self.root/"before.png"; a.save(before)
        b=a.copy(); b.putpixel((4,3),(100,20,20))
        inside=self.root/"inside.png"; b.save(inside)
        code,r=call("verify_pixel_diff.py",before,inside,"--rect",0,0,8,8,"--require-change")
        self.assertEqual(code,0);self.assertEqual(r["outside_changed"],0)
        b.putpixel((15,10),(0,0,0));bad=self.root/"bad.png";b.save(bad)
        code,r=call("verify_pixel_diff.py",before,bad,"--rect",0,0,8,8,"--require-change")
        self.assertEqual(code,1);self.assertEqual(r["outside_changed"],1)

    def test_pixel_no_change(self):
        a=Image.new("RGB",(10,10));b=self.root/"a.png";c=self.root/"b.png"
        a.save(b);a.save(c)
        code,r=call("verify_pixel_diff.py",b,c,"--rect",0,0,5,5,"--require-change")
        self.assertEqual(code,1);self.assertFalse(r["passed"])

    def test_manifest(self):
        page=self.root/"p01.png";Image.new("RGB",(16,9)).save(page)
        sha=hashlib.sha256(page.read_bytes()).hexdigest()
        m=self.root/"slides.csv"
        row={"page":"1","version":"v1","status":"locked","path":"p01.png","sha256":sha,
             "speech_version":"v1","confirmed_by":"synthetic"}
        def save():
            with m.open("w",encoding="utf-8",newline="") as f:
                out=csv.DictWriter(f,fieldnames=row.keys());out.writeheader();out.writerow(row)
        save()
        code,r=call("verify_manifest.py",m,"--root",self.root,"--speech-version","v1","--require-locked")
        self.assertEqual(code,0)
        for field,invalid in [("status","draft"),("sha256","0"*64),("page","2"),("path","../p01.png"),("speech_version","v2")]:
            old=row[field];row[field]=invalid;save()
            code,r=call("verify_manifest.py",m,"--root",self.root,"--speech-version","v1","--require-locked")
            self.assertEqual(code,1,field);self.assertFalse(r["passed"])
            row[field]=old

    def test_resources(self):
        for file in ["SKILL.md","assets/jnu-brand/provenance.md","assets/planning-templates/slides.csv"]:
            self.assertTrue((SKILL/file).is_file())
        self.assertEqual(len(list((SKILL/"references").glob("*.md"))),7)
        self.assertEqual(list((SKILL/"assets/jnu-brand").glob("*.png")),[])
if __name__ == "__main__":
    unittest.main()
