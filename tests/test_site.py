"""Static checks of the site: self-contained, linked correctly, i18n complete, basic accessibility."""

import json
import pathlib
import re
import unittest
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
LANGS = json.loads((SITE / "languages.json").read_text(encoding="utf-8"))
DONE = [l["code"] for l in LANGS["languages"] if l["status"] == "done"]
ALL = [l["code"] for l in LANGS["languages"]]
# Plain links (not resources) may point here; nothing is ever loaded from them.
EXTERNAL_LINK_HOSTS = {"github.com"}
RESOURCE_ATTRS = {
    ("script", "src"), ("link", "href"), ("img", "src"), ("img", "srcset"), ("iframe", "src"),
    ("source", "src"), ("source", "srcset"), ("video", "src"), ("audio", "src"), ("embed", "src"),
    ("object", "data"), ("image", "href"), ("use", "href"), ("form", "action"),
}


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []        # (tag, attrs dict)
        self.ids = []
        self.h1 = 0
        self.title = ""
        self._in_title = False
        self.inline_script = False
        self._in_script_without_src = False
        self.style_elements = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "title" and not self.title:
            self._in_title = True
        if tag == "script" and "src" not in a:
            self._in_script_without_src = True
        if tag == "style":
            self.style_elements += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script":
            self._in_script_without_src = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_script_without_src and data.strip():
            self.inline_script = True


def parse(path):
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    return p


PAGES = sorted(SITE.rglob("*.html"))


class SelfContained(unittest.TestCase):
    def test_no_external_resources_in_html(self):
        for path in PAGES:
            page = parse(path)
            for tag, attrs in page.tags:
                for name, value in attrs.items():
                    if value is None:
                        continue
                    if (tag, name) in RESOURCE_ATTRS or name in {"xlink:href", "poster", "background"}:
                        with self.subTest(page=path.name, tag=tag):
                            self.assertNotRegex(value, r"^(?:[a-z][a-z0-9+.-]*:)?//", "external resource")
                    if name.startswith("on"):
                        self.fail("%s: inline event handler %s on <%s>" % (path, name, tag))
                    if name == "style":
                        self.fail("%s: inline style attribute on <%s> (blocked by the CSP)" % (path, tag))
            self.assertFalse(page.inline_script, "%s: inline <script> (blocked by the CSP)" % path)
            self.assertEqual(page.style_elements, 0, "%s: <style> element (blocked by the CSP)" % path)

    def test_csp_and_referrer_on_every_page(self):
        for path in PAGES:
            text = path.read_text(encoding="utf-8")
            with self.subTest(page=str(path.relative_to(SITE))):
                self.assertIn('http-equiv="Content-Security-Policy"', text)
                self.assertIn("default-src 'none'", text)
                self.assertIn('name="referrer" content="no-referrer"', text)

    def test_css_and_js_reference_nothing_external(self):
        for path in list(SITE.rglob("*.css")) + list(SITE.rglob("*.js")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=path.name):
                self.assertNotRegex(text, r"@import")
                self.assertNotRegex(text, r"url\(\s*['\"]?(?:https?:)?//")
                self.assertNotRegex(text, r"https?://")
                self.assertNotIn("innerHTML", text)
                self.assertNotIn("document.cookie", text)

    def test_external_links_only_to_allowed_hosts_and_without_referrer(self):
        for path in PAGES:
            for tag, attrs in parse(path).tags:
                href = attrs.get("href") or ""
                if tag == "a" and re.match(r"^(?:https?:)?//", href):
                    with self.subTest(page=path.name, href=href):
                        self.assertIn(urlsplit(href).hostname, EXTERNAL_LINK_HOSTS)
                        self.assertTrue(href.startswith("https://"))
                        self.assertIn("noreferrer", attrs.get("rel", ""))


class Links(unittest.TestCase):
    def test_every_footer_links_the_owner_on_github(self):
        for path in PAGES:
            text = path.read_text(encoding="utf-8")
            if '<footer class="site-footer">' not in text:
                continue
            footer = text[text.index('<footer class="site-footer">'):text.index("</footer>")]
            with self.subTest(page=str(path.relative_to(SITE))):
                self.assertIn('href="https://github.com/Vobank"', footer)

    def test_internal_links_and_fragments_resolve(self):
        ids_cache = {}
        for path in PAGES:
            for tag, attrs in parse(path).tags:
                for name in ("href", "src", "data-src"):
                    value = attrs.get(name)
                    if not value or re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", value):
                        continue
                    url = urlsplit(value)
                    target = (path.parent / url.path).resolve() if url.path else path
                    with self.subTest(page=str(path.relative_to(SITE)), link=value):
                        self.assertTrue(target.is_file(), "missing %s" % target)
                        if url.fragment and target.suffix == ".html":
                            if target not in ids_cache:
                                ids_cache[target] = set(parse(target).ids)
                            self.assertIn(url.fragment, ids_cache[target])


class I18n(unittest.TestCase):
    def test_thirteen_languages(self):
        self.assertEqual(len(ALL), 13)
        self.assertIn(LANGS["default"], DONE)

    def test_every_language_has_a_folder(self):
        for code in ALL:
            self.assertTrue((SITE / code).is_dir(), code)

    def test_done_languages_have_every_page(self):
        reference = sorted(p.name for p in (SITE / LANGS["default"]).glob("*.html"))
        self.assertTrue(reference)
        for code in DONE:
            with self.subTest(lang=code):
                self.assertEqual(sorted(p.name for p in (SITE / code).glob("*.html")), reference)

    def test_lang_attribute_matches_folder(self):
        for code in DONE:
            for path in (SITE / code).glob("*.html"):
                html = parse(path).tags[0]
                with self.subTest(page="%s/%s" % (code, path.name)):
                    self.assertEqual(html[0], "html")
                    self.assertEqual(html[1].get("lang"), code)

    def test_language_switcher_lists_every_done_language(self):
        for code in DONE:
            for path in (SITE / code).glob("*.html"):
                hreflangs = {a.get("hreflang") for t, a in parse(path).tags if t == "a" and a.get("hreflang")}
                with self.subTest(page="%s/%s" % (code, path.name)):
                    self.assertEqual(hreflangs, set(DONE))

    def test_language_switcher_is_a_dropdown_in_languages_json_order(self):
        # a <details> menu (no script): the names in languages.json order, the page's own language marked current
        names = [l["name"] for l in LANGS["languages"] if l["status"] == "done"]
        for code in DONE:
            for path in (SITE / code).glob("*.html"):
                html = path.read_text(encoding="utf-8")
                with self.subTest(page="%s/%s" % (code, path.name)):
                    self.assertIn('<details class="lang-switch">', html)
                    menu = html.split('<div class="lang-menu">', 1)[1].split("</div>", 1)[0]
                    shown = re.findall(r'hreflang="[^"]+" lang="[^"]+"(?: aria-current="true")?>([^<]+)</a>', menu)
                    self.assertEqual(shown, names)
                    self.assertIn('hreflang="%s" lang="%s" aria-current="true">' % (code, code), menu)

    def test_language_menu_closes_on_a_tap_anywhere_and_on_escape(self):
        # the menu must not trap the visitor: a tap or click outside it, Escape and Tab out all close it, on every page
        js = (SITE / "assets" / "site.js").read_text(encoding="utf-8")
        self.assertIn('querySelectorAll("details.lang-switch")', js)
        for wired in ('addEventListener("pointerdown", closeLangs)', 'addEventListener("click", closeLangs)', 'e.key !== "Escape"', '"focusout"'):
            self.assertIn(wired, js)
        for code in DONE:
            for path in (SITE / code).glob("*.html"):
                with self.subTest(page="%s/%s" % (code, path.name)):
                    self.assertIn('assets/site.js', path.read_text(encoding="utf-8"))

    def test_root_chooser_links_every_done_language(self):
        langs = {a.get("data-lang") for t, a in parse(SITE / "index.html").tags if t == "a" and a.get("data-lang")}
        self.assertEqual(langs, set(DONE))


class Accessibility(unittest.TestCase):
    def test_basics_on_every_page(self):
        for path in PAGES:
            page = parse(path)
            with self.subTest(page=str(path.relative_to(SITE))):
                self.assertEqual(page.tags[0][0], "html")
                self.assertTrue(page.tags[0][1].get("lang"))
                self.assertTrue(page.title.strip())
                self.assertEqual(page.h1, 1)
                self.assertEqual(len(page.ids), len(set(page.ids)), "duplicate ids")
                self.assertTrue(any(t == "main" for t, _ in page.tags), "no <main>")
                self.assertTrue(any(t == "meta" and a.get("name") == "viewport" for t, a in page.tags))

    def test_images_and_svgs_are_labelled(self):
        for path in PAGES:
            for tag, attrs in parse(path).tags:
                if tag == "img":
                    self.assertIn("alt", attrs, path)
                if tag == "svg":
                    with self.subTest(page=path.name):
                        self.assertTrue(attrs.get("aria-hidden") == "true" or attrs.get("aria-labelledby")
                                        or attrs.get("aria-label"), "unlabelled svg")

    def test_form_controls_have_labels(self):
        for path in PAGES:
            page = parse(path)
            labelled = {a.get("for") for t, a in page.tags if t == "label"}
            for tag, attrs in page.tags:
                if tag in {"input", "select", "textarea"}:
                    with self.subTest(page=path.name, id=attrs.get("id")):
                        self.assertTrue(attrs.get("id") in labelled or attrs.get("aria-label"))


class Honesty(unittest.TestCase):
    def test_replay_pages_say_sample(self):
        words = {"en": "Sample run", "ru": "Пример запуска"}
        for code in DONE:
            text = (SITE / code / "replay.html").read_text(encoding="utf-8")
            if code in words:
                self.assertIn(words[code], text)

    def test_arms_status_is_the_live_verified_one(self):
        words = {"en": ("Verified live", "Experimental"), "ru": ("Проверено вживую", "Экспериментально")}
        for code in DONE:
            if code in words:
                text = (SITE / code / "arms.html").read_text(encoding="utf-8")
                self.assertIn(words[code][0], text)
                self.assertNotIn(words[code][1], text)


if __name__ == "__main__":
    unittest.main()
