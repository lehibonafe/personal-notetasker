import json
import unittest

from firefox import shared_page

# notes.js on its own, on a blank page, with a Map standing in for localStorage.
# Files in a body are written {file:id}; filesOf turns them into { id }.
SETUP = """
const map = new Map(Object.entries(arguments[0] || {}));
const storage = {
  get length() { return map.size; },
  key: (i) => [...map.keys()][i] ?? null,
  getItem: (k) => (map.has(k) ? map.get(k) : null),
  setItem: (k, v) => { if (window.full) throw new Error("full"); map.set(k, String(v)); },
  removeItem: (k) => { map.delete(k); },
};
const log = [];
let ids = 0, time = 1000;
window.t = { map, log, tick: () => { time += 1000; } };
window.t.notes = createNoteStore({
  storage,
  clean: (raw) => (raw && typeof raw.id === "string" ? { pinned: false, deleted: false, files: [], ...raw } : null),
  filesOf: (body) => [...body.matchAll(/\\{file:(\\w+)\\}/g)].map(([, id]) => ({ id })),
  newId: () => "new" + ++ids,
  now: () => time,
  onSave: (ok) => log.push(["save", ok]),
  onDrop: (files) => log.push(["drop", files.map((f) => f.id)]),
  onErase: (id, files) => log.push(["erase", id, files.map((f) => f.id)]),
});
"""

KEY = "plain-notes:note:"


def note(id, title="", body="", **more):
    return {"id": id, "title": title, "body": body, "folderId": None, "pinned": False,
            "created": 1, "updated": 1, "deleted": False, "files": [], **more}


class NoteStore(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.page.open("/tests/blank.html")
        self.page.js("""return new Promise((done) => { const s = document.createElement("script");
            s.src = "/notes.js"; s.onload = done; document.head.append(s); })""")

    def start(self, *stored, extra=None):
        self.page.js(SETUP + "t.notes.load()", {**{KEY + n["id"]: json.dumps(n) for n in stored}, **(extra or {})})

    def run_js(self, code):
        return self.page.js(f"const {{ notes, map, log, tick }} = window.t; {code}")

    def stored(self):
        return self.run_js("return Object.fromEntries([...map].filter(([k]) => k.startsWith('plain-notes:note:')).map(([k, v]) => [k.slice(17), JSON.parse(v)]))")

    def log(self):
        return self.run_js("return log.splice(0)")

    def test_loads_only_well_formed_notes(self):
        self.start(note("a", "Alpha"), extra={KEY + "bad": "{not json", KEY + "x": "42", "plain-notes:task:t": json.dumps({"id": "t"})})
        self.assertEqual(self.run_js("return [...notes.values()].map((n) => n.id)"), ["a"])
        self.assertEqual(self.run_js("return notes.get('a').title"), "Alpha")
        self.assertTrue(self.run_js("return notes.has('a') && !notes.has('t')"))

    def test_a_new_note_is_not_stored_until_something_is_typed(self):
        self.start()
        id = self.run_js("return notes.create({ folderId: 'f' }).id")
        self.assertEqual(self.run_js(f"return notes.get('{id}')"),
                         note(id, folderId="f", created=1000, updated=1000))
        self.assertEqual(self.stored(), {})
        self.assertEqual(self.run_js("return notes.saved()"), [])
        self.run_js(f"tick(); notes.edit('{id}', {{ body: 'milk' }})")
        self.assertEqual(self.stored()[id]["body"], "milk")
        self.assertEqual(self.run_js("return notes.saved().map((n) => n.id)"), [id])

    def test_editing_keeps_the_files_in_step_and_reports_dropped_ones(self):
        self.start(note("a", body="{file:p} {file:q}", files=[{"id": "p"}, {"id": "q"}]))
        self.run_js("tick(); notes.edit('a', { title: 'T', body: 'only {file:q} and {file:r}' })")
        saved = self.stored()["a"]
        self.assertEqual((saved["title"], saved["files"], saved["updated"]), ("T", [{"id": "q"}, {"id": "r"}], 2000))
        self.assertEqual(self.log(), [["save", True], ["drop", ["p"]]])

    def test_a_cleared_note_stays_stored_until_it_is_left(self):
        self.start(note("a", "Alpha"), note("b", "Beta"))
        self.run_js("notes.edit('a', { title: '' })")
        self.assertIn("a", self.stored())
        self.assertEqual(sorted(self.run_js("return notes.saved().map((n) => n.id)")), ["a", "b"])
        self.log()
        self.run_js("notes.leave('b'); notes.leave('a')")
        self.assertEqual(list(self.stored()), ["b"])
        self.assertFalse(self.run_js("return notes.has('a')"))
        self.assertEqual(self.log(), [["erase", "a", []]])

    def test_a_blank_note_is_not_thrown_away_while_files_are_being_added_or_in_the_trash(self):
        self.start(note("a"), note("b", deleted=True))
        self.run_js("notes.leave('a', true); notes.leave('b'); notes.leave('nothing')")
        self.assertEqual(sorted(self.stored()), ["a", "b"])

    def test_changing_a_note_keeps_its_time_and_never_writes_an_unstored_blank_one(self):
        self.start(note("a", "Alpha"))
        id = self.run_js("const n = notes.create({}); tick(); notes.change('a', { pinned: true }); notes.change(n.id, { pinned: true }); return n.id")
        self.assertEqual((self.stored()["a"]["pinned"], self.stored()["a"]["updated"]), (True, 1))
        self.assertNotIn(id, self.stored())
        self.assertTrue(self.run_js(f"return notes.get('{id}').pinned"))

    def test_a_copy_is_a_new_unpinned_note(self):
        self.start(note("a", "Alpha", "text", pinned=True))
        copy = self.run_js("return notes.copy(notes.get('a'), 'Alpha (other copy)')")
        self.assertEqual(copy, note("new1", "Alpha (other copy)", "text"))
        self.assertEqual(sorted(self.stored()), ["a", "new1"])
        self.assertTrue(self.stored()["a"]["pinned"])

    def test_a_note_from_elsewhere_replaces_this_one(self):
        self.start(note("a", body="{file:p}", files=[{"id": "p"}]))
        self.log()
        self.run_js("""notes.receive({ ...notes.get('a'), body: 'new', files: [] })""")
        self.assertEqual(self.stored()["a"]["body"], "new")
        self.assertEqual(self.log(), [["save", True], ["drop", ["p"]]])

    def test_rereading_a_key_changed_by_another_tab(self):
        self.start(note("a", "Alpha"))
        self.assertFalse(self.run_js("return notes.reread('plain-notes:task:t')"))
        self.run_js(f"map.set('{KEY}b', JSON.stringify({json.dumps(note('b', 'Beta'))})); map.delete('{KEY}a')")
        self.assertTrue(self.run_js(f"return notes.reread('{KEY}b') && notes.reread('{KEY}a')"))
        self.assertEqual(self.run_js("return [...notes.values()].map((n) => n.title)"), ["Beta"])
        self.assertEqual(self.log(), [], "nothing is written back")

    def test_erasing_reports_the_files_it_held(self):
        self.start(note("a", files=[{"id": "p"}]))
        self.run_js("notes.erase('a')")
        self.assertEqual(self.stored(), {})
        self.assertEqual(self.log(), [["erase", "a", ["p"]]])

    def test_a_failed_write_is_reported(self):
        self.start(note("a", "Alpha"))
        self.run_js("window.full = true; notes.edit('a', { body: 'more' }); window.full = false")
        self.assertEqual(self.log(), [["save", False]])
        self.assertEqual(self.run_js("return notes.get('a').body"), "more", "still applies until the page closes")


if __name__ == "__main__":
    unittest.main()
