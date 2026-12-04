import os
import unittest
from html.parser import HTMLParser

from firefox import ROOT, shared_page

FILE = ROOT / "vendor/prosemirror.js"
NAMES = """Schema Slice Fragment EditorState Plugin PluginKey TextSelection Selection AllSelection EditorView
Decoration DecorationSet keymap baseKeymap newlineInCode history undo redo closeHistory""".split()


class Vendor(unittest.TestCase):
    def test_exports(self):
        page = shared_page()
        page.open("/tests/blank.html")
        page.js(FILE.read_text(encoding="utf-8") + "\nwindow.PM = PM;")
        self.assertEqual(page.js("return arguments[0].filter((n) => PM[n] === undefined)", NAMES), [])

    def test_is_self_contained(self):
        text = FILE.read_text(encoding="utf-8")
        for word in ("import(", "require(", "sourceMappingURL", "https://cdn"):
            self.assertNotIn(word, text)

    def test_size(self):
        self.assertLess(os.path.getsize(FILE), 300_000)

    def test_finds_scripts_and_stylesheets_written_any_way(self):
        page = """<script defer src='a.js?v=1'></script><link href="b.css" rel="stylesheet">
            <script>inline()</script><link rel="preload" href="font.woff2"><SCRIPT SRC=c.js></SCRIPT>"""
        self.assertEqual(loaded_files(page), ["a.js?v=1", "b.css", "c.js"])

    def test_page_loads_every_file_with_a_version(self):
        files = loaded_files((ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertTrue(any(f.startswith("vendor/prosemirror.js?v=") for f in files), files)
        self.assertEqual([f for f in files if "?v=" not in f], [], "browsers would keep an old copy")


class _Files(HTMLParser):
    def __init__(self):
        super().__init__()
        self.files = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.files.append(attrs["src"])
        elif tag == "link" and "stylesheet" in (attrs.get("rel") or "").lower().split() and attrs.get("href"):
            self.files.append(attrs["href"])


def loaded_files(page):
    """The scripts and stylesheets a page loads, however their tags are written."""
    parser = _Files()
    parser.feed(page)
    return parser.files
