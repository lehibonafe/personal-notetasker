import os
import unittest

from firefox import ROOT, shared_page

FILE = ROOT / "vendor/prosemirror.js"
NAMES = """Schema Slice Fragment EditorState Plugin PluginKey TextSelection Selection AllSelection EditorView
Decoration DecorationSet keymap baseKeymap newlineInCode history undo redo closeHistory""".split()


class Vendor(unittest.TestCase):
    def test_exports(self):
        page = shared_page()
        page.open("/tests/blank.html")
        page.js(FILE.read_text() + "\nwindow.PM = PM;")
        self.assertEqual(page.js("return arguments[0].filter((n) => PM[n] === undefined)", NAMES), [])

    def test_is_self_contained(self):
        text = FILE.read_text()
        for word in ("import(", "require(", "sourceMappingURL", "https://cdn"):
            self.assertNotIn(word, text)

    def test_size(self):
        self.assertLess(os.path.getsize(FILE), 300_000)
