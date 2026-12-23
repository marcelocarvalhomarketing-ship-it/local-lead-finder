import json, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import lead_finder as lf

ITEM = {"type": "maps_search", "rank_group": 1, "title": "Acme Painting LLC", "url": "https://acme.example/", "phone": "+1555", "cid": "1",
        "category": "Painter", "rating": {"value": 4.8, "votes_count": 40}, "address_info": {"city": "Town"}}


class LeadFinderTest(unittest.TestCase):
    def test_clean_name(self):
        for raw, want in {"Awesome Painting CO, Inc.": "Awesome Painting", "Fresh Paint Co. Inc.": "Fresh Paint", "BFB Painting Inc. MN": "BFB Painting",
                          "JOE SMITH PAINTING INC": "Joe Smith Painting", "Costco Painting": "Costco Painting"}.items():
            self.assertEqual(lf.clean_name(raw), want, raw)

    def test_franchises_and_paint_stores_are_out(self):
        base = {"category": "", "top_in": [], "reviews": 40, "rating": 5}
        self.assertFalse(lf.qualified({**base, "name": "Sherwin-Williams Paint Store"}, lf.DEFAULTS))
        self.assertTrue(lf.qualified({**base, "name": "Acme Painting"}, lf.DEFAULTS))

    def test_extracts_contacts_without_guessing(self):
        emails, fb, ig = lf.extract('<a href="mailto:Info@Acme.com">x</a> logo@2x.png https://facebook.com/acmepaint https://instagram.com/acme')
        self.assertEqual((emails, fb, ig), (["info@acme.com"], "https://facebook.com/acmepaint", "https://instagram.com/acme"))
        self.assertEqual(lf.extract("nothing here"), ([], "", ""))

    def test_from_search_result_to_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            lf.save(tmp, "job.json", {"states": ["NY"]})
            found = {}
            lf.merge(found, lf.parse_maps({"tasks": [{"result": [{"items": [ITEM, {**ITEM, "cid": "2", "title": "Few", "rating": {"value": 5, "votes_count": 2}}]}]}]}), "NY", "Town")
            next(iter(found.values()))["emails"] = ["info@acme.example"]
            lf.save(tmp, "businesses.json", found)
            lf.save(tmp, "checks.json", {"info@acme.example": lf.SAFE})
            lf.cmd_build(SimpleNamespace(job=tmp))
            text = (Path(tmp) / "instantly.csv").read_text()
            self.assertIn("info@acme.example,there,Acme Painting,", text)
            self.assertNotIn("Few", text)
            self.assertIn("Acme Painting", (Path(tmp) / "list.html").read_text())
            self.assertEqual(lf.load(tmp, "leads.json", {})["niche"], "house painters")

    def test_search_respects_the_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            lf.save(tmp, "job.json", {"states": ["NY"]})
            lf.os.environ.update(DATAFORSEO_LOGIN="x", DATAFORSEO_PASSWORD="y")
            try:
                with self.assertRaises(SystemExit):
                    lf.cmd_search(SimpleNamespace(job=tmp, max_usd=0.001))
            finally:
                del lf.os.environ["DATAFORSEO_LOGIN"], lf.os.environ["DATAFORSEO_PASSWORD"]


if __name__ == "__main__":
    unittest.main()
