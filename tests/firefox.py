"""Serves the project and drives a throwaway Firefox with real keys and clicks.

Uses its own profile and a windowless Firefox, so the Firefox you have open and
your clipboard are never touched.
"""
import http.server
import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765
MARIONETTE_PORT = 28765

# WebDriver's codes for keys that type no character.
ENTER, BACKSPACE, DELETE, ESCAPE, TAB = map(chr, (0xE007, 0xE003, 0xE017, 0xE00C, 0xE004))
LEFT, UP, RIGHT, DOWN = map(chr, (0xE012, 0xE013, 0xE014, 0xE015))
HOME, END = map(chr, (0xE011, 0xE010))
SHIFT, CTRL = map(chr, (0xE008, 0xE009))


class Handler(http.server.SimpleHTTPRequestHandler):
    blocked = set()  # paths answered with 404, to test a missing file
    stand_in = None  # answers requests before files are looked for; returns whether it did

    def __init__(self, *args):
        super().__init__(*args, directory=str(ROOT))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if Handler.stand_in and Handler.stand_in(self):
            return
        if path == "/config.js":  # the tests never use the real Supabase project
            body = b'const SYNC = { url: "", key: "" };'
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in self.blocked:
            self.send_error(404)
        else:
            super().do_GET()

    def do_POST(self):
        if not (Handler.stand_in and Handler.stand_in(self)):
            self.send_error(404)

    do_PATCH = do_DELETE = do_POST

    def log_message(self, *args):
        pass


class Page:
    def __init__(self):
        http.server.ThreadingHTTPServer.daemon_threads = True
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        # A snap Firefox can only read its own folder.
        snap = Path.home() / "snap/firefox/common"
        self.folder = Path(tempfile.mkdtemp(prefix="notes-test-", dir=snap if snap.is_dir() else None))
        self.firefox = None
        self.socket = None
        try:
            profile = self.folder / "profile"
            profile.mkdir()
            # 6 means a mouse that can hover; a windowless Firefox otherwise counts as a touch screen.
            settings = {"marionette.port": MARIONETTE_PORT,
                        "ui.primaryPointerCapabilities": 6, "ui.allPointerCapabilities": 6}
            (profile / "user.js").write_text("".join(f'user_pref("{k}", {v});\n' for k, v in settings.items()))
            self.firefox = subprocess.Popen(
                ["firefox", "--headless", "--marionette", "--remote-allow-system-access", "--no-remote",
                 "--profile", str(profile), "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                env={**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"})
            self._connect()
        except BaseException:
            self.close()
            raise

    def _connect(self):
        for _ in range(120):
            try:
                self.socket = socket.create_connection(("127.0.0.1", MARIONETTE_PORT), 2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Firefox did not start")
        self.socket.settimeout(90)
        self.stream = self.socket.makefile("rb")
        self.count = 0
        self._receive()
        self.command("WebDriver:NewSession", {"capabilities": {"alwaysMatch": {"unhandledPromptBehavior": "ignore"}}})
        self.command("WebDriver:SetWindowRect", {"width": 1400, "height": 900})

    def _receive(self):
        size = b""
        while (byte := self.stream.read(1)) != b":":
            if not byte:
                raise RuntimeError("Firefox closed the connection")
            size += byte
        return json.loads(self.stream.read(int(size)))

    def command(self, name, parameters=None):
        self.count += 1
        message = json.dumps([0, self.count, name, parameters or {}]).encode()
        self.socket.sendall(str(len(message)).encode() + b":" + message)
        _, _, error, result = self._receive()
        if error:
            raise RuntimeError(f"{name}: {error.get('message')}")
        return result.get("value", result) if isinstance(result, dict) else result

    def open(self, path):
        self.command("WebDriver:Navigate", {"url": path if "://" in path else f"http://127.0.0.1:{PORT}{path}"})

    def js(self, script, *args):
        return self.command("WebDriver:ExecuteScript", {"script": script, "args": list(args), "sandbox": None})

    def touch(self, on):
        """Makes the page see a touch screen (no hover) or, with on=False, the usual mouse."""
        self.command("Marionette:SetContext", {"value": "chrome"})
        try:
            for name in ("ui.primaryPointerCapabilities", "ui.allPointerCapabilities"):
                self.js(f'Services.prefs.setIntPref("{name}", {1 if on else 6})')
        finally:
            self.command("Marionette:SetContext", {"value": "content"})

    def wait(self, script, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if result := self.js(script):
                return result
            time.sleep(0.05)
        raise AssertionError(f"still not true after {seconds} s: {script}")

    def _keys(self, actions):
        self.command("WebDriver:PerformActions", {"actions": [{"type": "key", "id": "keys", "actions": actions}]})

    def type(self, text):
        self._keys([{"type": kind, "value": key} for key in text for kind in ("keyDown", "keyUp")])

    def press(self, *keys):
        """Presses keys together: press(CTRL, "v")."""
        self._keys([{"type": "keyDown", "value": key} for key in keys]
                   + [{"type": "keyUp", "value": key} for key in reversed(keys)])

    def move(self, x, y, click=False):
        steps = [{"type": "pointerMove", "x": round(x), "y": round(y), "duration": 0}]
        if click:
            steps += [{"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]
        self.command("WebDriver:PerformActions", {"actions": [
            {"type": "pointer", "id": "mouse", "parameters": {"pointerType": "mouse"}, "actions": steps}]})

    def click(self, selector, dx=None, dy=None):
        """Clicks the middle of an element, or dx, dy pixels from its top left corner."""
        box = self.js("const r = document.querySelector(arguments[0]).getBoundingClientRect();"
                      "return [r.x, r.y, r.width, r.height]", selector)
        self.move(box[0] + (box[2] / 2 if dx is None else dx), box[1] + (box[3] / 2 if dy is None else dy), click=True)

    def new_note(self, folder="Note"):
        """Clicks New note, names its folder and waits until its text has the cursor."""
        self.click("#new-note")
        self.wait("return document.querySelector('#folder-dialog').open")
        self.type(folder + ENTER)
        self.wait("return !document.querySelector('#folder-dialog').open && document.activeElement.closest('#body') !== null")

    def screenshot(self, path, width, height):
        import base64
        self.command("WebDriver:SetWindowRect", {"width": width, "height": height})
        time.sleep(0.3)
        Path(path).write_bytes(base64.b64decode(self.command("WebDriver:TakeScreenshot", {"full": False})))

    def close(self):
        if self.socket:
            self.socket.close()
        if self.firefox:
            # Only the process group started above.
            for sign in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(self.firefox.pid, sign)
                    self.firefox.wait(10)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass
        self.server.shutdown()
        self.server.server_close()
        for _ in range(20):
            shutil.rmtree(self.folder, ignore_errors=True)
            if not self.folder.exists():
                break
            time.sleep(0.25)


_page = None


def shared_page():
    global _page
    _page = _page or Page()
    return _page


def close_shared_page():
    global _page
    if _page:
        _page.close()
    _page = None
