import base64
import hashlib
import json
import threading
import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from firefox import BACKSPACE, CTRL, ENTER, PORT, Handler, shared_page

KEY = "sb_publishable_test"
# The notes not in the trash, read from storage as the app reads them.
KEPT = """Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:note:"))
    .map((k) => window.cleanNote(JSON.parse(localStorage[k]))).filter((n) => n && !n.deleted)"""


class FakeSupabase:
    """Stands in for Supabase's sign-in and for the table made by docs/supabase.sql."""

    def __init__(self):
        self.rows = {}  # id -> {"id", "data", "rev"}
        self.files = {}  # "<user>/<id>" -> (bytes, when it was put there)
        self.bucket = True  # whether the storage part of supabase.sql was run
        self.biggest = 50 * 1024 * 1024
        self.rev = 0
        self.challenge = self.token = self.refresh = None
        self.signins = 0
        self.down = False
        self.deny = False  # Google or Supabase turns the sign-in down
        self.writes = []
        self.before_write = None  # runs once, just before the next write

    def __call__(self, request):
        url = urlsplit(request.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/config.js":
            self.answer(request, 200, f'const SYNC = {{ url: "http://127.0.0.1:{PORT}", key: "{KEY}" }};', "text/javascript")
        elif url.path.startswith("/auth/v1/"):
            self.auth(request, url.path[9:], query)
        elif url.path == "/rest/v1/items":
            self.items(request, query)
        elif url.path.startswith("/storage/v1/"):
            self.storage(request, url.path[len("/storage/v1/"):])
        else:
            return False
        return True

    def answer(self, request, status, body=None, kind="application/json"):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        request.send_response(status)
        request.send_header("Content-Type", kind)
        request.send_header("Content-Length", str(len(data)))
        request.end_headers()
        request.wfile.write(data)

    def raw(self, request):
        return request.rfile.read(int(request.headers.get("Content-Length") or 0))

    def body(self, request):
        return json.loads(self.raw(request) or "null")

    def storage(self, request, path):
        """Stands in for the bucket made by docs/supabase.sql."""
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return self.answer(request, 401, {"message": "JWT expired"})
        if not self.bucket:
            return self.answer(request, 400, {"message": "Bucket not found"})
        if path == "object/list/files":
            body = self.body(request)
            rows = [{"name": name[len(body["prefix"]):], "created_at": when}
                    for name, (_, when) in sorted(self.files.items()) if name.startswith(body["prefix"])]
            return self.answer(request, 200, rows[body["offset"]:body["offset"] + body["limit"]])
        name = path.removeprefix("object/files/")
        if request.command == "GET":
            data = self.files.get(name)
            if not data:
                return self.answer(request, 404, {"message": "Object not found"})
            return self.answer(request, 200, data[0], "application/octet-stream")
        if request.command == "DELETE":
            self.files.pop(name, None)
            return self.answer(request, 200, {})
        data = self.raw(request)
        if len(data) > self.biggest:
            return self.answer(request, 413, {"message": "The object exceeded the maximum allowed size"})
        self.files[name] = (data, now())
        self.answer(request, 200, {"Key": name})

    def session(self):
        self.signins += 1
        self.token, self.refresh = f"token{self.signins}", f"refresh{self.signins}"
        return {"access_token": self.token, "refresh_token": self.refresh, "expires_in": 3600,
                "user": {"id": "me", "email": "me@example.com"}}

    def auth(self, request, path, query):
        body = self.body(request)
        if path == "authorize":
            assert query["provider"] == "google" and query["code_challenge_method"] == "s256"
            self.challenge = query["code_challenge"]
            request.send_response(302)
            request.send_header("Location", query["redirect_to"] + ("?error=access_denied&error_description=Signups+not+allowed" if self.deny else "?code=abc"))
            request.end_headers()
        elif request.headers.get("apikey") != KEY:
            self.answer(request, 401, {"msg": "No API key"})
        elif path == "token" and query["grant_type"] == "pkce":
            digest = hashlib.sha256(body["code_verifier"].encode()).digest()
            good = body["auth_code"] == "abc" and base64.urlsafe_b64encode(digest).decode().rstrip("=") == self.challenge
            self.answer(request, 200 if good else 400, self.session() if good else {"msg": "bad code"})
        elif path == "token":
            good = body["refresh_token"] == self.refresh
            self.answer(request, 200 if good else 400, self.session() if good else {"msg": "Invalid Refresh Token"})
        elif path == "logout":
            self.token = self.refresh = None
            self.answer(request, 204, "")

    def write(self, id, data):
        self.rev += 1
        self.rows[id] = {"id": id, "data": data, "rev": self.rev}
        return {"id": id, "rev": self.rev}

    def items(self, request, query):
        body = self.body(request)
        if self.down:
            return self.answer(request, 540, {"message": "Project paused"})
        if request.headers.get("apikey") != KEY or request.headers.get("Authorization") != f"Bearer {self.token}":
            return self.answer(request, 401, {"message": "JWT expired"})
        if request.command == "GET":
            after = int(query["rev"].removeprefix("gt."))
            rows = sorted((r for r in self.rows.values() if r["rev"] > after), key=lambda r: r["rev"])
            return self.answer(request, 200, rows[:min(int(query["limit"]), 3)])
        if self.before_write:
            run, self.before_write = self.before_write, None
            run()
        self.writes.append(request.command)
        if request.command == "POST":
            assert "ignore-duplicates" in request.headers["Prefer"]
            self.answer(request, 201, [self.write(r["id"], r["data"]) for r in body if r["id"] not in self.rows])
        else:
            row = self.rows.get(query["id"].removeprefix("eq."))
            same = row and row["rev"] == int(query["rev"].removeprefix("eq."))
            self.answer(request, 200, [self.write(row["id"], body["data"])] if same else [])

    def note(self, id):
        row = self.rows["note:" + id]
        return row["data"] and json.loads(row["data"])


def now(days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


DRAWING = "application/x-plain-drawing"
SHAPES = json.dumps({"drawing": 1, "shapes": [
    {"id": "s1", "kind": "rectangle", "x": 0, "y": 0, "w": 40, "h": 20, "colour": "", "width": 2, "fill": False, "seed": 1, "text": ""}]})


def note(id, title, body="", **more):
    return {"id": id, "title": title, "body": body, "folderId": None, "pinned": False, "created": 1, "updated": 1,
            "deleted": False, "files": [], **more}


class Sync(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.cloud = Handler.stand_in = FakeSupabase()
        self.new_device()

    def tearDown(self):
        self.page.open("/tests/blank.html")
        Handler.stand_in = None

    def new_device(self, *notes):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); sessionStorage.clear();
            arguments[0].forEach((n) => { localStorage["plain-notes:note:" + n.id] = JSON.stringify(n); })""", list(notes))
        self.page.open("/index.html")

    def sign_in(self):
        self.page.click("#sign-in")
        self.synced("return !document.querySelector('#account').hidden")

    def synced(self, also="return true"):
        self.page.wait("return document.querySelector('#account').dataset.state === 'synced' && (() => {" + also + "})()")

    def sync(self):
        self.page.js("document.querySelector('#account').dataset.state = ''; document.querySelector('#sync-now').click()")

    def titles(self):
        return sorted(self.page.js(f"return {KEPT}.map((n) => window.titleOf(n))"))

    TWO_KEPT = f"return {KEPT}.length === 2"

    def open_note(self, id):
        self.page.js("location.hash = '#' + arguments[0]", id)
        self.page.wait(f"return location.hash === '#{id}' && !document.querySelector('#editor').hidden")

    def remote(self, id, title, body="", **more):
        self.cloud.write("note:" + id, json.dumps(note(id, title, body, **more)))

    def test_sign_in_uploads_and_cleans_the_address(self):
        self.new_device(note("a", "Here"))
        self.page.js("localStorage['plain-notes:folders'] = JSON.stringify([{ id: 'f', name: 'Work' }])")
        self.page.open("/tests/blank.html")
        self.page.open("/index.html#a")
        self.sign_in()
        self.assertEqual(self.page.js("return location.search + location.hash"), "#a")
        self.assertEqual(self.cloud.note("a")["title"], "Here")
        self.assertEqual(json.loads(self.cloud.rows["folder:f"]["data"]), {"id": "f", "name": "Work"})
        self.assertIn("me@example.com", self.page.js("return document.querySelector('#account-dialog').textContent"))
        self.assertTrue(self.page.js("return document.querySelector('#sign-in').hidden"))

    def test_new_device_gets_everything(self):
        for i in range(5):
            self.remote(f"n{i}", f"T{i}", folderId="f" if i == 0 else None)
        self.cloud.write("folder:f", json.dumps({"id": "f", "name": "Work"}))
        self.cloud.write("note:gone", None)
        self.sign_in()
        self.assertEqual(self.titles(), ["T0", "T1", "T2", "T3", "T4"])
        self.assertIn("Work", self.page.js("return document.querySelector('#views').textContent"))
        self.assertEqual(self.cloud.writes, [], "nothing is sent back")

    def test_typing_syncs_by_itself(self):
        self.sign_in()
        self.page.new_note()
        self.page.type("Title" + ENTER + "hello")
        self.page.wait("return document.querySelector('#account').dataset.state !== 'synced'")
        self.synced()
        saved = [json.loads(r["data"]) for r in self.cloud.rows.values()]
        self.assertEqual([(n["title"], n["body"]) for n in saved], [("Title", "hello")])

    def test_change_elsewhere_shows_in_open_note(self):
        self.new_device(note("a", "A", "old"))
        self.page.open("/tests/blank.html")
        self.page.open("/index.html#a")
        self.sign_in()
        self.remote("a", "A", "new")
        self.sync()
        self.synced("return document.querySelector('#body').textContent === 'new'")

    def test_erased_here_is_erased_there(self):
        self.new_device(note("a", "A", deleted=True), note("b", "B"))
        self.sign_in()
        self.empty_trash()
        self.sync()
        self.synced()
        self.assertIsNone(self.cloud.note("a"))
        self.assertEqual(self.cloud.note("b")["title"], "B")

    def test_erased_there_is_erased_here(self):
        self.new_device(note("a", "A"), note("b", "B"))
        self.sign_in()
        self.cloud.write("note:a", None)
        self.sync()
        self.synced()
        self.assertEqual(self.titles(), ["B"])
        self.assertIsNone(self.page.js("return localStorage.getItem('plain-notes:note:a')"))

    def test_notes_lost_from_this_browser_are_not_erased_there(self):
        self.new_device(note("a", "A"), note("b", "B"))
        self.sign_in()
        self.page.open("/tests/blank.html")
        self.page.js("localStorage.removeItem('plain-notes:note:a')")
        self.page.open("/index.html")
        self.synced(self.TWO_KEPT)
        self.assertEqual(self.cloud.note("a")["title"], "A")

    def test_both_changed_keeps_both(self):
        self.new_device(note("a", "A", "start"))
        self.sign_in()
        self.cloud.down = True
        self.open_note("a")
        self.page.click("#body")
        self.page.type(" mine")
        self.page.wait("return document.querySelector('#account').dataset.state === 'problem'")
        self.remote("a", "A", "theirs")
        self.cloud.down = False
        self.sync()
        self.synced(self.TWO_KEPT)
        self.assertEqual(self.cloud.note("a")["body"], "start mine")
        self.assertEqual(sorted(json.loads(r["data"])["body"] for r in self.cloud.rows.values()), ["start mine", "theirs"])
        self.assertEqual(self.titles(), ["A", "A (other copy)"])

    def test_change_there_during_the_upload_is_not_overwritten(self):
        self.new_device(note("a", "A", "start"))
        self.sign_in()
        self.cloud.before_write = lambda: self.remote("a", "A", "theirs")
        self.open_note("a")
        self.page.click("#body")
        self.page.type(" mine")
        self.page.wait(self.TWO_KEPT)
        self.synced()
        self.assertEqual(sorted(json.loads(r["data"])["body"] for r in self.cloud.rows.values()), ["start mine", "theirs"])

    def test_erased_here_but_changed_there_comes_back(self):
        self.new_device(note("a", "A", deleted=True))
        self.sign_in()
        self.remote("a", "A", "still wanted")
        self.empty_trash()
        self.sync()
        self.synced()
        self.assertEqual(self.cloud.note("a")["body"], "still wanted")
        self.assertIn("still wanted", self.page.js("return localStorage.getItem('plain-notes:note:a')"))

    def test_clearing_a_note_does_not_bring_the_text_back(self):
        self.new_device(note("a", "", "x"))
        self.sign_in()
        self.open_note("a")
        self.page.click("#body")
        self.page.press(CTRL, "a")
        self.page.type(BACKSPACE)
        self.sync()
        self.synced()
        self.assertEqual(self.cloud.note("a")["body"], "")
        self.assertEqual(self.page.js("return document.querySelector('#body').textContent"), "")

    def test_erased_during_its_upload_stays_erased(self):
        self.new_device(note("b", "B", deleted=True))
        self.cloud.before_write = lambda: (self.page_erase.set(), self.erased.wait(5))
        self.page_erase, self.erased = threading.Event(), threading.Event()
        self.page.click("#sign-in")
        self.assertTrue(self.page_erase.wait(10))
        self.empty_trash()
        self.erased.set()
        self.page.wait("return document.querySelector('#account').dataset.state === 'synced'")
        self.sync()
        self.synced()
        self.assertIsNone(self.cloud.note("b"))
        self.assertIsNone(self.page.js("return localStorage.getItem('plain-notes:note:b')"))

    def test_copies_share_files_safely(self):
        file = {"id": "f1", "name": "a.txt", "type": "text/plain", "size": 2}
        self.new_device(note("a", "A", deleted=True, files=[file]), note("b", "B", files=[file]))
        self.page.js("""window.kept = null; const r = indexedDB.open("plain-notes", 1);
            r.onupgradeneeded = () => r.result.createObjectStore("files");
            r.onsuccess = () => { const t = r.result.transaction("files", "readwrite"); t.objectStore("files").put(new Blob(["hi"]), "f1"); t.oncomplete = () => { window.kept = r.result; }; }""")
        self.page.wait("return Boolean(window.kept)")
        self.empty_trash()
        self.page.js("""window.found = null; setTimeout(() => { const q = window.kept.transaction("files").objectStore("files").get("f1");
            q.onsuccess = () => { window.found = q.result ? "yes" : "no"; }; }, 300)""")
        self.assertEqual(self.page.wait("return window.found"), "yes")

    def empty_trash(self):
        self.page.js("window.confirm = () => true; [...document.querySelectorAll('#views button')].find((b) => b.textContent.startsWith('Trash')).click();"
                     "document.querySelector('#list-actions button').click()")

    def test_expired_session_is_renewed(self):
        self.new_device(note("a", "A"))
        self.sign_in()
        self.cloud.token = "changed"
        self.sync()
        self.synced()
        self.assertEqual(self.cloud.signins, 2)

    def test_ended_session_asks_to_sign_in_again_and_keeps_notes(self):
        self.new_device(note("a", "A"))
        self.sign_in()
        self.cloud.token = self.cloud.refresh = "changed"
        self.sync()
        self.page.wait("return !document.querySelector('#sign-in').hidden")
        self.assertEqual(self.titles(), ["A"])
        self.assertIn("Sign in again", self.page.js("return document.querySelector('#toast').textContent"))

    def test_sign_out_keeps_notes_and_stops_syncing(self):
        self.new_device(note("a", "A"))
        self.sign_in()
        self.page.click("#account")
        self.page.click("#sign-out")
        self.page.wait("return !document.querySelector('#sign-in').hidden")
        self.assertEqual(self.titles(), ["A"])
        self.assertIsNone(self.page.js("return localStorage.getItem('plain-notes:session')"))

    def test_refused_sign_in_says_why(self):
        self.cloud.deny = True
        self.page.click("#sign-in")
        self.page.wait("return document.querySelector('#toast').textContent.includes('Signups not allowed')")
        self.assertEqual(self.page.js("return location.search"), "")

    def test_code_from_someone_else_is_ignored(self):
        self.page.open("/tests/blank.html")
        self.page.open("/index.html?code=abc")
        self.assertEqual(self.page.js("return [location.search, document.querySelector('#sign-in').hidden]"), ["", False])
        self.assertEqual(self.cloud.signins, 0)

    def test_tasks_sync_both_ways(self):
        self.sign_in()
        self.page.click("#task-new")
        self.page.type("Pay rent" + ENTER)
        self.sync()
        self.synced()
        (id, row), = self.cloud.rows.items()
        self.assertTrue(id.startswith("task:"))
        task = json.loads(row["data"])
        self.assertEqual((task["text"], task["due"], task["status"]), ("Pay rent", None, "todo"))

        self.cloud.write(id, json.dumps({**task, "text": "Pay the rent", "due": "2030-01-02"}))
        self.sync()
        self.synced("return document.querySelector('.task-text').textContent === 'Pay the rent'")
        self.page.click(".task-open")
        self.page.click("#edit-delete")
        self.sync()
        self.synced()
        self.assertIsNone(self.cloud.rows[id]["data"])

    def test_task_erased_there_is_erased_here(self):
        self.sign_in()
        self.cloud.write("task:t", json.dumps({"id": "t", "text": "A", "due": None, "done": False, "created": 1, "updated": 1}))
        self.sync()
        self.synced("return localStorage['plain-notes:task:t']")
        self.cloud.write("task:t", None)
        self.sync()
        self.synced("return !localStorage['plain-notes:task:t']")

    def test_task_changed_in_two_places_is_kept_twice(self):
        task = {"id": "t", "text": "A", "due": None, "done": False, "created": 1, "updated": 1}
        self.sign_in()
        self.cloud.write("task:t", json.dumps(task))
        self.sync()
        self.synced("return localStorage['plain-notes:task:t']")
        self.page.click(".task-open")
        self.page.press(CTRL, "a")
        self.cloud.write("task:t", json.dumps({**task, "text": "Theirs"}))
        self.page.type("Mine" + ENTER)
        self.sync()
        self.synced("return document.querySelectorAll('.task').length === 2")
        self.assertEqual(sorted(json.loads(r["data"])["text"] for r in self.cloud.rows.values()), ["Mine", "Theirs"])

    def reminder(self, id, text="Dentist", minutes=72 * 60, **more):
        due = datetime.now() + timedelta(minutes=minutes)
        return {"id": id, "text": text, "date": due.strftime("%Y-%m-%d"), "time": due.strftime("%H:%M"), "done": False,
                "snoozed": 0, "created": 1, "updated": 1, **more}

    def local_reminders(self):
        return sorted(json.loads(v)["text"] for v in self.page.js(
            """return Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:reminder:")).map((k) => localStorage[k])"""))

    def test_reminders_sync_both_ways(self):
        self.sign_in()
        self.page.click("#calendar-button")
        self.page.click("#cal-text")
        self.page.type("Call mum")
        self.page.click("#cal-save")
        self.sync()
        self.synced()
        (id, row), = self.cloud.rows.items()
        self.assertTrue(id.startswith("reminder:"))
        reminder = json.loads(row["data"])
        self.assertEqual((reminder["text"], reminder["done"]), ("Call mum", False))

        self.cloud.write(id, json.dumps({**reminder, "text": "Call mum!"}))
        self.sync()
        self.synced("return JSON.parse(localStorage['plain-notes:" + id + "']).text === 'Call mum!'")
        self.assertEqual(self.page.js("return document.querySelector('#cal-list .cal-text').textContent"), "Call mum!", "an open calendar keeps up")
        self.page.click("#cal-list .cal-text")
        self.page.click("#cal-delete")
        self.sync()
        self.synced()
        self.assertIsNone(self.cloud.rows[id]["data"])

    def test_reminder_erased_there_is_erased_here(self):
        self.sign_in()
        self.cloud.write("reminder:r", json.dumps(self.reminder("r")))
        self.sync()
        self.synced("return localStorage['plain-notes:reminder:r']")
        self.cloud.write("reminder:r", None)
        self.sync()
        self.synced("return !localStorage['plain-notes:reminder:r']")

    def test_reminder_changed_in_two_places_is_kept_twice(self):
        reminder = self.reminder("r")
        self.sign_in()
        self.cloud.write("reminder:r", json.dumps(reminder))
        self.sync()
        self.synced("return localStorage['plain-notes:reminder:r']")
        self.page.js("window.eval(arguments[0])", f'openCalendar("{reminder["date"]}")')
        self.page.click("#cal-list .cal-text")
        self.page.press(CTRL, "a")
        self.cloud.write("reminder:r", json.dumps({**reminder, "text": "Theirs"}))
        self.page.type("Mine")
        self.page.click("#cal-save")
        self.sync()
        self.synced("return Object.keys(localStorage).filter((k) => k.startsWith('plain-notes:reminder:')).length === 2")
        self.assertEqual(sorted(json.loads(r["data"])["text"] for r in self.cloud.rows.values()), ["Mine", "Theirs"])

    def test_a_reminder_that_arrives_already_alerting_gives_no_pop_up(self):
        self.sign_in()
        self.page.js("""window.sent = []; class Fake { constructor(title) { sent.push(title); } static requestPermission() { return Promise.resolve("granted"); } }
            Fake.permission = "granted"; window.Notification = Fake;""")
        self.cloud.write("reminder:r", json.dumps(self.reminder("r", minutes=30)))
        self.sync()
        self.synced("return localStorage['plain-notes:reminder:r']")
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length > 0"), True, "the dot is there")
        self.assertEqual(self.page.js("return sent"), [])

    def shown(self):
        return self.page.js("""const seen = (s) => Boolean(document.querySelector(s)?.offsetParent || document.querySelector(s)?.getClientRects().length);
            return { login: seen("#login"), notes: seen(".app"), header: seen(".brand") }""")

    def test_sign_in_screen_comes_first(self):
        self.new_device(note("a", "Private"))
        self.assertEqual(self.shown(), {"login": True, "notes": False, "header": False})
        self.assertEqual(self.page.js("return document.documentElement.dataset.locked"), "", "covered before the app's scripts run")
        self.sign_in()
        self.assertEqual(self.shown(), {"login": False, "notes": True, "header": True})
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")
        self.synced()
        self.assertEqual(self.shown(), {"login": False, "notes": True, "header": True}, "stays signed in after a reload")
        self.page.click("#account")
        self.page.click("#sign-out")
        self.page.wait("return document.querySelector('#login').getClientRects().length > 0")
        self.assertEqual(self.shown(), {"login": True, "notes": False, "header": False})

    def test_shortcuts_do_nothing_on_the_sign_in_screen(self):
        self.new_device(note("a", "Private"))
        self.assertTrue(self.shown()["login"])
        self.page.js("""const press = (o) => document.body.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, cancelable: true, key: "n", code: "KeyN", altKey: true, ...o }));
            press({ shiftKey: true, key: "N" }); press({});""")
        self.assertIsNone(self.page.js("return document.querySelector('dialog[open]')?.id ?? null"), "no box opens over the sign-in screen")
        self.assertEqual(self.page.js("return Object.keys(localStorage).filter((k) => k.startsWith('plain-notes:note:')).length"), 1, "no hidden note is made")
        self.assertEqual(self.page.js("return location.hash"), "")

    def test_without_settings_nothing_changes(self):
        empty = lambda request: request.path.startswith("/config.js") and (self.cloud.answer(request, 200, 'const SYNC = { url: "", key: "" };', "text/javascript") or True)
        Handler.stand_in = empty
        self.page.open("/tests/blank.html")
        self.page.open("/index.html")
        self.assertEqual(self.page.js("return [document.querySelector('#sign-in').hidden, document.querySelector('#account').hidden]"), [True, True])
        self.assertEqual(self.shown(), {"login": False, "notes": True, "header": True})


class Files(Sync):
    """Photos, files and drawings: their contents go to Supabase Storage."""

    def clear_files(self):
        self.page.open("/tests/blank.html")
        self.page.js("""window.wiped = false; const q = indexedDB.deleteDatabase("plain-notes");
            q.onsuccess = q.onerror = q.onblocked = () => { window.wiped = true; };""")
        self.page.wait("return window.wiped")

    def put_file(self, id, content, kind="text/plain"):
        self.page.js("""window.put = false; const [id, content, kind] = arguments;
            const q = indexedDB.open("plain-notes", 1);
            q.onupgradeneeded = () => q.result.createObjectStore("files");
            q.onsuccess = () => { const t = q.result.transaction("files", "readwrite");
              t.objectStore("files").put(new Blob([content], { type: kind }), id);
              t.oncomplete = () => { q.result.close(); window.put = true; }; };""", id, content, kind)
        self.page.wait("return window.put")

    def file_here(self, id):
        self.page.js("""window.got = null; window.eval("readFile")(arguments[0])
            .then((blob) => blob ? blob.text() : "").then((text) => { window.got = { text }; })
            .catch(() => { window.got = { text: "" }; });""", id)
        return self.page.wait("return window.got")["text"]

    def toast(self):
        return self.page.js("return document.querySelector('#toast-text').textContent")

    def holding(self, id, name="map.png", kind="image/png", size=3):
        return note("a", "Trip", "map " + "{file:%s}" % id, files=[{"id": id, "name": name, "type": kind, "size": size}])

    def test_a_file_goes_up_and_reaches_another_device(self):
        self.clear_files()
        self.new_device(self.holding("f1"))
        self.put_file("f1", "PNG")
        self.sign_in()
        self.synced()
        self.assertEqual(self.cloud.files["me/f1"][0], b"PNG")

        self.clear_files()
        self.new_device()
        self.sign_in()
        self.synced()
        self.assertEqual(self.titles(), ["Trip"])
        self.assertEqual(self.file_here("f1"), "PNG", "the contents came down too")

    def test_a_picture_appears_when_its_contents_arrive(self):
        self.clear_files()
        self.cloud.files["me/d1"] = (SHAPES.encode(), now())
        self.new_device(note("a", "Plan", "{file:d1}", files=[{"id": "d1", "name": "Drawing", "type": DRAWING, "size": len(SHAPES)}]))
        self.page.open("/index.html#a")
        shown = "return [Boolean(document.querySelector('#body .drawing svg')), document.querySelector('#body .file').textContent]"
        self.assertEqual(self.page.js(shown), [False, f"Drawing{len(SHAPES)} B"], "only its name until the drawing itself is here")
        self.sign_in()
        self.page.wait("return Boolean(document.querySelector('#body .drawing svg'))")  # no reload needed
        self.assertEqual(self.page.js("return document.querySelectorAll('#body .drawing [data-shape]').length"), 1)

    def test_files_nobody_names_go_after_a_day(self):
        self.clear_files()
        self.cloud.files["me/old"] = (b"x", now(days_ago=2))
        self.cloud.files["me/fresh"] = (b"y", now())
        self.new_device()
        self.sign_in()
        self.synced()
        self.assertEqual(sorted(self.cloud.files), ["me/fresh"], "a file put there just now may still have a note coming")

    def test_a_file_is_not_sent_twice_or_fetched_again(self):
        self.clear_files()
        self.new_device(self.holding("f1"))
        self.put_file("f1", "PNG")
        self.sign_in()
        self.synced()
        self.cloud.files["me/f1"] = (b"PNG", now())
        self.page.js("""window.asked = []; const fetched = window.fetch;
            window.fetch = (url, options) => { if (String(url).includes("/storage/")) asked.push((options?.method || "GET") + " " + String(url).split("/storage/v1/")[1]); return fetched(url, options); };""")
        self.sync()
        self.synced()
        self.assertEqual(self.page.js("return asked"), ["POST object/list/files"], "nothing to send or fetch")

    def test_without_the_store_the_notes_still_sync(self):
        self.clear_files()
        self.cloud.bucket = False
        self.new_device(self.holding("f1"))
        self.put_file("f1", "PNG")
        self.sign_in()
        self.synced()
        self.assertEqual(self.cloud.note("a")["title"], "Trip")
        self.assertIn("files store is missing", self.toast())

    def test_a_file_too_large_stays_on_its_device(self):
        self.clear_files()
        self.cloud.biggest = 3
        self.new_device(self.holding("f1", name="big.png", size=20))
        self.put_file("f1", "far more than three bytes")
        self.sign_in()
        self.synced()
        self.assertEqual(self.cloud.files, {})
        self.assertEqual(self.toast(), "Too large to sync, so kept only on this device: big.png.")
        self.assertEqual(self.file_here("f1"), "far more than three bytes")
