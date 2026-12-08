#!/usr/bin/env python3
"""Offline check of the site's HTML: tags are well formed and every local link points to something that exists.

Usage: python tools/check_html.py [site-dir]      (default: the site/ folder next to tools/)

It reads every *.html file under the site directory with the standard library's html.parser and reports:
  - an end tag that does not match the open element, an element that is never closed, a stray end tag;
  - an href, src, data-src, poster or srcset URL that is local (no scheme, not //host) and names a file that is
    not there, or a #fragment that is not an id (or a named anchor) of the target HTML page.
Links to other servers are never fetched or checked (the check stays offline and cannot flake).
Exit code 0 when everything is fine, 1 when there are problems (each printed as 'file:line: message').
"""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

# Elements that never have an end tag.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Elements whose end tag HTML lets an author leave out; they are closed implicitly by their parent's end tag.
OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot", "option", "optgroup", "colgroup",
                "head", "body", "html"}
URL_ATTRS = ("href", "src", "data-src", "poster")
SCHEME = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.problems = []   # (line, message)
        self.links = []      # (line, url)
        self.ids = set()
        self.stack = []      # (tag, line) of the open elements

    def _add_links(self, attrs):
        line = self.getpos()[0]
        for name, value in attrs:
            if not value:
                continue
            if name in URL_ATTRS:
                self.links.append((line, value.strip()))
            elif name == "srcset":
                self.links.extend((line, part.split()[0]) for part in value.split(",") if part.strip())

    def _open(self, tag, attrs):
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)
            elif name == "name" and tag == "a" and value:
                self.ids.add(value)
        self._add_links(attrs)

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs)
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag, attrs):  # <tag ... />: opens and closes at once (SVG, void elements)
        self._open(tag, attrs)

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag in VOID:
            self.problems.append((line, "end tag </%s> for an element that has none" % tag))
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for open_tag, open_line in self.stack[i + 1:]:
                    if open_tag not in OPTIONAL_END:
                        self.problems.append((open_line, "<%s> is not closed before </%s> on line %d"
                                              % (open_tag, tag, line)))
                del self.stack[i:]
                return
        self.problems.append((line, "stray end tag </%s> with no open <%s>" % (tag, tag)))

    def close(self):
        super().close()
        for tag, line in self.stack:
            if tag not in OPTIONAL_END:
                self.problems.append((line, "<%s> is never closed" % tag))


def parse(path):
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return parser


def check(site):
    """Return a list of 'file:line: message' problems for every HTML page under ``site``."""
    site = Path(site).resolve()
    pages = sorted(site.rglob("*.html"))
    parsed = {path.resolve(): parse(path) for path in pages}
    problems = []
    for path, page in parsed.items():
        name = path.relative_to(site).as_posix()
        problems += ["%s:%d: %s" % (name, line, msg) for line, msg in page.problems]
        for line, value in page.links:
            if SCHEME.match(value):
                continue  # another server (https:, mailto:, //host): never checked
            url = urlsplit(value)
            if url.path.startswith("/"):
                target = (site / unquote(url.path).lstrip("/")).resolve()
            elif url.path:
                target = (path.parent / unquote(url.path)).resolve()
            else:
                target = path
            if target.is_dir():
                target = target / "index.html"
            if site not in target.parents and target != site:
                problems.append("%s:%d: link %r leaves the site folder" % (name, line, value))
            elif not target.is_file():
                problems.append("%s:%d: link %r points to a missing file" % (name, line, value))
            elif url.fragment and target.suffix == ".html":
                if target not in parsed:
                    parsed[target] = parse(target)
                if unquote(url.fragment) not in parsed[target].ids:
                    problems.append("%s:%d: link %r points to a missing #%s" % (name, line, value, url.fragment))
    return problems


def main(argv):
    site = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "site"
    if not site.is_dir():
        print("not a folder: %s" % site)
        return 1
    problems = check(site)
    pages = len(list(site.rglob("*.html")))
    for problem in problems:
        print(problem)
    print("%d HTML pages checked, %d problems" % (pages, len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
