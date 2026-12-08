import copy
import json
import unittest
from pathlib import Path
from build import render, validate
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(Path(__file__).with_name("inventory.json").read_text(encoding="utf-8"))
    def test_inventory_and_preview(self):
        rows=validate(self.data)
        self.assertEqual(len(rows),16)
        self.assertEqual(sum(r["published_date"] is not None for r in rows),10)
        self.assertEqual(sum(r["language"]=="ja" for r in rows),2)
        self.assertIn('name="robots" content="noindex"',render(self.data))
        self.assertIn("日期待核實",render(self.data))
    def test_duplicate_rejected(self):
        self.data["records"].append(copy.deepcopy(self.data["records"][0]))
        with self.assertRaises(ValueError): validate(self.data)
    def test_disallowed_url_and_publication_mode(self):
        for field,value in (("original_url","javascript:alert(1)"),("publication_mode","full_text")):
            changed=copy.deepcopy(self.data)
            changed["records"][0][field]=value
            with self.assertRaises(ValueError): validate(changed)
    def test_escape_label(self):
        self.data["records"][0]["label"]="<script>alert(1)</script>"
        self.assertIn("&lt;script&gt;",render(self.data))
        self.assertNotIn("<script>",render(self.data))
if __name__=="__main__": unittest.main()
