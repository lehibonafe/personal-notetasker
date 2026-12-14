import json
import unittest

from firefox import ENTER, ROOT, shared_page


class Highlight(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()

    def tokens(self, language, code):
        """The coloured pieces of a box of code, as "kind words"."""
        self.page.open("/tests/blank.html")
        source = (ROOT / "highlight.js").read_text(encoding="utf-8")
        return self.page.js(source + """
            return highlightCode(arguments[0], arguments[1]).map(({ kind, from, to }) => kind + " " + arguments[1].slice(from, to));""",
            language, code)

    def test_shell_commands(self):
        self.assertEqual(self.tokens("bash", '# undo it\nkubectl rollout undo deploy/api --to-revision=2 && echo "done $USER"'),
                         ["comment # undo it", "command kubectl", "flag --to-revision", "number 2", "command echo", 'string "done $USER"'])
        self.assertEqual(self.tokens("sh", "$ sudo apt install -y git | grep $HOME\nif true; then ls; fi"),
                         ["command sudo", "command apt", "flag -y", "command grep", "variable $HOME",
                          "keyword if", "command true", "keyword then", "command ls", "keyword fi"])

    def test_a_continued_line_or_a_setting_is_not_a_command(self):
        self.assertEqual(self.tokens("bash", "docker run \\\n  nginx\nPORT=80 npm start"),
                         ["command docker", "number 80", "command npm"])

    def test_an_apostrophe_does_not_colour_the_rest(self):
        self.assertEqual(self.tokens("bash", "echo don't\nls"), ["command echo", "command ls"])

    def test_javascript_python_and_sql(self):
        self.assertEqual(self.tokens("js", "const n = 42; // why\nreturn `a ${n}` + 'b';"),
                         ["keyword const", "number 42", "comment // why", "keyword return", "string `a ${n}`", "string 'b'"])
        self.assertEqual(self.tokens("python", 'def f(x):\n    return "#no" + str(1.5)  # yes'),
                         ["keyword def", "keyword return", 'string "#no"', "number 1.5", "comment # yes"])
        self.assertEqual(self.tokens("SQL", "select name FROM users where id = 7 -- one"),
                         ["keyword select", "keyword FROM", "keyword where", "number 7", "comment -- one"])

    def test_data_and_web_languages(self):
        self.assertEqual(self.tokens("json", '{"a": "b", "n": -3, "ok": true}'),
                         ['property "a"', 'string "b"', 'property "n"', "number -3", 'property "ok"', "keyword true"])
        self.assertEqual(self.tokens("yaml", "name: api # x\n- port: 80"),
                         ["property name", "comment # x", "property port", "number 80"])
        self.assertEqual(self.tokens("html", '<a href="x">it\'s</a><!-- c -->'),
                         ["tag <a", "property href", 'string "x"', "tag >", "tag </a", "tag >", "comment <!-- c -->"])
        self.assertEqual(self.tokens("css", "a { color: red; margin: 4px } /* c */"),
                         ["property color", "property margin", "number 4px", "comment /* c */"])

    def test_configuration_languages(self):
        self.assertEqual(self.tokens("nginx", 'server {\n  listen 80; # web\n  root "/var/www";\n  proxy_pass http://$host;\n}'),
                         ["keyword server", "keyword listen", "number 80", "comment # web", "keyword root", 'string "/var/www"',
                          "keyword proxy_pass", "variable $host"])
        self.assertEqual(self.tokens("toml", '[server]\nport = 8080 ; main\nname = "api"\ndebug=true'),
                         ["keyword [server]", "property port", "number 8080", "comment ; main", "property name", 'string "api"',
                          "property debug", "keyword true"])
        self.assertEqual(self.tokens("env", "export API_URL=http://x # dev"), ["property API_URL", "comment # dev"])
        self.assertEqual(self.tokens("dockerfile", "FROM node:20\n# deps\nRUN npm ci --omit=dev\nEXPOSE $PORT 80"),
                         ["keyword FROM", "comment # deps", "keyword RUN", "flag --omit", "keyword EXPOSE", "variable $PORT", "number 80"])

    def test_without_a_language_it_is_guessed_from_the_start(self):
        self.assertEqual(self.tokens("", "git status"), ["command git"])
        self.assertEqual(self.tokens("", '{"a": 1}'), ['property "a"', "number 1"])
        self.assertEqual(self.tokens("", "SELECT 1"), ["keyword SELECT", "number 1"])
        self.assertEqual(self.tokens("", "# site\nserver {\n  listen 80;\n}")[:2], ["comment # site", "keyword server"])
        self.assertEqual(self.tokens("", "FROM node:20")[:1], ["keyword FROM"])
        self.assertEqual(self.tokens("", "[core]\nbare = false")[:2], ["keyword [core]", "property bare"])
        self.assertEqual(self.tokens("", "Remember to call them at 5"), [])
        self.assertEqual(self.tokens("cobol", "git status"), [], "a language it does not know stays plain")

    def test_boxes_in_a_note_are_coloured_and_the_text_is_unchanged(self):
        body = "```bash\ngit push --force\n```\nplain git"
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); localStorage["plain-notes:note:n0"] = JSON.stringify({ id: "n0", body: arguments[0],
            folderId: null, pinned: false, created: 1, updated: 1, deleted: false, files: [] })""", body)
        self.page.open("/index.html#n0")
        look = """return [...document.querySelectorAll("#body [class^='tok-']")].map((s) => s.className + " " + s.textContent)"""
        self.assertEqual(self.page.js(look), ["tok-command git", "tok-flag --force"], "only inside boxes")
        colours = self.page.js("""const code = getComputedStyle(document.querySelector("#body code")).color;
            return ["tok-command", "tok-flag"].map((c) => getComputedStyle(document.querySelector("." + c)).color).concat(code)""")
        self.assertEqual(len(set(colours)), 3, colours)
        stored = "return JSON.parse(localStorage['plain-notes:note:n0']).body"
        self.assertEqual(self.page.js(stored), body)
        self.page.js("""const e = window.eval("noteEditor").view, PM = window.eval("PM"); e.focus();
            e.dispatch(e.state.tr.setSelection(PM.TextSelection.create(e.state.doc, 1 + "git push --force".length)))""")
        self.page.type(" -v")
        self.assertEqual(self.page.js(look), ["tok-command git", "tok-flag --force", "tok-flag -v"])
        self.assertIn("git push --force -v\n", self.page.js(stored))


if __name__ == "__main__":
    unittest.main()
