import json
import time
import unittest

from firefox import ENTER, ESCAPE, shared_page

FILLER = "\n".join(f"line {i}" for i in range(60))
LONG = f"# One\n{FILLER}\n## Two\n{FILLER}\n### Three\n{FILLER}\n# Four\nend"

ENTRIES = """return [...document.querySelectorAll("#contents button")].map((b) => b.dataset.level + " " + b.textContent)"""
SHOWN = """const seen = (id) => document.getElementById(id).getClientRects().length > 0;
    return [seen("contents-button"), seen("contents")]"""
CURRENT = """return document.querySelector("#contents [aria-current]")?.textContent ?? null"""
# How far below the top of the note's text the heading with these words is.
BELOW = """const body = document.getElementById("body");
    const h = [...body.querySelectorAll("h2, h3, h4")].find((h) => h.textContent === arguments[0]);
    return h.getBoundingClientRect().top - body.getBoundingClientRect().top"""


class Contents(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.size(1400)

    def tearDown(self):
        self.size(1400)

    def size(self, width):
        self.page.command("WebDriver:SetWindowRect", {"width": width, "height": 900})
        time.sleep(0.2)

    def start(self, *bodies, deleted=False):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); arguments[0].forEach((body, i) => {
            localStorage["plain-notes:note:n" + i] = JSON.stringify({ id: "n" + i, title: "T" + i, body, folderId: null,
              pinned: false, created: 1, updated: 1, deleted: arguments[1], files: [] }); })""", bodies, deleted)
        self.page.open("/index.html#n0")

    def stored(self):
        return json.loads(self.page.js("return localStorage['plain-notes:note:n0']"))["body"]

    def entry(self, number):
        self.page.click(f"#contents li:nth-child({number}) button")

    def test_only_with_two_headings_or_more(self):
        self.start("just text")
        self.assertEqual(self.page.js(SHOWN), [False, False])
        self.start("# Alone\ntext")
        self.assertEqual(self.page.js(SHOWN), [False, False])
        self.start("# One\n## Two")
        self.assertEqual(self.page.js(SHOWN), [True, False])

    def test_lists_all_levels_and_leaves_out_empty_headings(self):
        self.start("# One\n## Two `code`\n# \n### Three **bold**\ntext")
        self.assertEqual(self.page.js(ENTRIES), ["1 One", "2 Two code", "3 Three bold"])
        indents = self.page.js("""document.getElementById("contents-button").click();
            return [...document.querySelectorAll("#contents button")].map((b) => parseFloat(getComputedStyle(b).paddingLeft))""")
        self.assertTrue(indents[0] < indents[1] < indents[2], indents)

    def test_button_opens_and_closes_the_list(self):
        self.start("# One\n## Two")
        self.page.click("#contents-button")
        self.assertEqual(self.page.js(SHOWN), [True, True])
        self.assertEqual(self.page.js("return document.querySelector('#contents-button').getAttribute('aria-expanded')"), "true")
        self.page.type(ESCAPE)
        self.assertEqual(self.page.js(SHOWN), [True, False])
        self.assertEqual(self.page.js("return document.activeElement.id"), "contents-button")
        self.page.click("#contents-button")
        self.page.click("#title", 20)  # its left end, which the list does not cover
        self.assertEqual(self.page.js(SHOWN), [True, False])
        self.page.js("document.getElementById('contents-button').focus()")
        self.page.type(ENTER)
        self.assertEqual(self.page.js(SHOWN), [True, True])

    def test_a_wide_note_floats_the_list_without_taking_room_from_the_text(self):
        width = "return document.querySelector('#body .ProseMirror').getBoundingClientRect().width"
        self.size(1900)
        self.start("just text")
        plain = self.page.js(width)
        self.start("# One\n## Two")
        self.page.wait("return document.getElementById('contents').getClientRects().length > 0")
        self.assertEqual(self.page.js(SHOWN), [False, True])
        self.assertEqual(self.page.js(width), plain, "the text keeps its full width")
        over, from_edge, from_top, shadow = self.page.js("""const r = (id) => document.getElementById(id).getBoundingClientRect();
            const pane = document.querySelector(".editor-pane").getBoundingClientRect();
            return [document.querySelector("#body .ProseMirror").getBoundingClientRect().right - r("contents").left, r("body").right - r("contents").right, r("contents").top - pane.top,
              getComputedStyle(document.getElementById("contents")).boxShadow]""")
        self.assertGreater(over, 0, "it floats over the text")
        self.assertGreaterEqual(from_edge, 12, "the text's scrollbar stays clear")
        self.assertLess(from_top, 40)
        self.assertNotEqual(shadow, "none", "it looks like it floats")
        self.size(1400)
        self.page.wait("return document.getElementById('contents').getClientRects().length === 0")
        self.assertEqual(self.page.js(SHOWN), [True, False])

    def test_choosing_a_heading_goes_there_with_the_cursor(self):
        self.start(LONG)
        self.page.click("#contents-button")
        self.entry(2)
        self.assertEqual(self.page.js(SHOWN), [True, False], "the list closes")
        self.assertLess(abs(self.page.js(BELOW, "Two")), 12)
        self.assertEqual(self.page.js("return location.hash"), "#n0")
        self.page.type("X")
        self.assertIn("## TwoX\n", self.stored())

    def test_marks_the_section_being_read(self):
        self.start(LONG)
        self.size(1900)
        self.page.wait("return document.querySelector('#contents [aria-current]')?.textContent === 'One'")
        self.page.js("""const body = document.getElementById("body");
            const h = body.querySelector("h4"); body.scrollTop += h.getBoundingClientRect().top - body.getBoundingClientRect().top + 100""")
        self.page.wait("return document.querySelector('#contents [aria-current]')?.textContent === 'Three'")
        self.entry(4)  # too near the end to reach the top, and still the one marked
        time.sleep(0.2)
        self.assertEqual(self.page.js(CURRENT), "Four")
        self.page.js("document.getElementById('body').scrollTop = 0")
        self.page.wait("return document.querySelector('#contents [aria-current]')?.textContent === 'One'")

    def test_keeps_up_with_typing_and_with_the_open_note(self):
        self.start("# One\ntext", "# A\n# B\n# C")
        self.assertEqual(self.page.js(SHOWN), [False, False])
        self.page.js("""const e = window.eval("noteEditor").view, PM = window.eval("PM"); e.focus();
            e.dispatch(e.state.tr.setSelection(PM.TextSelection.atEnd(e.state.doc)))""")
        self.page.type(ENTER + "## More")
        self.assertEqual(self.page.js(ENTRIES), ["1 One", "2 More"])
        self.assertEqual(self.page.js(SHOWN), [True, False])
        self.page.click("#contents-button")
        self.page.js("location.hash = 'n1'")
        self.page.wait("return document.querySelector('#contents button')?.textContent === 'A'")
        self.assertEqual(self.page.js(SHOWN), [True, False], "another note starts with the list closed")

    def test_works_in_the_trash(self):
        self.start(LONG, deleted=True)
        self.page.click("#contents-button")
        self.entry(3)
        self.assertLess(abs(self.page.js(BELOW, "Three")), 12)
        self.assertEqual(self.stored(), LONG)

    def test_a_long_heading_is_cut_off_and_shown_on_hover(self):
        words = "A very long heading " * 8
        self.start(f"# {words.strip()}\n# Short")
        self.size(1900)
        self.page.wait("return document.getElementById('contents').getClientRects().length > 0")
        cut, title = self.page.js("""const b = document.querySelector("#contents button span");
            return [b.scrollWidth > b.clientWidth && getComputedStyle(b).textOverflow === "ellipsis", b.parentElement.title]""")
        self.assertTrue(cut)
        self.assertEqual(title, words.strip())


if __name__ == "__main__":
    unittest.main()
