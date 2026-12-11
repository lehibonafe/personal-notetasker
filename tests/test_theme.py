import re
import time
import unittest

from firefox import ROOT, shared_page

BODY = "# Heading\n```bash\n# note\ngit push --force \"x\" $HOME 2\n```\n```js\nconst a = 1;\n```\n```html\n<b>x</b>\n```"

TASKS = [("t1", "todo", "high"), ("t2", "doing", "medium"), ("t3", "done", "low")]

# Each pair: what an element shows, and the theme variable it must come from. Compared in the page, so
# the tests hold whatever the variables' values are: the values themselves live only in style.css.
USES = [
    ("body", "backgroundColor", "--page"),
    ("body", "color", "--text"),
    (".sidebar", "backgroundColor", "--side"),
    ("#new-note", "backgroundColor", "--primary"),
    ("#new-note", "color", "--on-primary"),
    ("#new-note", "borderTopColor", "--primary-border"),
    ("#tasks-clear", "backgroundColor", "--button"),
    ("#tasks-clear", "borderTopColor", "--line"),
    (".tasks-views [aria-pressed='true']", "borderBottomColor", "--tab-line"),
    (".tabs a[aria-current]", "borderBottomColor", "--tab-line"),
    # Each status has its colour; priorities are greys.
    (".status-todo", "backgroundColor", "--status-todo"),
    (".status-todo", "color", "--status-todo-text"),
    (".status-doing", "backgroundColor", "--status-doing"),
    (".status-doing", "color", "--status-doing-text"),
    (".status-done", "backgroundColor", "--status-done"),
    (".status-done", "color", "--status-done-text"),
    (".priority-high", "backgroundColor", "--chip-hot"),
    (".priority-medium", "backgroundColor", "--chip"),
    (".priority-low", "backgroundColor", "--chip"),
] + [(f".tok-{kind}", "color", f"--code-{name}") for kind, name in [
    ("comment", "comment"), ("keyword", "keyword"), ("string", "string"), ("number", "constant"),
    ("flag", "constant"), ("property", "constant"), ("command", "entity"), ("variable", "variable"), ("tag", "tag"),
]]

# Text colour and the background it is read on. Each must reach WCAG AA's 4.5:1 in both themes.
READ_ON = [
    ("--text", "--page"), ("--text", "--side"), ("--text", "--selected"), ("--text", "--button"),
    ("--muted", "--page"), ("--muted", "--side"), ("--muted", "--selected"),
    ("--on-primary", "--primary"), ("--on-primary", "--primary-hover"), ("--on-danger", "--danger"),
    ("--on-done", "--done"), ("--link", "--page"), ("--danger", "--page"), ("--text", "--found"),
    ("--text", "--chip"), ("--text", "--chip-hot"),
] + [(f"--status-{s}-text", f"--status-{s}") for s in ("todo", "doing", "done")
] + [(f"--{c}", "--page") for c in ("red", "orange", "green", "blue", "purple", "pink")] + [
    (f"--code-{c}", "--side") for c in ("comment", "keyword", "string", "constant", "entity", "variable", "tag")]

# Resolves variables through a probe element, so every colour comes out as rgb().
RESOLVE = """
const probe = document.body.appendChild(document.createElement("div"));
const resolve = (name, prop) => { probe.style.cssText = ""; probe.style[prop] = `var(${name})`; return getComputedStyle(probe)[prop]; };
"""

# [shown, wanted] for each pair.
COMPARE = RESOLVE + """
const pairs = arguments[0].map(([selector, prop, name]) => {
  const element = document.querySelector(selector);
  return [selector + " " + prop, element ? getComputedStyle(element)[prop] : "missing", resolve(name, prop)];
});
probe.remove();
return pairs;
"""


def luminance(rgb):
    channels = [int(n) / 255 for n in re.findall(r"\d+", rgb)[:3]]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class Theme(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()

    def open(self, theme):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); localStorage["plain-notes:theme"] = arguments[0];
            for (const [id, status, priority] of arguments[2])
              localStorage["plain-notes:task:" + id] = JSON.stringify({ id, text: "Task " + id, status, priority, due: null, time: null, notes: "", created: 1, updated: 1 });
            localStorage["plain-notes:note:n0"] = JSON.stringify({ id: "n0", title: "T", body: arguments[1], folderId: null, pinned: false, created: 1, updated: 1, deleted: false, files: [] })""",
            theme, BODY, TASKS)
        self.page.open("/index.html#n0")
        time.sleep(0.2)

    def compare(self):
        # .tok-property is only made by some languages; give it a box to show it.
        self.page.js("document.body.insertAdjacentHTML('beforeend', '<span class=\"tok-property\"></span>')")
        return self.page.js(COMPARE, USES)

    def test_components_take_their_colours_from_the_theme(self):
        for theme in ("light", "dark"):
            self.open(theme)
            for what, shown, wanted in self.compare():
                self.assertEqual(shown, wanted, f"{theme}: {what}")

    def test_dark_theme_changes_every_colour_used(self):
        self.open("light")
        light = [wanted for _, _, wanted in self.compare()]
        self.open("dark")
        dark = [wanted for _, _, wanted in self.compare()]
        self.assertEqual([u for u, a, b in zip(USES, light, dark) if a == b], [])

    def test_text_is_easy_to_read_in_both_themes(self):
        for theme in ("light", "dark"):
            self.open(theme)
            pairs = self.page.js(RESOLVE + """const out = arguments[0].map(([fg, bg]) => [resolve(fg, "color"), resolve(bg, "backgroundColor")]);
                probe.remove(); return out;""", READ_ON)
            for (fg, bg), (shown, under) in zip(READ_ON, pairs):
                self.assertGreaterEqual(round(contrast(shown, under), 2), 4.5, f"{theme}: {fg} on {bg} ({shown} on {under})")

    def test_interface_is_black_and_white(self):
        # Colour is left for what carries meaning: code, text coloured in a note, the status of a task, and red for delete.
        greys = ["--page", "--side", "--line", "--text", "--muted", "--selected", "--ring", "--button", "--button-hover",
                 "--primary", "--primary-hover", "--primary-border", "--on-primary", "--tab-line", "--found", "--link",
                 "--done", "--on-done", "--on-danger", "--chip", "--chip-hot"]
        for theme in ("light", "dark"):
            self.open(theme)
            shown = self.page.js(RESOLVE + """const out = arguments[0].map((name) => resolve(name, "color"));
                probe.remove(); return out;""", greys)
            tinted = {name: rgb for name, rgb in zip(greys, shown) if len(set(re.findall(r"\d+", rgb)[:3])) != 1}
            self.assertEqual(tinted, {}, theme)
            # Checkboxes the browser draws follow the theme too, not its default blue.
            self.assertEqual(self.page.js("return getComputedStyle(document.documentElement).accentColor"),
                             shown[greys.index("--primary")], theme)

    def test_note_text_size(self):
        self.open("light")
        sizes = self.page.js("""return ["#body", "#body pre"].map((s) => getComputedStyle(document.querySelector(s)).fontSize)""")
        self.assertEqual(sizes, ["15px", "12px"])

    def test_chosen_task_view_is_only_underlined(self):
        self.open("light")
        chosen, other = (self.page.js(f"""const s = getComputedStyle(document.querySelector(".tasks-views [aria-pressed='{p}']"));
            return [s.backgroundColor, s.boxShadow, s.borderBottomColor, s.borderTopWidth]""") for p in ("true", "false"))
        self.assertEqual(chosen[:2], ["rgba(0, 0, 0, 0)", "none"])
        self.assertEqual(other[2:], ["rgba(0, 0, 0, 0)", "0px"])

    def test_corners_are_sharp(self):
        self.open("light")
        corners = self.page.js("""return ["#new-note", "#search", "#tasks-clear", ".code-block", ".status-todo", ".priority-high"].map(
            (s) => [s, getComputedStyle(document.querySelector(s)).borderTopLeftRadius])""")
        for selector, radius in corners:
            self.assertEqual(radius, "3px", selector)

    def test_icons_are_rounded(self):
        # Rounded: lines of 2px or more with round ends and joins, and boxes with rounded corners.
        self.open("light")
        lines = self.page.js("""return [...document.querySelectorAll('svg[stroke="currentColor"]')]
            .filter((s) => !s.closest('[aria-label="Line width"]'))  // these show each width, so they differ on purpose
            .map((s) =>
            [s.closest("[id]")?.id || s.parentElement.className, s.getAttribute("stroke-width"), s.getAttribute("stroke-linecap"), s.getAttribute("stroke-linejoin")])""")
        self.assertGreater(len(lines), 20)
        for where, width, cap, join in lines:
            self.assertGreaterEqual(float(width), 2, where)
            self.assertEqual(cap, "round", where)
            self.assertIn(join, ("round", None), where)
        boxes = self.page.js("""return ["#calendar-button", "#backup", "#trash", "#draw", ".folder-icon"].map((s) =>
            [s, !!document.querySelector(s).querySelector("rect[rx], path[d*='a']")])""")
        for selector, rounded in boxes:
            self.assertTrue(rounded, selector)
        # Icons drawn by scripts, some only when their panel opens.
        for name in ("index.html", "app.js", "tasks.js", "editor.js", "draw.js"):
            self.assertNotIn('stroke-width="1.75"', (ROOT / name).read_text(), name)

    def test_bundled_fonts(self):
        self.open("light")
        families = self.page.js("""return ["body", "#body", "#body pre code", "#title", ".brand h1", "#body h2", "#tasks-heading"].map(
            (s) => getComputedStyle(document.querySelector(s)).fontFamily)""")
        self.assertEqual([f.split(",")[0].strip('"') for f in families],
                         ["IBM Plex Sans", "Source Serif 4", "IBM Plex Mono", "Newsreader", "Newsreader", "Newsreader", "Newsreader"])
        loaded = self.page.js("""return document.fonts.ready.then(() => Promise.all(arguments[0].map((f) => document.fonts.load(f))))
            .then(() => arguments[0].map((f) => [f, document.fonts.check(f)]))""",
            ['400 16px "IBM Plex Sans"', '600 16px "IBM Plex Sans"', 'italic 400 16px "IBM Plex Sans"',
             '400 16px "Source Serif 4"', '600 16px "Source Serif 4"', 'italic 400 16px "Source Serif 4"',
             '400 16px "IBM Plex Mono"', '600 16px "Newsreader"'])
        for font, ok in loaded:
            self.assertTrue(ok, font)
        # Every font is a file of the project, never from another site, and its licence comes with it.
        css = (ROOT / "style.css").read_text()
        urls = re.findall(r"url\(\"?([^\")]+)", css)
        self.assertTrue(urls)
        for url in urls:
            self.assertTrue((ROOT / url).is_file(), url)
        self.assertTrue((ROOT / "fonts/LICENSE.txt").is_file())


if __name__ == "__main__":
    unittest.main()
