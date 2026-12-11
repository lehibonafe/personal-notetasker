import unittest

from firefox import CTRL, ENTER, ESCAPE, shared_page

# A day this many days from today, as a date field writes it.
DAY = """const d = new Date(); d.setDate(d.getDate() + arguments[0]);
return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`"""


class Tasks(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.start()

    def day(self, days):
        return self.page.js(DAY, days)

    def start(self, *tasks):
        """Opens the app with these: (name, due in how many days or None, more)."""
        self.page.open("/tests/blank.html")
        rows = [{"id": f"t{i}", "text": text, "due": None if due is None else self.day(due), "created": i, "updated": i, **(more[0] if more else {})}
                for i, (text, due, *more) in enumerate(tasks)]
        self.page.js("""localStorage.clear(); arguments[0].forEach((t) => { localStorage["plain-notes:task:" + t.id] = JSON.stringify(t); })""", rows)
        self.page.open("/index.html")

    def rows(self):
        return self.page.js("""return [...document.querySelectorAll(".task-table tbody tr")].map((r) => [...r.cells].map((c) =>
            [...c.querySelectorAll(".chip")].map((n) => [...n.childNodes].find((c) => c.nodeType === 3).data).join("+") || c.textContent))""")

    def names(self):
        return [row[0] for row in self.rows()]

    def board(self):
        return self.page.js("""return [...document.querySelectorAll(".task-board section")].map((s) =>
            [s.querySelector("h3").textContent, ...[...s.querySelectorAll(".task-text")].map((n) => n.textContent)])""")

    def stored(self):
        return self.page.js("""return Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:task:")).map((k) => JSON.parse(localStorage[k]))
            .sort((a, b) => a.text < b.text ? -1 : 1)""")

    def choose(self, key, value):
        self.page.js("""const s = document.querySelector(`[data-key="${arguments[0]}"]`); s.focus(); s.value = arguments[1];
            s.dispatchEvent(new Event("change"))""", key, value)

    def set(self, id, value):
        self.page.js("const f = document.getElementById(arguments[0]); f.value = arguments[1]; f.dispatchEvent(new Event('input'))", id, value)

    def test_icons_match_the_notes(self):
        self.start(("A", None, {"status": "todo", "priority": "high"}), ("B", None, {"status": "doing", "priority": "medium"}),
                   ("C", None, {"status": "done", "priority": "low"}), ("D", None))
        for theme in ("light", "dark"):
            self.page.js("document.documentElement.dataset.theme = arguments[0]", theme)
            # The transition on buttons would otherwise still be under way.
            self.page.wait("""const look = (s) => { const c = getComputedStyle(document.querySelector(s)); return c.backgroundColor + c.color; };
                return look("#task-new") === look("#new-note")""")
            colours = self.page.js("""return [...new Set([...document.querySelectorAll(".tasks-pane svg, .folder-icon")]
                .filter((n) => !n.closest("[class*=status-]")).map((n) => getComputedStyle(n).color))]""")
            self.assertEqual(len(colours), 1, colours)
        icons = self.page.js("""return ["status", "priority"].map((f) => [...document.querySelectorAll(".chip")]
            .filter((n) => n.querySelector("select").dataset.key.startsWith(f)).map((n) => n.querySelector("svg")?.innerHTML || ""))""")
        self.assertEqual([len(set(icons[0])), icons[0][0] == icons[0][3]], [3, True], "one icon for each status")
        self.assertEqual([len(set(icons[1])), icons[1][3]], [4, ""], "one for each priority, none without")

    def test_no_quick_add_line(self):
        self.assertIsNone(self.page.js("return document.querySelector('#task-text, #task-form')"))

    def test_new_task_with_everything(self):
        self.page.click("#task-new")
        self.page.type("Goals")
        for id, value in [("edit-due", self.day(1)), ("edit-time", "13:30"), ("edit-status", "doing"), ("edit-priority", "medium"), ("edit-notes", "One\ntwo")]:
            self.set(id, value)
        self.page.click("#edit-form .primary")
        self.assertEqual(self.rows(), [["Goals", "Tomorrow 13:30", "In progress", "Medium", "One\ntwo"]])
        self.assertTrue(self.page.js("return document.activeElement.dataset.key.startsWith('open:')"))
        self.page.click(".task-due")
        self.assertEqual(self.page.js("""return ["text", "due", "time", "status", "priority", "notes"].map((n) => document.getElementById("edit-" + n).value)"""),
                         ["Goals", self.day(1), "13:30", "doing", "medium", "One\ntwo"])

    def test_tasks_from_before_are_kept(self):
        self.start(("a", 1, {"done": False}), ("b", None, {"done": True}))
        self.assertEqual([row[:3] for row in self.rows()], [["a", "Tomorrow", "To Do"], ["b", "", "Done"]])
        self.assertIn("done", self.stored()[0])  # opening does not rewrite them

    def test_late_is_red_unless_done(self):
        self.start(("old", -5), ("did", -1, {"status": "done"}), ("now", 0), ("early", 0, {"time": "00:00"}), ("evening", 0, {"time": "23:59"}), ("later", 2))
        late = self.page.js("return [...document.querySelectorAll('.task')].filter((t) => t.querySelector('.late')).map((t) => t.querySelector('.task-text').textContent)")
        self.assertEqual([name for name in late if name not in ("early", "evening")], ["old"])  # those two depend on the minute
        self.assertIn("early", late + (["early"] if self.page.js("return new Date().toTimeString().startsWith('00:00')") else []))

    def test_sorting(self):
        self.start(("b", 2, {"priority": "low"}), ("a", None, {"priority": "high"}), ("C", 1), ("d", 1, {"time": "09:00", "priority": "medium"}))
        self.assertEqual(self.names(), ["d", "C", "b", "a"])
        self.page.click("[data-key='sort:due']")
        self.assertEqual(self.names(), ["b", "C", "d", "a"])
        self.page.click("[data-key='sort:text']")
        self.assertEqual(self.names(), ["a", "b", "C", "d"])
        self.page.js("document.querySelector('[data-key=\"sort:priority\"]').click()")
        self.assertEqual(self.names(), ["a", "d", "b", "C"])
        self.assertEqual(self.page.js("return document.querySelector('[aria-sort]').textContent"), "Priority↑")

    def test_status_and_priority_in_place(self):
        self.start(("a", None))
        self.choose("status:t0", "done")
        self.choose("priority:t0", "high")
        self.assertEqual(self.rows()[0][2:4], ["Done", "High"])
        self.assertEqual(self.page.js("return document.activeElement.dataset.key"), "priority:t0")
        self.assertFalse(self.page.js("return document.querySelector('#task-dialog').open"))
        self.choose("priority:t0", "")
        self.assertEqual((self.stored()[0]["status"], self.stored()[0]["priority"]), ("done", None))

    def test_board(self):
        self.start(("a", 3), ("b", 1), ("c", None, {"status": "done"}))
        self.page.click("#view-board")
        self.assertEqual(self.board(), [["To Do2", "b", "a"], ["In progress0"], ["Done1", "c"]])
        self.choose("status:t1", "doing")
        self.assertEqual(self.board(), [["To Do1", "a"], ["In progress1", "b"], ["Done1", "c"]])
        self.page.click("[data-key='add:doing']")
        self.page.type("new" + ENTER)
        self.assertEqual(self.board()[1], ["In progress2", "b", "new"])
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")
        self.assertEqual(len(self.board()), 3)

    def test_long_words_stay_in_their_column(self):
        self.start(("a" * 60, None, {"status": "doing", "priority": "medium"}))
        self.page.click("#view-board")
        self.assertTrue(self.page.js("""const right = (s) => document.querySelector(s).getBoundingClientRect().right;
            return right(".card") <= right(".task-board section:nth-child(2)") && [...document.querySelectorAll(".card *")].every((n) => n.getBoundingClientRect().right <= right(".card"))"""))

    def test_cancel_and_empty_name_change_nothing(self):
        self.start(("a", None))
        self.page.click(".task-open")
        self.page.type("zzz" + ESCAPE)
        self.page.click(".task-open")
        self.set("edit-text", "  ")
        self.page.click("#edit-form .primary")
        self.assertTrue(self.page.js("return document.querySelector('#task-dialog').open"))
        self.page.click("#edit-cancel")
        self.assertEqual([task["text"] for task in self.stored()], ["a"])

    def test_change_elsewhere_while_editing(self):
        self.start(("a", None), ("b", None))
        self.page.click(".task-open")
        self.page.press(CTRL, "a")
        self.page.type("mine")
        self.page.js("""const t = { ...JSON.parse(localStorage["plain-notes:task:t0"]), status: "doing" };
            localStorage["plain-notes:task:t0"] = JSON.stringify(t);
            dispatchEvent(new StorageEvent("storage", { key: "plain-notes:task:t0", newValue: JSON.stringify(t) }))""")
        self.page.type(ENTER)
        self.assertEqual([row[:3] for row in self.rows()], [["mine", "", "In progress"], ["b", "", "To Do"]])

    def test_delete_and_clear_done_can_be_undone(self):
        self.start(("a", None), ("b", None, {"status": "done"}), ("c", None, {"status": "done"}))
        self.page.click(".task-open")
        self.page.click("#edit-delete")
        self.assertEqual(self.names(), ["b", "c"])
        self.page.click("#toast-undo")
        self.assertEqual(self.names(), ["a", "b", "c"])
        self.page.click("#tasks-clear")
        self.assertEqual((self.names(), self.page.js("return document.querySelector('#tasks-clear').hidden")), (["a"], True))
        self.page.click("#toast-undo")
        self.assertEqual(len(self.stored()), 3)

    def test_bad_stored_tasks_are_tidied(self):
        self.page.open("/tests/blank.html")
        self.page.js("""const put = (id, t) => { localStorage["plain-notes:task:" + id] = JSON.stringify(t); };
            put("x", { id: "x", text: "  " }); put("y", 5);
            put("z", { id: "z", text: "ok", due: "2026-02-31", time: "25:00", status: "constructor", priority: 3, categories: ["old"], notes: {} });""")
        self.page.open("/index.html")
        self.assertEqual(self.rows(), [["ok", "", "To Do", "–", ""]])

    def panes(self):
        return self.page.js("return ['.sidebar', '.editor-pane', '#tasks-pane', '.tabs'].map((s) => Boolean(document.querySelector(s).offsetParent))")

    def width(self, width):
        self.page.command("WebDriver:SetWindowRect", {"width": width, "height": 900})
        self.page.wait(f"return Math.abs(innerWidth - {width}) < 20")
        self.addCleanup(self.page.command, "WebDriver:SetWindowRect", {"width": 1400, "height": 900})

    def go(self, tab):
        self.page.click(f"#{tab}-tab")
        self.page.wait(f"return document.querySelector('#{tab}-tab').hasAttribute('aria-current')")

    def test_notes_and_tasks_side_by_side_or_wide(self):
        self.page.click("#new-note")
        self.page.type("Note")
        self.page.click("#task-new")
        self.page.type("Task" + ENTER)
        sizes = "return ['.editor-pane', '#tasks-pane'].map((s) => document.querySelector(s).getBoundingClientRect().width)"
        note, tasks = self.page.js(sizes)
        self.assertEqual((note, self.panes()), (tasks, [True, True, True, False]))
        self.page.click("#tasks-widen")
        self.assertEqual(self.page.js(sizes), [0, 2 * tasks])
        self.page.click("#list a")  # the note that is already open
        self.assertEqual(self.page.js(sizes), [note, tasks])
        self.page.click("#tasks-widen")
        self.page.click("#new-note")
        self.assertEqual(self.page.js(sizes), [note, tasks])

    def test_medium_shows_tasks_below_the_note(self):
        self.width(900)
        self.assertEqual(self.panes(), [True, False, True, False])
        self.page.click("#new-note")
        self.page.wait("return document.activeElement.id === 'title'")
        self.assertEqual(self.panes(), [True, True, True, False])

    def test_phone_has_tabs(self):
        self.width(500)
        self.assertEqual(self.panes(), [True, False, False, True])
        self.go("tasks")
        self.assertEqual(self.panes(), [False, False, True, True])
        self.assertTrue(self.page.js("return document.documentElement.scrollWidth <= innerWidth"))
        self.page.press(CTRL, "k")
        self.assertEqual((self.panes(), self.page.js("return document.activeElement.id")), ([True, False, False, True], "search"))
        self.page.click("#new-note")
        self.page.wait("return document.activeElement.id === 'title'")
        self.assertEqual(self.panes(), [False, True, False, False])

