import json
import unittest

from firefox import BACKSPACE, CTRL, ENTER, ESCAPE, shared_page

STORED = """return Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:note:")).map((k) => JSON.parse(localStorage[k]))"""
IN_NOTE = "return document.querySelectorAll('#body .drawing [data-shape]').length"


class Draw(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.page.open("/tests/blank.html")
        self.page.js("localStorage.clear()")
        self.start("text")

    def start(self, body, deleted=False):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage["plain-notes:note:n0"] = JSON.stringify({ id: "n0", title: "T", body: arguments[0], folderId: null,
            pinned: false, created: 1, updated: 1, deleted: arguments[1], files: [] })""", body, deleted)
        self.page.open("/index.html#n0")
        self.page.js("window.errors = []; addEventListener('error', (e) => errors.push(e.message)); addEventListener('unhandledrejection', (e) => errors.push(String(e.reason)))")

    def tearDown(self):
        self.assertEqual(self.page.js("return window.errors || []"), [])
        self.page.js("localStorage.clear()")

    def pointer(self, *steps, kind="mouse", name="mouse"):
        return {"type": "pointer", "id": name, "parameters": {"pointerType": kind}, "actions": list(steps)}

    def drag(self, *points):
        to = lambda x, y: {"type": "pointerMove", "x": x, "y": y, "duration": 5}
        self.page.command("WebDriver:PerformActions", {"actions": [self.pointer(
            to(*points[0]), {"type": "pointerDown", "button": 0}, *[to(*point) for point in points[1:]], {"type": "pointerUp", "button": 0})]})

    def note(self):
        return self.page.js(STORED)[0]

    def in_pad(self):
        """The kind of each shape in the pad."""
        return self.page.js("return document.querySelectorAll('#draw-dialog [data-shape]').length")

    def is_open(self):
        return self.page.js("return document.querySelector('#draw-dialog').open")

    def frame(self):
        return self.page.js("const r = document.querySelector('.pad-frame').getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round)")

    def draw_box(self):
        self.page.click("#draw")
        self.page.type("r")
        self.drag((200, 250), (250, 300), (400, 350))

    def done(self, shapes):
        self.page.click(".pad-done")
        self.page.wait(f"{IN_NOTE} === {shapes}")

    def test_drawing_is_saved_in_the_note(self):
        self.draw_box()
        self.page.type("a")
        self.drag((450, 250), (600, 300))
        self.assertEqual(self.in_pad(), 2)
        self.done(2)
        self.assertRegex(self.note()["body"], r"^text\n\{file:\w+\}\n$")
        self.page.open("/tests/blank.html")
        self.page.open("/index.html#n0")
        self.page.wait(f"{IN_NOTE} === 2")

    def test_changed_drawing_and_undo_in_the_note(self):
        self.draw_box()
        self.done(1)
        first = self.note()["body"]
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#draw-dialog').open")
        self.page.type("l")
        self.drag((100, 600), (300, 600))
        self.done(2)
        self.assertNotEqual(self.note()["body"], first)
        self.assertEqual(len(self.note()["files"]), 1)
        self.page.press(CTRL, "z")
        self.page.wait(f"{IN_NOTE} === 1")
        self.assertEqual(self.note()["body"], first)

    def test_nothing_changed_saves_nothing(self):
        self.page.click("#draw")
        self.page.click(".pad-done")
        self.assertEqual((self.is_open(), self.note()["body"]), (False, "text"))
        self.draw_box()
        self.done(1)
        before = self.note()
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#draw-dialog').open")
        self.page.press(ESCAPE)
        self.assertEqual((self.is_open(), self.note()), (False, before))

    def test_emptied_drawing_leaves_the_note(self):
        self.draw_box()
        self.done(1)
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#draw-dialog').open")
        self.page.press(CTRL, "a")
        self.page.press(BACKSPACE)
        self.done(0)
        self.assertEqual((self.note()["body"], self.note()["files"]), ("text\n\n", []))

    def test_back_while_drawing_keeps_it(self):
        self.page.open("/index.html")
        self.page.click("#new-note")
        self.draw_box()
        self.page.js("history.back()")
        self.page.wait("return !document.querySelector('#draw-dialog').open")
        self.page.wait(STORED.replace("return ", "return (").rstrip() + ").some((n) => n.id !== 'n0' && n.files.length === 1 && /^\\{file:\\w+\\}\\n?$/.test(n.body))")

    def test_back_while_changing_a_drawing_keeps_it(self):
        self.draw_box()
        self.done(1)
        old = self.note()["files"][0]["id"]
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#draw-dialog').open")
        self.page.type("l")
        self.drag((100, 600), (300, 600))
        self.page.js("location.hash = ''")
        self.page.wait(STORED + f"[0].files[0].id !== '{old}'")
        self.assertEqual(self.note()["body"].count("{file:"), 1)
        self.assertNotIn(old, self.note()["body"])
        self.page.js("location.hash = 'n0'")
        self.page.wait(f"{IN_NOTE} === 2")

    def test_failed_save_gives_the_drawing_back(self):
        self.draw_box()
        self.page.js("window.put = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = () => { throw new DOMException('', 'QuotaExceededError') }")
        self.page.click(".pad-done")
        self.page.wait("return document.querySelector('#draw-dialog .problem').textContent.includes('storage is full')")
        self.assertEqual((self.is_open(), self.in_pad()), (True, 1))
        self.page.js("IDBObjectStore.prototype.put = put")
        self.done(1)

    def test_move_resize_undo(self):
        self.draw_box()
        x, y, w, h = self.frame()
        self.drag((300, 300), (350, 340))
        self.assertEqual(self.frame(), [x + 50, y + 40, w, h])
        self.drag((x + 50 + w, y + 40 + h), (x + 150 + w, y + 90 + h))
        self.assertEqual(self.frame(), [x + 50, y + 40, w + 100, h + 50])
        self.page.press(CTRL, "z")
        self.page.press(CTRL, "z")
        self.assertEqual(self.frame(), [x, y, w, h])
        self.page.press(CTRL, "y")
        self.assertEqual(self.frame(), [x + 50, y + 40, w, h])
        self.page.press(CTRL, "d")
        self.assertEqual(self.in_pad(), 2)
        self.page.press(BACKSPACE)
        self.assertEqual(self.in_pad(), 1)

    def test_label_and_text(self):
        self.draw_box()
        self.page.press(ENTER)
        self.page.type("r e <b>")
        self.page.press(ESCAPE)
        self.page.type("t")
        self.drag((600, 400), (600, 400))
        self.page.type("Hi" + ENTER + "you")
        self.done(2)
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#body .drawing tspan')].map((n) => n.textContent)"), ["r e <b>", "Hi", "you"])

    def test_eraser(self):
        self.draw_box()
        self.page.type("e")
        self.drag((180, 300), (200, 300), (220, 300))
        self.assertEqual(self.in_pad(), 0)

    def test_two_fingers_zoom_and_draw_nothing(self):
        self.page.click("#draw")
        # Firefox's own actions only send the first finger.
        self.page.js("""const stage = document.querySelector(".pad-area svg"); stage.setPointerCapture = () => {};
            const send = (type, pointerId, clientX) => stage.dispatchEvent(new PointerEvent(type,
              { pointerId, clientX, clientY: 400, pointerType: "touch", button: type === "pointermove" ? -1 : 0, bubbles: true, cancelable: true }));
            send("pointerdown", 1, 400); send("pointermove", 1, 390); send("pointerdown", 2, 500);
            for (const by of [30, 60, 90]) { send("pointermove", 1, 390 - by); send("pointermove", 2, 500 + by); }
            send("pointerup", 1, 300); send("pointermove", 2, 620); send("pointerup", 2, 620);""")
        self.assertEqual(self.in_pad(), 0)
        self.assertGreater(int(self.page.js("return document.querySelector('.pad-zoom').textContent.slice(0, -1)")), 200)

    def test_trash_does_not_open_the_pad(self):
        self.draw_box()
        self.done(1)
        self.page.click("#trash")
        self.page.js("location.hash = 'n0'")
        self.page.wait(f"{IN_NOTE} === 1")
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#toast-text').textContent.includes('Restore the note')")
        self.assertFalse(self.is_open())

    def test_broken_drawings_are_read_safely(self):
        read = lambda text: self.page.js("return readDrawing(arguments[0])?.map((s) => s.kind) ?? null", text)
        self.assertIsNone(read("x"))
        self.assertIsNone(read("null"))
        look = {"colour": "\"><script>", "width": "9"}
        shapes = [None, {"kind": "script"}, {"kind": "line", "points": [[1, 2], ["a", 3]]}, {"kind": "ellipse", "x": 1, "y": 2, "w": -3, "h": 1},
                  {"kind": "pen", "points": [[1, 2], [3, 4]], **look}]
        self.assertEqual(read(json.dumps({"shapes": shapes})), ["pen"])

    def test_text_replaced_around_a_held_spot_is_kept(self):
        self.page.open("/tests/editor.html")
        for text, at in [("Run `x` now", "end"), ("Run `x` now", 3)]:
            self.page.js("""editor.show("1", "", false); editor.focus();
                editor.view.dispatch(editor.view.state.tr.insertText(arguments[0]));
                if (arguments[1] !== "end") editor.view.dispatch(editor.view.state.tr.setSelection(PM.TextSelection.create(editor.view.state.doc, arguments[1])));
                const spot = editor.holdSpot();
                document.querySelector("#other").focus();
                editor.insertFiles(spot, [{ id: "p", large: true }]); editor.show("2", "", false);""", text, at)
            saved = self.page.js("return changes[changes.length - 1]")
            self.assertEqual(saved.replace("{file:p}", "").replace("\n", ""), text)


class Attached(Draw):
    def saved_drawing(self):
        self.page.wait(f"{IN_NOTE} > 0")
        self.page.js("""window.drawn = null; const note = JSON.parse(localStorage["plain-notes:note:n0"]);
            window.eval("readFile")(note.files[0].id).then((b) => b.text()).then((t) => { window.drawn = JSON.parse(t).shapes; })""")
        return self.page.wait("return window.drawn")

    def two_boxes_and_an_arrow(self):
        self.page.click("#draw")
        self.page.type("r")
        self.drag((200, 250), (300, 350))
        self.page.type("r")
        self.drag((500, 250), (600, 350))
        self.page.type("a")
        self.drag((250, 300), (400, 310), (550, 300))
        self.page.press(ESCAPE)

    def test_arrow_stays_on_moved_box_until_moved_itself(self):
        self.two_boxes_and_an_arrow()
        self.drag((550, 350), (550, 450), (550, 550))  # the second box, by its lower edge, goes down 200
        self.done(3)
        shapes = self.saved_drawing()
        first, second = [s for s in shapes if s["kind"] == "rectangle"]
        arrow = next(s for s in shapes if s["kind"] == "arrow")
        self.assertEqual(second["y"], first["y"] + 200)
        self.assertEqual((arrow["start"], arrow["end"]), (first["id"], second["id"]))
        (x1, y1), (x2, y2) = arrow["points"]
        self.assertTrue(first["x"] + first["w"] < x1 <= first["x"] + first["w"] + 6, x1)
        self.assertTrue(second["x"] - 6 <= x2 < second["x"], x2)
        self.assertGreater(y2, second["y"])
        # Moved on its own, it comes away from both.
        self.page.click("#body .drawing")
        self.page.wait("return document.querySelector('#draw-dialog').open")
        x, y = self.page.js("""const r = document.querySelectorAll('#draw-dialog [data-shape]')[2].getBoundingClientRect();
            return [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]""")
        before = self.note()["files"][0]["id"]
        self.drag((x, y), (x, y + 60), (x, y + 120))
        self.page.click(".pad-done")
        self.page.wait(STORED + f"[0].files[0]?.id !== '{before}'")
        arrow = next(s for s in self.saved_drawing() if s["kind"] == "arrow")
        self.assertEqual((arrow.get("start"), arrow.get("end")), (None, None))

    def test_end_dragged_onto_a_shape_is_attached(self):
        self.page.click("#draw")
        self.page.type("o")
        self.drag((500, 250), (600, 350))
        self.page.type("l")
        self.drag((100, 300), (300, 300))
        x, y = self.page.js("""const r = [...document.querySelectorAll('#draw-dialog [data-handle]')][1].getBoundingClientRect();
            return [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]""")
        self.drag((x, y), (400, 300), (550, 300))
        self.done(2)
        ellipse, line = self.saved_drawing()
        self.assertEqual(line["end"], ellipse["id"])
        self.assertEqual(line["points"][1], [ellipse["x"] - 6, ellipse["y"] + ellipse["h"] / 2])  # its left edge, 6 away

    def test_copies_stay_attached_only_to_copied_shapes(self):
        self.page.click("#draw")
        self.page.type("r")
        self.drag((200, 250), (300, 350))
        self.page.type("a")
        self.drag((250, 300), (500, 300))
        self.page.press(CTRL, "d")  # the arrow alone
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "d")  # everything
        self.done(6)
        shapes = self.saved_drawing()
        self.assertEqual(len({s["id"] for s in shapes}), 6)
        starts = sorted(s["start"] for s in shapes if s["kind"] == "arrow" and s.get("start"))
        self.assertEqual(starts, sorted(s["id"] for s in shapes if s["kind"] == "rectangle"))
