import json
import shutil
import unittest

from firefox import BACKSPACE, CTRL, DOWN, END, ENTER, ESCAPE, HOME, RIGHT, ROOT, Handler, shared_page

CHECKS = 95
STORED = """return Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:note:")).map((k) => localStorage[k])"""


class App(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()

    def start(self, *bodies, deleted=False, title=None):
        """Opens the app with these notes (n0, n1, ...) and shows the first. A title is stored only if given, as older notes had."""
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); arguments[0].forEach((body, i) => {
            localStorage["plain-notes:note:n" + i] = JSON.stringify({ id: "n" + i, ...(arguments[2] === null ? {} : { title: arguments[2] }), body,
              folderId: null, pinned: false, created: 1, updated: 1, deleted: arguments[1], files: [] }); })""", bodies, deleted, title)
        self.page.open("/index.html" + ("#n0" if bodies else ""))

    def bodies(self):
        return [json.loads(note)["body"] for note in self.page.js(STORED)]

    def search(self, words):
        """Searches for these words, which lists the notes that have them."""
        self.page.click("#search")
        self.page.js("const s = document.querySelector('#search'); s.value = ''; s.dispatchEvent(new Event('input'))")
        self.page.type(words)

    def test_app_checks(self):
        self.page.open("/tests/app-checks.html")
        self.page.wait("return Boolean(window.report)", 60)
        report = self.page.js("return window.report")
        self.assertEqual([line for line in report if line.startswith("FAIL")], [])
        self.assertEqual(sum(line.startswith("PASS") for line in report), CHECKS)

    def test_no_red_spelling_lines_under_words(self):
        self.start("a wrod with a typo\n```\nx\n```")
        look = """return [...document.querySelectorAll(arguments[0])].map((e) => e.spellcheck)"""
        for selector in ("#body .ProseMirror", "#search", "#cal-text", "#edit-text", "#edit-notes", "#folder-name", ".code-block code"):
            found = self.page.js(look, selector)
            self.assertTrue(found, selector)
            self.assertEqual(set(found), {False}, selector)

    def test_enter_formats_and_saves(self):
        self.start()
        self.page.new_note()
        self.page.type("`a`" + ENTER)
        self.assertEqual(self.page.js("return document.querySelector('#body .code-inline')?.textContent"), "a")
        self.assertEqual(self.bodies(), ["`a`\n"])

    def test_headings_and_lists_in_the_app(self):
        self.start()
        self.page.new_note()
        self.page.type("# Plan" + ENTER + "- milk" + ENTER + "eggs")
        self.assertEqual(self.bodies(), ["# Plan\n- milk\n- eggs"])
        self.search("milk")
        self.assertIn("Planmilk eggs", self.page.js("return document.querySelector('#list').textContent"))

    def test_folder_buttons_on_a_touch_screen(self):
        self.start()
        self.page.js("""localStorage["plain-notes:folders"] = JSON.stringify([{ id: "a", name: "A very long folder name that goes on and on" }])""")
        self.page.open("/tests/blank.html")
        self.page.touch(True)
        try:
            self.page.open("/index.html")
            self.assertTrue(self.page.js("return matchMedia('(hover: none)').matches"))
            shown, name_end, buttons_start = self.page.js("""const box = (s) => document.querySelector(s).getBoundingClientRect();
                return [[...document.querySelectorAll(".folder-kebab")].map((b) => getComputedStyle(b).opacity),
                        box("[data-key=a] .name").right, box(".folder-kebab").left]""")
            self.assertEqual(shown, ["1"])
            self.assertLessEqual(name_end, buttons_start, "the name stops before the kebab")
        finally:
            self.page.touch(False)

    def test_touch_screen_sizes(self):
        self.start()
        self.page.open("/tests/blank.html")
        self.page.touch(True)
        try:
            self.page.open("/index.html")
            sizes = self.page.js("""const s = (q) => getComputedStyle(document.querySelector(q));
                return [s("#search").fontSize, s("#search").minHeight, s(".view").minHeight, s(".add-folder").minHeight]""")
            # 16px text, or iPhones zoom in on the search box; rows tall enough to tap
            self.assertEqual(sizes, ["16px", "36px", "40px", "40px"])
        finally:
            self.page.touch(False)

    def test_kebab_shows_only_on_its_folder(self):
        self.start()
        self.page.js("""localStorage["plain-notes:folders"] = JSON.stringify([{ id: "a", name: "A" }, { id: "b", name: "B" }])""")
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")
        look = """return [...document.querySelectorAll(".folder-kebab")].map((k) => getComputedStyle(k).opacity)"""
        at = lambda selector: self.page.js("""const r = document.querySelector(arguments[0]).getBoundingClientRect();
            return [r.x + r.width / 2, r.y + r.height / 2]""", selector)
        self.page.move(*at("#search"))
        self.assertEqual(self.page.js(look), ["0", "0"])
        self.page.move(*at("[data-key=a]"))
        self.assertEqual(self.page.js(look), ["1", "0"])
        self.page.move(*at("[data-key='kebab:a']"))
        self.assertEqual(self.page.js(look), ["1", "0"])
        self.assertEqual(self.page.js("return getComputedStyle(document.querySelector('.folder-kebab')).backgroundColor"), "rgba(0, 0, 0, 0)")
        self.page.click("[data-key='kebab:a']")
        self.page.move(*at("#search"))
        self.assertEqual(self.page.js(look), ["1", "0"], "stays while its menu is open")
        self.page.press("\ue004")  # Tab: closes the menu and moves on from the kebab
        self.page.js("document.querySelector(\"[data-key='kebab:b']\").focus({ focusVisible: true })")
        self.assertEqual(self.page.js(look), ["0", "1"], "keyboard focus shows it")

    def test_search_highlights_words(self):
        body = "Steps\nstart " + "filler " * 60 + "then Deploy it with `deploy now` (a.b)\n```\nkubectl deploy\n```"
        self.start(body, "other")
        marks = lambda where: self.page.js("return [...document.querySelectorAll(arguments[0])].map((m) => m.textContent)", where)
        search = lambda text: self.page.js("""const s = document.querySelector("#search"); s.value = arguments[0];
            s.dispatchEvent(new Event("input"))""", text)
        search("deploy steps")
        self.assertEqual(marks("#list .note-title mark"), ["Steps"])
        self.assertEqual(marks("#list .note-preview mark"), ["Deploy", "deploy", "deploy"], "the preview moves to the words")
        self.assertEqual(marks("#body .found"), ["Steps", "Deploy", "deploy", "deploy"])
        search("a.b <")
        self.assertEqual(marks("#list mark, #body .found"), ["a.b"], "taken literally, and only in the open note")
        search("a.b")
        self.assertEqual(marks("#body .found"), ["a.b"])
        self.page.click("#body p")
        self.page.type("a.b ")
        self.assertEqual(marks("#body .found"), ["a.b", "a.b"], "keeps up with typing")
        search("")
        self.assertEqual(marks("#list mark, #body .found"), [])
        self.assertIn(body, [text.replace("a.b ", "", 1).rstrip("\n") for text in self.bodies()], "highlights are never saved")

    def test_search_shows_matching_file_name(self):
        self.start("text")
        self.page.js("""const k = "plain-notes:note:n0", n = JSON.parse(localStorage[k]);
            n.files = [{ id: "f", name: "Budget.pdf", type: "", size: 1 }]; localStorage[k] = JSON.stringify(n)""")
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")
        self.page.click("#search")
        self.page.type("budget")
        self.assertEqual(self.page.js("return document.querySelector('#list .note-meta mark')?.textContent"), "Budget")

    def test_link_name_goes_to_its_own_note(self):
        self.start("see https://a.b", "two")
        self.page.click("#body .link")
        self.page.click(".link-box input")
        self.page.type("Docs")
        self.search("two")
        self.page.click("#list a[href='#n1']")
        self.page.wait("return document.querySelector('#body').textContent === 'two'")
        self.assertEqual(sorted(self.bodies()), ["see [Docs](https://a.b)", "two"])
        self.search("see")
        self.assertIn("see Docs", self.page.js("return document.querySelector('#list').textContent"))
        self.assertTrue(self.page.js("return document.querySelector('.link-box').hidden"))

    def open_with_folders(self, inside):
        """Reopens the app with folders A (a) and B (b), and the notes named in inside moved to the folder given there."""
        self.page.js("""localStorage["plain-notes:folders"] = JSON.stringify([{ id: "a", name: "A" }, { id: "b", name: "B" }]);
            for (const [id, changes] of Object.entries(arguments[0])) {
              const k = "plain-notes:note:" + id; localStorage[k] = JSON.stringify({ ...JSON.parse(localStorage[k]), ...changes });
            }""", inside)
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")

    def stored(self):
        return {n["id"]: n for n in map(json.loads, self.page.js(STORED))}

    def test_folder_opens_its_one_note(self):
        self.start("one", "two")
        self.open_with_folders({"n1": {"folderId": "a"}})
        self.page.click("[data-key=a]")
        self.page.wait("return location.hash === '#n1' && document.querySelector('#body').textContent === 'two'")
        self.assertTrue(self.page.js("return document.querySelector('#list-pane').hidden"))
        self.page.click("[data-key=b]")
        self.page.wait("return document.activeElement.closest('#body') !== null")  # an empty folder starts its note
        self.page.type("Plan")
        self.page.click("[data-key=a]")
        self.page.click("[data-key=b]")
        self.page.wait("return document.querySelector('#body').textContent === 'Plan'")
        # New note asks for a name and makes a folder of that name for it.
        self.page.new_note("C")
        self.page.type("Fresh")
        made = self.page.js("return JSON.parse(localStorage['plain-notes:folders']).find((f) => f.name === 'C')?.id")
        self.assertIsNotNone(made)
        self.assertEqual({n["body"]: n["folderId"] for n in self.stored().values()}, {"one": None, "two": "a", "Plan": "b", "Fresh": made})

    def test_notes_of_a_folder_are_joined_into_one(self):
        self.start("one ```open", "two", "three")
        self.open_with_folders({"n0": {"folderId": "a"}, "n1": {"folderId": "a", "created": 2}, "n2": {"folderId": "a", "created": 3}})
        joined = "one ```open\n```\n\n# T1\ntwo\n\n# T2\nthree"
        for again in range(2):
            notes = self.stored()
            self.assertEqual((notes["n0"]["body"], notes["n0"]["folderId"], notes["n0"]["deleted"]), (joined, "a", False))
            self.assertEqual([(notes[i]["deleted"], notes[i]["folderId"], notes[i]["body"]) for i in ("n1", "n2")],
                             [(True, None, "two"), (True, None, "three")])
            # Back in the folder, as another device may put it: not added twice.
            self.open_with_folders({"n1": {"folderId": "a", "deleted": False}})

    def test_restored_note_does_not_join_a_taken_folder(self):
        self.start("one", "two")
        self.open_with_folders({"n0": {"folderId": "a"}, "n1": {"folderId": "a", "deleted": True}})
        self.page.click("[data-key=trash]")
        self.page.click("#list a[href='#n1']")
        self.page.click("#restore")
        self.assertEqual((self.stored()["n1"]["deleted"], self.stored()["n1"]["folderId"]), (False, None))

    def test_no_done_button(self):
        self.start("`a`")
        self.assertEqual(self.page.js("return document.querySelectorAll('#done, #view, #body textarea').length"), 0)

    def test_other_tab_updates_open_note(self):
        self.start("old")
        self.page.js("""const frame = document.createElement("iframe"); frame.src = "/tests/blank.html"; document.body.append(frame);
            frame.onload = () => { const s = frame.contentWindow.localStorage, k = "plain-notes:note:n0";
              s[k] = JSON.stringify({ ...JSON.parse(s[k]), body: "new `x`" }); }""")
        self.page.wait("return document.querySelector('#body').textContent.includes('new x')")

    def test_trash_is_read_only_and_copies(self):
        self.start("```\na\n```", deleted=True)
        self.page.click("#body pre")
        self.page.type("X")
        self.assertEqual(self.bodies(), ["```\na\n```"])
        self.page.click("#body .copy-code")
        self.page.wait("return document.querySelector('#body .copy-code').title === 'Copied'")

    def paste_image(self):
        self.page.js("""const canvas = document.createElement("canvas"); canvas.width = 300; canvas.height = 120;
            const c = canvas.getContext("2d"); c.fillStyle = "teal"; c.fillRect(0, 0, 300, 120);
            canvas.toBlob((blob) => {
              const e = new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: new DataTransfer() });
              e.clipboardData.items.add(new File([blob], "image.png", { type: "image/png" }));
              document.querySelector("#body [role=textbox]").dispatchEvent(e); });""")
        self.page.wait("return document.querySelector('#body .file img')?.naturalWidth === 300")

    def files(self):
        return [file["name"] for note in self.page.js(STORED) for file in json.loads(note)["files"]]

    def test_pasted_image_goes_in_the_text(self):
        self.start("one two")
        self.page.click("#body p", 1, 8)
        self.page.press(HOME)
        self.page.type(RIGHT * 4)
        self.paste_image()
        self.page.type("x")
        body, = self.bodies()
        self.assertRegex(body, r"^one \n\{file:[a-z0-9]+\}\nxtwo$")
        self.assertEqual(self.files(), ["image.png"])
        # It is still there after a reload, with the text around it.
        self.page.open("/tests/blank.html")
        self.page.open("/index.html#n0")
        self.page.wait("return document.querySelector('#body .file img')?.naturalWidth === 300")
        self.search("one")
        self.assertIn("one", self.page.js("return document.querySelector('#list').textContent"))
        self.assertNotIn("{file", self.page.js("return document.querySelector('#list').textContent"))

    def test_image_is_removed_by_backspace_and_undone(self):
        self.start("one")
        self.page.click("#body p", 1, 8)
        self.page.press(END)
        self.paste_image()
        body, = self.bodies()
        self.page.type(BACKSPACE * 2)
        self.page.wait("return !document.querySelector('#body .file')")
        self.assertEqual(self.files(), [])
        for _ in range(3):
            self.page.press(CTRL, "z")
            if self.bodies() == [body]:
                break
        self.assertEqual((self.bodies(), self.files()), ([body], ["image.png"]))
        self.page.wait("return document.querySelector('#body .file img')?.naturalWidth === 300")

    def test_image_is_cut_to_another_note(self):
        self.start("", "two")
        self.page.click("#body p", 1, 8)
        self.paste_image()
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "x")
        self.search("two")
        self.page.click("#list a[href='#n1']")
        self.page.wait("return document.querySelector('#body').textContent === 'two'")
        self.page.click("#body p", 1, 8)
        self.page.press(CTRL, "v")
        self.page.wait("return document.querySelector('#body .file img')?.naturalWidth === 300")
        self.assertEqual(self.files(), ["image.png"])

    def test_files_of_older_notes_show_after_the_text(self):
        self.start("text")
        self.page.js("""const k = "plain-notes:note:n0", n = JSON.parse(localStorage[k]);
            n.files = [{ id: "f", name: "Budget.pdf", type: "", size: 1 }]; localStorage[k] = JSON.stringify(n)""")
        self.page.open("/tests/blank.html")
        self.page.open("/index.html#n0")
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#body p')].map((p) => p.textContent)"), ["text", "Budget.pdf1 B"])
        self.assertEqual(self.bodies(), ["text"], "only looking changes nothing")
        self.page.click("#body p", 1, 8)
        self.page.type("a")
        self.assertIn("\n{file:f}", self.bodies()[0])
        self.assertEqual(self.files(), ["Budget.pdf"])

    def test_opening_old_notes_does_not_rewrite_them(self):
        self.start("``a``\n```x```", "- b")
        before = self.page.js(STORED)
        self.page.click("#body")
        for note, word in (("n1", "b"), ("n0", "x")):
            self.search(word)
            self.page.click(f"#list a[href='#{note}']")
            self.page.wait(f"return location.hash === '#{note}'")
        self.page.click("#search")
        self.assertEqual(self.page.js(STORED), before)

    def test_no_title_box_and_old_titles_become_the_first_line(self):
        self.start("map", title="T0")
        self.assertIsNone(self.page.js("return document.querySelector('#title')"))
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#body h2')].map((h) => h.textContent)"), ["T0"])
        self.assertEqual(self.bodies(), ["map"], "not rewritten just by opening")
        self.page.click("#body p")
        self.page.press(END)
        self.page.type("s")
        self.page.wait("return JSON.parse(localStorage['plain-notes:note:n0']).body === '# T0\\nmaps'")
        self.assertNotIn("title", json.loads(self.page.js(STORED)[0]))
        self.search("maps")
        self.assertEqual(self.page.js("return document.querySelector('#list .note-title')?.textContent"), "T0")
        self.page.new_note()  # waits until a new note starts in its text

    def test_switching_notes_keeps_each_text(self):
        self.start("one", "two")
        self.page.click("#body p")
        self.page.type("`x`")
        self.search("two")
        self.page.click("#list a[href='#n1']")
        self.page.wait("return document.querySelector('#body').textContent === 'two'")
        texts = sorted(self.bodies())
        self.assertEqual(len(texts[0]), 6)
        self.assertEqual(texts[1], "two")

    def test_editor_missing(self):
        Handler.blocked = {"/vendor/prosemirror.js"}
        try:
            self.start("keep `me`")
            self.assertIn("editor could not load", self.page.js("return document.querySelector('#problem').textContent"))
            self.assertFalse(self.page.js("return document.querySelector('#problem').hidden"))
            self.page.click("#body")
            self.page.type("X")
            self.assertEqual(self.bodies(), ["keep `me`"])
        finally:
            Handler.blocked = set()

    def test_opens_from_disk(self):
        copy = self.page.folder / "app"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".*", "tests", "docs"))
        self.page.open(f"file://{copy}/index.html")
        self.page.new_note()
        self.page.type("`a`" + ENTER)
        self.assertEqual(self.page.js("return document.querySelector('#body .code-inline')?.textContent"), "a")

    def test_colour_menu(self):
        self.start("one two")
        self.page.click("#body p", 5, 10)
        self.page.press(CTRL, "a")
        self.page.click("#colour")
        self.assertEqual(self.page.js("return document.querySelector('#colour-menu [aria-checked=true]').textContent"), "No colour")
        self.page.click("#colour-menu [data-colour=red]")
        self.assertEqual(self.bodies(), ["{red}one two{/red}"])
        self.assertTrue(self.page.js("return document.querySelector('#colour-menu').hidden && document.activeElement.classList.contains('ProseMirror')"))
        # With the keyboard.
        self.page.js("document.getElementById('colour').focus()")
        self.page.type(ENTER)
        self.assertEqual(self.page.js("return document.activeElement.dataset.colour"), "red")
        self.page.type(DOWN + ENTER)
        self.assertEqual(self.bodies(), ["{orange}one two{/orange}"])
        # Escape closes it, and the colour's name is not found by search.
        self.page.click("#colour")
        self.page.type(ESCAPE)
        self.assertTrue(self.page.js("return document.querySelector('#colour-menu').hidden"))
        self.page.click("#search")
        self.page.type("orange")
        self.assertEqual(self.page.js("return document.querySelectorAll('#list li').length"), 0)
        # The list shows the text without its colour marks.
        self.search("one")
        self.assertIn("one two", self.page.js("return document.querySelector('#list').textContent"))

    def test_no_colour_button_in_trash(self):
        self.start("one", deleted=True)
        self.assertTrue(self.page.js("return document.querySelector('#colour').hidden"))

    def test_no_all_notes_and_search_finds_every_note(self):
        self.start("one", "two")
        self.open_with_folders({"n1": {"folderId": "a"}})
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#views .view')].map((b) => b.dataset.key)"), ["a", "b", "trash"])
        look = """const pane = document.querySelector("#list-pane");
            return pane.hidden ? null : [...pane.querySelectorAll(".note-title")].map((n) => n.textContent).sort()"""
        self.assertIsNone(self.page.js(look), "no list at the start")
        # A note in no folder is still found by search.
        self.page.click("#search")
        self.page.type("o")
        self.assertEqual(self.page.js(look), ["one", "two"])


class Backup(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()

    def open_app(self):
        self.page.open("/index.html")
        self.page.js("""window.downloads = []; const make = URL.createObjectURL;
            URL.createObjectURL = (blob) => { downloads.push(blob); return make.call(URL, blob); };
            HTMLAnchorElement.prototype.click = function () { if (!this.download) location.href = this.href; else window.lastName = this.download; };""")

    def wipe(self):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); window.wiped = false; const q = indexedDB.deleteDatabase("plain-notes");
            q.onsuccess = q.onerror = q.onblocked = () => { window.wiped = true; };""")
        self.page.wait("return window.wiped")

    def make_backup(self):
        self.page.click("#backup")
        self.page.click("#backup-download")
        self.page.wait("return downloads.length === 1")
        self.page.js("""window.saved = null; const r = new FileReader(); r.onload = () => { window.saved = r.result; }; r.readAsDataURL(downloads[0])""")
        return self.page.wait("return window.saved")

    def restore(self, data_url):
        self.page.click("#backup")
        self.page.js("""fetch(arguments[0]).then((r) => r.blob()).then((blob) => {
            const input = document.querySelector("#backup-input"), data = new DataTransfer();
            data.items.add(new File([blob], "notes-backup.notesbackup")); input.files = data.files;
            input.dispatchEvent(new Event("change")); })""", data_url)

    def test_everything_comes_back_in_an_empty_browser(self):
        self.wipe()
        self.page.js("""localStorage["plain-notes:folders"] = JSON.stringify([{ id: "f", name: "Work" }]);
            localStorage["plain-notes:task:t"] = JSON.stringify({ id: "t", text: "Pay", created: 1, updated: 1 });
            localStorage["plain-notes:note:n"] = JSON.stringify({ id: "n", title: "Trip", body: "map {file:img1}", folderId: "f", pinned: true,
              created: 1, updated: 1, deleted: false, files: [{ id: "img1", name: "map.png", type: "image/png", size: 3 }] });
            localStorage["plain-notes:note:gone"] = JSON.stringify({ id: "gone", title: "Old", body: "", folderId: null, pinned: false,
              created: 1, updated: 1, deleted: true, files: [] });
            window.put = false; const q = indexedDB.open("plain-notes", 1); q.onupgradeneeded = () => q.result.createObjectStore("files");
            q.onsuccess = () => { const t = q.result.transaction("files", "readwrite"); t.objectStore("files").put(new Blob(["PNG"], { type: "image/png" }), "img1");
              t.oncomplete = () => { q.result.close(); window.put = true; }; };""")
        self.page.wait("return window.put")
        self.open_app()
        backup = self.make_backup()
        self.assertRegex(self.page.js("return window.lastName"), r"^notes-backup-\d{4}-\d\d-\d\d\.notesbackup$")
        self.assertIn("Last downloaded", self.page.js("return document.querySelector('#backup-when').textContent"))

        self.wipe()
        self.open_app()
        self.restore(backup)
        self.page.wait("return !document.querySelector('#backup-dialog').open")
        self.assertEqual(self.page.js("return document.querySelector('#toast-text').textContent"), "Restored 2 notes, 1 task.")
        self.assertEqual(sorted(json.loads(n)["body"] for n in self.page.js(STORED)), ["# Old", "# Trip\nmap {file:img1}"])
        self.assertEqual(json.loads(self.page.js("return localStorage['plain-notes:folders']")), [{"id": "f", "name": "Work"}])
        self.assertTrue(self.page.js("return Boolean(localStorage['plain-notes:task:t'])"))
        self.page.js("location.hash = 'n'")
        self.page.wait("return document.querySelector('#body .file')?.title === 'map.png'")
        self.page.js("""window.back = null; window.eval("readFile")("img1").then((b) => b.text()).then((t) => { window.back = t; })""")
        self.assertEqual(self.page.wait("return window.back"), "PNG")

        # Again: nothing new. Then a note changed here: the backup's comes back beside it.
        self.restore(backup)
        self.page.wait("return document.querySelector('#backup-when').textContent === 'Restoring…' || !document.querySelector('#backup-dialog').open")
        self.page.wait("return document.querySelector('#toast-text').textContent === 'Everything in the backup is already here.'")
        self.page.click("#body p")
        self.page.type("!")
        self.restore(backup)
        self.page.wait("return document.querySelector('#toast-text').textContent === 'Restored 1 copy of a changed note.'")
        self.assertEqual(sorted(json.loads(n)["body"].split("\n")[0] for n in self.page.js(STORED)), ["# Old", "# Trip", "# Trip (from backup)"])

    def test_reminders_are_in_the_backup(self):
        self.wipe()
        self.page.js("""localStorage["plain-notes:reminder:r"] = JSON.stringify({ id: "r", text: "Dentist", date: "2026-03-18", time: "15:00",
              done: true, snoozed: 0, created: 1, updated: 1 });
            localStorage["plain-notes:reminder:bad"] = JSON.stringify({ id: "bad", text: "", date: "2026-03-18", time: "15:00" })""")
        self.open_app()
        backup = self.make_backup()
        self.wipe()
        self.open_app()
        self.restore(backup)
        self.page.wait("return document.querySelector('#toast-text').textContent === 'Restored 1 reminder.'")
        self.assertEqual(json.loads(self.page.js("return localStorage['plain-notes:reminder:r']"))["done"], True)
        self.assertIsNone(self.page.js("return localStorage['plain-notes:reminder:bad']"))
        self.page.js("""const r = JSON.parse(localStorage["plain-notes:reminder:r"]); r.done = false; localStorage["plain-notes:reminder:r"] = JSON.stringify(r)""")
        self.open_app()
        self.restore(backup)
        self.page.wait("return document.querySelector('#toast-text').textContent === 'Everything in the backup is already here.'")
        self.assertEqual(json.loads(self.page.js("return localStorage['plain-notes:reminder:r']"))["done"], False, "what is here stays")

    def test_other_files_are_refused(self):
        self.wipe()
        self.open_app()
        self.restore("data:text/plain,hello")
        self.page.wait("return document.querySelector('#backup-when').textContent === 'That is not a backup from this app.'")
        self.assertEqual(self.page.js(STORED), [])
