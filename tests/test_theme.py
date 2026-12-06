import time
import unittest

from firefox import ROOT, shared_page

BODY = "```bash\n# note\ngit push --force \"x\" 2\n```\n```js\nconst a = 1;\n```\n```html\n<b>x</b>\n```"
STYLE = """const s = (selector, prop) => getComputedStyle(document.querySelector(selector))[prop]; return arguments[0].map(([sel, prop]) => s(sel, prop))"""
VAR = """return getComputedStyle(document.documentElement).getPropertyValue(arguments[0]).trim().toLowerCase()"""


class Theme(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()

    def open(self, theme):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); localStorage["plain-notes:theme"] = arguments[0];
            localStorage["plain-notes:task:t1"] = JSON.stringify({ id: "t1", text: "Task", status: "todo", priority: "high", due: null, time: null, notes: "", created: 1, updated: 1 });
            localStorage["plain-notes:note:n0"] = JSON.stringify({ id: "n0", title: "T", body: arguments[1], folderId: null, pinned: false, created: 1, updated: 1, deleted: false, files: [] })""",
            theme, BODY)
        self.page.open("/index.html#n0")
        time.sleep(0.2)

    def style(self, *pairs):
        return self.page.js(STYLE, [list(p) for p in pairs])

    def test_light_colours_are_githubs(self):
        self.open("light")
        self.assertEqual(self.style(("body", "backgroundColor"), ("body", "color"), (".sidebar", "backgroundColor")),
                         ["rgb(255, 255, 255)", "rgb(31, 35, 40)", "rgb(246, 248, 250)"])
        self.assertEqual([self.page.js(VAR, v) for v in ("--muted", "--line", "--link", "--red", "--chip-red")],
                         ["#59636e", "#d1d9e0", "#0969da", "#d1242f", "#ffebe9"])

    def test_dark_colours_are_githubs_dark_default(self):
        self.open("dark")
        self.assertEqual(self.style(("body", "backgroundColor"), ("body", "color"), (".sidebar", "backgroundColor")),
                         ["rgb(13, 17, 23)", "rgb(240, 246, 252)", "rgb(21, 27, 35)"])
        self.assertEqual([self.page.js(VAR, v) for v in ("--muted", "--line", "--link")], ["#9198a1", "#3d444d", "#4493f8"])

    def test_main_buttons_are_green_and_others_grey(self):
        self.open("light")
        self.assertEqual(self.style(("#new-note", "backgroundColor"), ("#new-note", "color"), ("#task-new", "backgroundColor"),
                                    ("#tasks-clear", "backgroundColor"), ("#tasks-clear", "borderTopColor")),
                         ["rgb(31, 136, 61)", "rgb(255, 255, 255)", "rgb(31, 136, 61)", "rgb(246, 248, 250)", "rgb(209, 217, 224)"])
        self.open("dark")
        self.assertEqual(self.style(("#new-note", "backgroundColor"), ("#tasks-clear", "backgroundColor")),
                         ["rgb(35, 134, 54)", "rgb(33, 40, 48)"])

    def test_task_views_are_underlined_tabs(self):
        self.open("light")
        chosen = ".tasks-views [aria-pressed='true']"
        other = ".tasks-views [aria-pressed='false']"
        self.assertEqual(self.style((chosen, "borderBottomColor"), (chosen, "boxShadow"), (chosen, "backgroundColor"),
                                    (other, "borderBottomColor")),
                         ["rgb(253, 140, 115)", "none", "rgba(0, 0, 0, 0)", "rgba(0, 0, 0, 0)"])

    def test_code_uses_githubs_syntax_colours(self):
        kinds = ("comment", "keyword", "string", "number", "command", "flag", "tag")
        look = lambda: self.style(*[(f".tok-{kind}", "color") for kind in kinds])
        self.open("light")
        self.assertEqual(look(), ["rgb(89, 99, 110)", "rgb(207, 34, 46)", "rgb(10, 48, 105)", "rgb(5, 80, 174)",
                                  "rgb(130, 80, 223)", "rgb(5, 80, 174)", "rgb(17, 99, 41)"])
        self.open("dark")
        self.assertEqual(look(), ["rgb(145, 152, 161)", "rgb(255, 123, 114)", "rgb(165, 214, 255)", "rgb(121, 192, 255)",
                                  "rgb(210, 168, 255)", "rgb(121, 192, 255)", "rgb(126, 231, 135)"])

    def test_githubs_system_font_and_no_bundled_font(self):
        self.open("light")
        family, code = self.style(("body", "fontFamily"), ("#body pre code", "fontFamily"))
        self.assertTrue(family.startswith("-apple-system"), family)
        self.assertIn("Segoe UI", family.replace('"', ""))  # Firefox may or may not quote names
        self.assertNotIn("Google Sans", family)
        self.assertTrue(code.startswith("ui-monospace"), code)
        for name in ("index.html", "style.css", "README.md"):
            self.assertNotIn("Google Sans", (ROOT / name).read_text(encoding="utf-8"), name)
        self.assertEqual(sorted(p.name for p in (ROOT / "fonts").glob("google-sans-flex*")), [])

    def test_font_sizes(self):
        self.open("light")
        self.page.js("document.querySelector('[data-key=all]').click()")
        sizes = [float(size[:-2]) for size in self.style(("#body", "fontSize"), ("#body pre", "fontSize"),
                 ("#list .note-preview", "fontSize"), ("#task-list", "fontSize"), (".view", "fontSize"))]
        for size, expected in zip(sizes, [15, 13.6, 14, 14, 14]):
            self.assertAlmostEqual(size, expected, delta=0.02)  # Firefox keeps sizes to 1/64 px


if __name__ == "__main__":
    unittest.main()
