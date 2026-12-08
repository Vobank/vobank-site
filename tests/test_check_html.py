"""Tests for tools/check_html.py: the offline HTML well-formedness and local-link check."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_html  # noqa: E402  (needs the path line above)


def problems_for(files):
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            path = Path(d, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return check_html.check(d)


GOOD = '<html><body><h1 id="top">x</h1><p>a<br><img src="a.png" alt=""><a href="b.html#top">b</a></body></html>'


class CheckHtml(unittest.TestCase):
    def test_a_good_site_has_no_problems(self):
        self.assertEqual(problems_for({"index.html": GOOD, "b.html": GOOD, "a.png": ""}), [])

    def test_external_links_are_not_checked(self):
        page = '<p><a href="https://example.invalid/x">x</a><a href="mailto:a@b.c">m</a><a href="//h/x">h</a></p>'
        self.assertEqual(problems_for({"index.html": page}), [])

    def test_unclosed_and_stray_tags(self):
        found = problems_for({"index.html": "<div><span>x</div></b>"})
        self.assertTrue(any("<span> is not closed" in p for p in found), found)
        self.assertTrue(any("stray end tag </b>" in p for p in found), found)
        self.assertTrue(any("never closed" in p or "not closed" in p for p in problems_for({"x.html": "<div>"})))

    def test_missing_file_and_fragment(self):
        found = problems_for({"index.html": '<a href="nope.html">a</a><a href="b.html#gone">b</a>', "b.html": "<p>b</p>"})
        self.assertTrue(any("nope.html" in p and "missing file" in p for p in found), found)
        self.assertTrue(any("#gone" in p for p in found), found)

    def test_link_leaving_the_site_folder(self):
        found = problems_for({"index.html": '<a href="../README.md">r</a>'})
        self.assertTrue(any("leaves the site folder" in p for p in found), found)

    def test_the_real_site_passes(self):
        self.assertEqual(check_html.check(ROOT / "site"), [])


if __name__ == "__main__":
    unittest.main()
