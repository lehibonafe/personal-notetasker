import json
import unittest

from firefox import ROOT, shared_page

# Wednesday 18 March 2026, 12:00 on this computer's clock: the tests set the app's clock to it.
NOW = "new Date(2026, 2, 18, 12, 0).getTime()"
MIN = 60_000


def reminder(id, day, time, text=None, **more):
    return {"id": id, "text": text or f"Reminder {id}", "date": day, "time": time, "done": False, "snoozed": 0, "created": 1, "updated": 1, **more}


class Reminders(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.page.command("WebDriver:SetWindowRect", {"width": 1400, "height": 900})

    def eval(self, code, *args):
        return self.page.js("return window.eval(arguments[0])", code)

    def open(self, *items):
        self.page.open("/tests/blank.html")
        self.page.js("""localStorage.clear(); for (const r of arguments[0]) localStorage["plain-notes:reminder:" + r.id] = JSON.stringify(r)""", list(items))
        self.page.open("/index.html")
        self.set_clock(NOW)
        self.eval("handled.clear(); markAlertsSeen()")  # as if the page had opened at that time

    def set_clock(self, expression):
        self.eval(f"clock.now = () => {expression}; renderReminders()")

    def stored(self):
        return {r["id"]: r for r in (json.loads(v) for v in self.page.js(
            """return Object.keys(localStorage).filter((k) => k.startsWith("plain-notes:reminder:")).map((k) => localStorage[k])"""))}

    def day(self, day):
        return f"#cal-grid [data-day='{day}']"

    def dots(self, day):
        return self.page.js("return [...document.querySelectorAll(arguments[0] + ' .dot')].map((d) => d.className)", self.day(day))

    def open_calendar(self):
        self.page.click("#calendar-button")
        self.page.wait("return document.getElementById('calendar-dialog').open")

    # ---- the rules ----

    def test_when_a_reminder_alerts(self):
        self.open()
        state = lambda day, time, **more: self.eval(
            f"alertOf({json.dumps(reminder('x', day, time, **more))}, {NOW})")
        self.assertEqual(state("2026-03-18", "13:01"), "waiting", "more than an hour away")
        self.assertEqual(state("2026-03-18", "13:00"), "alert", "an hour away exactly")
        self.assertEqual(state("2026-03-18", "11:00"), "alert", "past its time, still waiting for you")
        self.assertEqual(state("2026-03-01", "09:00"), "alert", "days past")
        self.assertEqual(state("2026-03-18", "12:30", done=True), "done")
        self.assertEqual(state("2026-03-18", "12:30", snoozed=self.eval(f"{NOW} + 5 * 60000")), "snoozed")
        self.assertEqual(state("2026-03-18", "12:30", snoozed=self.eval(f"{NOW} - 1")), "alert", "the snooze is over")
        self.assertEqual(state("2026-03-20", "12:30", snoozed=self.eval(f"{NOW} + 5 * 60000")), "waiting", "not alerting yet")

    def test_only_good_reminders_are_kept(self):
        self.open()
        clean = lambda raw: self.eval(f"cleanReminder({json.dumps(raw)})")
        good = clean({"id": "a", "text": "  Call  ", "date": "2026-03-18", "time": "09:05", "done": True, "snoozed": 5, "created": 1, "updated": 2})
        self.assertEqual(good, {"id": "a", "text": "Call", "date": "2026-03-18", "time": "09:05", "done": True, "snoozed": 5, "created": 1, "updated": 2})
        for bad in ({"id": "a", "text": " ", "date": "2026-03-18", "time": "09:05"}, {"id": "a", "text": "x", "date": "2026-02-30", "time": "09:05"},
                    {"id": "a", "text": "x", "date": "2026-03-18", "time": "9:5"}, {"id": "a", "text": "x", "date": "2026-03-18"},
                    {"text": "x", "date": "2026-03-18", "time": "09:05"}, None, "text"):
            self.assertIsNone(clean(bad), bad)
        self.assertEqual(len(clean({"id": "a", "text": "x" * 500, "date": "2026-03-18", "time": "09:05"})["text"]), 200)

    # ---- the calendar ----

    def test_button_sits_large_in_the_bottom_right_corner(self):
        self.open()
        right, bottom, width, icon, position = self.page.js("""const b = document.getElementById('calendar-button'), r = b.getBoundingClientRect();
            return [innerWidth - r.right, innerHeight - r.bottom, r.width, b.querySelector('svg').getBoundingClientRect().width, getComputedStyle(b).position]""")
        self.assertEqual(position, "fixed")
        self.assertLessEqual(right, 32)
        self.assertLessEqual(bottom, 32)
        self.assertGreaterEqual(width, 52)
        self.assertGreaterEqual(icon, 28)
        self.assertEqual(self.page.js("return document.getElementById('calendar-button').getAttribute('aria-label')"), "Calendar")

    def test_month_view_starts_on_monday_and_moves(self):
        self.open()
        self.open_calendar()
        self.assertEqual(self.page.js("return document.getElementById('calendar-title').textContent"), "March 2026")
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#cal-grid .cal-weekday')].map((d) => d.textContent)"),
                         ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        days = self.page.js("return [...document.querySelectorAll('#cal-grid .cal-day')].map((d) => d.dataset.day)")
        self.assertEqual((days[0], days[-1], len(days)), ("2026-02-23", "2026-04-05", 42))
        self.assertEqual(self.page.js("return document.querySelector('#cal-grid .today').dataset.day"), "2026-03-18")
        self.assertEqual(self.page.js("return document.querySelector('#cal-grid .selected').dataset.day"), "2026-03-18")
        self.assertEqual(self.page.js("return document.querySelector('#cal-grid [data-day=\"2026-02-23\"]').classList.contains('outside')"), True)
        self.page.click("#cal-next")
        self.assertEqual(self.page.js("return document.getElementById('calendar-title').textContent"), "April 2026")
        self.page.click("#cal-next")
        self.page.click("#cal-prev")
        self.page.click("#cal-prev")
        self.page.click("#cal-prev")
        self.assertEqual(self.page.js("return document.getElementById('calendar-title').textContent"), "February 2026")
        self.page.click("#cal-today")
        self.assertEqual(self.page.js("return document.getElementById('calendar-title').textContent"), "March 2026")

    def test_escape_closes_and_focus_goes_back(self):
        self.open()
        self.open_calendar()
        self.page.type("")
        self.assertFalse(self.page.js("return document.getElementById('calendar-dialog').open"))
        self.assertEqual(self.page.js("return document.activeElement.id"), "calendar-button")

    def test_on_a_phone_it_fills_the_screen(self):
        self.open()
        self.page.command("WebDriver:SetWindowRect", {"width": 400, "height": 800})
        self.open_calendar()
        width, inner = self.page.js("return [document.getElementById('calendar-dialog').getBoundingClientRect().width, innerWidth]")
        self.assertEqual(width, inner)

    # ---- adding and changing ----

    def test_adding_a_reminder(self):
        self.open()
        self.open_calendar()
        self.page.click(self.day("2026-03-20"))
        self.assertEqual(self.page.js("return document.getElementById('cal-form-title').textContent"), "New reminder")
        self.assertEqual(self.page.js("return [document.getElementById('cal-date').value, document.getElementById('cal-time').value]"), ["2026-03-20", "09:00"], "another day starts at 09:00")
        self.page.click(self.day("2026-03-18"))
        self.assertEqual(self.page.js("return [document.getElementById('cal-date').value, document.getElementById('cal-time').value]"), ["2026-03-18", "13:00"], "today starts at the next full hour")
        self.page.click("#cal-text")
        self.page.type("Call the dentist")
        self.page.js("document.getElementById('cal-time').value = '15:30'")
        self.page.click("#cal-save")
        saved = list(self.stored().values())
        self.assertEqual(len(saved), 1)
        self.assertEqual({k: saved[0][k] for k in ("text", "date", "time", "done", "snoozed")},
                         {"text": "Call the dentist", "date": "2026-03-18", "time": "15:30", "done": False, "snoozed": 0})
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#cal-list li')].map((li) => li.querySelector('.cal-time').textContent + ' ' + li.querySelector('.cal-text').textContent)"),
                         ["15:30 Call the dentist"])
        self.assertEqual(self.page.js("return document.getElementById('cal-text').value"), "", "the form is ready for the next one")

    def test_an_empty_reminder_is_not_saved(self):
        self.open()
        self.open_calendar()
        self.page.click("#cal-save")
        self.assertEqual(self.stored(), {})
        self.assertEqual(self.page.js("return document.activeElement.id"), "cal-text")

    def test_changing_moving_and_deleting(self):
        self.open(reminder("a", "2026-03-18", "15:00", "Dentist"))
        self.open_calendar()
        self.page.click("#cal-list .cal-text")
        self.assertEqual(self.page.js("return [document.getElementById('cal-form-title').textContent, document.getElementById('cal-text').value, document.getElementById('cal-date').value, document.getElementById('cal-time').value, document.getElementById('cal-delete').hidden]"),
                         ["Edit reminder", "Dentist", "2026-03-18", "15:00", False])
        self.page.click("#cal-text")
        self.page.type("!")
        self.page.js("document.getElementById('cal-date').value = '2026-03-21'; document.getElementById('cal-time').value = '08:15'")
        self.page.click("#cal-save")
        self.assertEqual({k: self.stored()["a"][k] for k in ("text", "date", "time")}, {"text": "Dentist!", "date": "2026-03-21", "time": "08:15"})
        self.assertEqual(self.page.js("return document.querySelector('#cal-grid .selected').dataset.day"), "2026-03-21", "follows the reminder")
        self.page.click("#cal-list .cal-text")
        self.page.click("#cal-delete")
        self.assertEqual(self.stored(), {})
        self.assertEqual(self.page.js("return document.getElementById('cal-list').children.length"), 0)
        self.page.click("#cal-undo-button")
        self.assertEqual(list(self.stored()), ["a"])
        self.assertEqual(self.page.js("return document.getElementById('cal-list').children.length"), 1)

    # ---- the red dots ----

    def test_red_and_grey_dots(self):
        self.open(reminder("alert", "2026-03-18", "12:30"), reminder("later", "2026-03-20", "09:00"),
                  reminder("snoozed", "2026-03-17", "08:00", snoozed=0), reminder("done", "2026-03-16", "08:00", done=True),
                  reminder("old", "2026-03-10", "10:00"))
        self.eval(f"reminders.get('snoozed').snoozed = {NOW} + 60 * 60000; renderReminders()")
        self.open_calendar()
        self.assertEqual(self.dots("2026-03-18"), ["dot red"])
        self.assertEqual(self.dots("2026-03-10"), ["dot red"], "an old reminder stays red until dealt with")
        self.assertEqual(self.dots("2026-03-17"), ["dot grey"], "snoozed")
        self.assertEqual(self.dots("2026-03-20"), [], "more than an hour away: no dot")
        self.assertEqual(self.dots("2026-03-16"), [], "done")
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').textContent"), "2")
        self.assertEqual(self.page.js("return document.getElementById('calendar-button').getAttribute('aria-label')"), "Calendar, 2 reminders to look at")

    def test_header_dot_shows_how_many_and_hides_for_none(self):
        self.open(reminder("a", "2026-03-18", "12:30"))
        badge = lambda: self.page.js("const b = document.getElementById('calendar-badge'); return [b.getClientRects().length > 0, b.textContent]")
        self.assertEqual(badge(), [True, "1"])
        for i in range(2, 12):
            self.eval(f"saveReminder({json.dumps(reminder(f'r{i}', '2026-03-18', '12:30'))}); renderReminders()")
            if i == 9:
                self.assertEqual(badge(), [True, "9"])
        self.assertEqual(badge(), [True, "9+"], "ten or more")
        self.set_clock(f"{NOW} - 24 * 3600000")
        self.assertEqual(badge()[0], False, "no alerts, no dot")
        self.assertEqual(self.page.js("return document.getElementById('calendar-button').getAttribute('aria-label')"), "Calendar")

    def test_a_day_with_several_alerts_shows_how_many(self):
        self.open(reminder("a", "2026-03-18", "12:30"), reminder("b", "2026-03-18", "12:40"), reminder("c", "2026-03-18", "12:50"),
                  reminder("d", "2026-03-10", "10:00"))
        self.open_calendar()
        count = lambda day: self.page.js("return document.querySelector(arguments[0] + ' .dot').textContent", self.day(day))
        self.assertEqual(count("2026-03-18"), "3")
        self.assertEqual(count("2026-03-10"), "", "one alert is just a dot")
        self.assertEqual(self.page.js("return document.querySelector('#cal-list .dot').textContent"), "", "the list has plain dots")

    def test_done_and_snooze(self):
        self.open(reminder("a", "2026-03-18", "12:30", "Dentist"))
        self.open_calendar()
        self.assertEqual(self.page.js("return document.querySelector('#cal-list .dot').className"), "dot red")
        self.page.click("#cal-list .cal-done")
        self.assertTrue(self.stored()["a"]["done"])
        self.assertEqual(self.dots("2026-03-18"), [])
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length"), 0)
        self.assertTrue(self.page.js("return document.querySelector('#cal-list li').classList.contains('done')"))
        self.page.click("#cal-list .cal-done")
        self.assertEqual(self.dots("2026-03-18"), ["dot red"], "not done after all")
        self.page.click("#cal-list .cal-snooze")
        self.assertEqual(self.page.js("return [...document.querySelectorAll('#cal-list .cal-snooze-choice')].map((b) => b.textContent)"),
                         ["10 minutes", "1 hour", "1 day"])
        self.page.click("#cal-list .cal-snooze-choice")
        self.assertEqual(self.stored()["a"]["snoozed"], self.eval(f"{NOW} + 10 * 60000"))
        self.assertEqual(self.dots("2026-03-18"), ["dot grey"])
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length"), 0)
        self.assertIn("Snoozed until", self.page.js("return document.querySelector('#cal-list li').textContent"))
        self.set_clock(f"{NOW} + 11 * 60000")
        self.assertEqual(self.dots("2026-03-18"), ["dot red"], "the alert comes back")
        self.page.click("#cal-list .cal-snooze")
        self.page.click("#cal-list .cal-snooze-choice:nth-child(3)")
        self.assertEqual(self.stored()["a"]["snoozed"], self.eval(f"{NOW} + 11 * 60000 + 86400000"))

    def test_the_dots_keep_up_with_the_clock(self):
        self.open(reminder("a", "2026-03-18", "13:30"))
        self.open_calendar()
        self.assertEqual(self.dots("2026-03-18"), [])
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.dots("2026-03-18"), ["dot red"])
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length > 0"), True)

    # ---- sound ----

    def fake_audio(self):
        """Stands in for the browser's Audio, and writes down what is done to it."""
        self.page.js("""window.sounds = []; window.blocked = [false];
            window.Audio = class { constructor(src) { this.src = src; sounds.push(["new", src]); }
              play() { if (blocked[0]) { sounds.push(["blocked"]); return Promise.reject(new DOMException("no", "NotAllowedError")); }
                       sounds.push(["play", this.muted === true]); return Promise.resolve(); }
              pause() { sounds.push(["pause"]); } };""")

    def chimes(self):
        """How many times the chime was played aloud. The quiet start that unlocks sound is muted."""
        return [e for e in self.page.js("return sounds") if e[0] == "play"].count(["play", False])

    def test_the_chime_is_a_real_short_sound_file(self):
        self.open()
        info = self.eval("""(() => { const bytes = chimeWav(), view = new DataView(bytes.buffer), text = (at, n) => String.fromCharCode(...bytes.slice(at, at + n));
            const samples = new Int16Array(bytes.buffer.slice(44)), rate = view.getUint32(24, true);
            const peak = (from, to) => Math.max(...[...samples.slice(from, to)].map(Math.abs));
            return { riff: text(0, 4), wave: text(8, 4), fmt: text(12, 4), format: view.getUint16(20, true), channels: view.getUint16(22, true),
              bits: view.getUint16(34, true), seconds: samples.length / rate, size: view.getUint32(4, true) === bytes.length - 8 && view.getUint32(40, true) === samples.length * 2,
              peak: peak(0, samples.length), start: peak(0, 20), end: peak(samples.length - 20, samples.length) }; })()""")
        self.assertEqual((info["riff"], info["wave"], info["fmt"], info["format"], info["channels"], info["bits"]), ("RIFF", "WAVE", "fmt ", 1, 1, 16))
        self.assertTrue(info["size"], "the sizes in the header are right")
        self.assertTrue(0.4 < info["seconds"] < 1.2, info["seconds"])
        self.assertGreater(info["peak"], 8000, "loud enough to hear")
        self.assertLess(info["start"], info["peak"] * 0.12, "it ramps up from silence, so no click at the start")
        self.assertLess(info["end"], 600, "no click at the end")

    def test_the_sound_is_made_by_the_code_and_no_file_is_named(self):
        for name in ("reminders.js", "index.html", "README.md", "CLAUDE.md"):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            self.assertNotIn("mixkit", text, name)
            self.assertNotIn(".wav?", text, name)

    def test_the_chime_plays_once_when_alerts_begin(self):
        self.open(reminder("a", "2026-03-18", "13:30"), reminder("b", "2026-03-18", "13:30"), reminder("c", "2026-03-18", "14:10"))
        self.fake_audio()
        self.set_clock(f"{NOW} + 5 * 60000")
        self.assertEqual(self.chimes(), 0, "nothing is alerting yet")
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.chimes(), 1, "two alerts at once are one chime")
        self.set_clock(f"{NOW} + 40 * 60000")
        self.assertEqual(self.chimes(), 1, "not again")
        self.set_clock(f"{NOW} + 71 * 60000")
        self.assertEqual(self.chimes(), 2, "a later alert has its own")
        self.assertTrue(self.page.js("return sounds[0][1]").startswith("data:audio/wav;base64"), "a sound that needs no file")

    def test_no_chime_for_what_was_waiting_when_opened_or_came_from_elsewhere(self):
        self.open(reminder("a", "2026-03-18", "12:30"))
        self.fake_audio()
        self.eval("renderReminders()")
        self.eval(f"receiveReminder({json.dumps(reminder('b', '2026-03-18', '12:40'))}); renderReminders()")
        self.assertEqual(self.chimes(), 0)

    def test_sound_can_be_turned_off_and_stays_off(self):
        self.open(reminder("a", "2026-03-18", "13:30"), reminder("b", "2026-03-18", "14:30"))
        self.fake_audio()
        self.open_calendar()
        self.assertTrue(self.page.js("return document.getElementById('cal-sound').checked"), "on to begin with")
        self.page.click("#cal-sound")
        self.assertEqual(self.page.js("return localStorage['plain-notes:reminder-sound']"), "off")
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.chimes(), 0)
        self.page.open("/index.html")
        self.set_clock(NOW)
        self.eval("handled.clear(); markAlertsSeen()")
        self.fake_audio()
        self.open_calendar()
        self.assertFalse(self.page.js("return document.getElementById('cal-sound').checked"), "remembered")
        self.page.click("#cal-sound")
        self.assertEqual(self.chimes(), 1, "turning it on plays the chime, to show it works")
        self.set_clock(f"{NOW} + 91 * 60000")
        self.assertEqual(self.chimes(), 2)

    def test_the_first_click_unlocks_sound_quietly(self):
        self.open()
        self.fake_audio()
        self.assertEqual(self.page.js("return sounds"), [])
        self.page.click("#calendar-button")
        self.page.wait("return sounds.some((e) => e[0] === 'pause')")
        self.assertEqual([e[0] for e in self.page.js("return sounds")], ["new", "play", "pause"])
        self.assertEqual(self.page.js("return sounds[1][1]"), True, "muted, so no blip of the sound")
        self.page.click("#cal-today")
        self.assertEqual(len(self.page.js("return sounds")), 3, "once is enough")

    def test_a_chime_the_browser_would_not_play_comes_at_the_next_click(self):
        self.open(reminder("a", "2026-03-18", "13:30"))
        self.fake_audio()
        self.page.js("blocked[0] = true")
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.chimes(), 0)
        self.page.js("blocked[0] = false")
        self.page.click("#calendar-button")
        self.page.wait("return sounds.some((e) => e[0] === 'play')")
        self.assertEqual(self.chimes(), 1)
        self.page.click("#cal-today")
        self.assertEqual(self.chimes(), 1, "only once")

    def test_works_where_there_is_no_sound(self):
        self.open(reminder("a", "2026-03-18", "13:30"))
        self.page.js("window.Audio = undefined")
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').textContent"), "1")
        self.page.click("#calendar-button")
        self.assertTrue(self.page.js("return document.getElementById('calendar-dialog').open"))

    # ---- notifications ----

    def fake_notifications(self, permission="granted"):
        self.page.js("""window.sent = []; window.asked = [];
            class Fake {
              constructor(title, options) { this.title = title; Object.assign(this, options); sent.push(this); }
              static requestPermission() { asked.push(1); Fake.permission = "granted"; return Promise.resolve("granted"); }
            }
            Fake.permission = arguments[0]; window.Notification = Fake;""", permission)

    def sent(self):
        return self.page.js("return sent.map((n) => [n.title, n.body, n.tag])")

    def add(self, text, time, day="2026-03-18"):
        self.eval(f'openCalendar("{day}")')
        self.page.click("#cal-text")
        self.page.type(text)
        self.page.js(f"document.getElementById('cal-time').value = '{time}'")
        self.page.click("#cal-save")

    def test_a_notification_comes_once_when_the_alert_begins(self):
        self.open(reminder("a", "2026-03-18", "13:30"))
        self.fake_notifications()
        self.set_clock(f"{NOW} + 10 * 60000")
        self.assertEqual(self.sent(), [], "more than an hour away")
        self.set_clock(f"{NOW} + 31 * 60000")
        (title, body, tag), = self.sent()
        self.assertEqual(title, "Reminder a")
        self.assertIn("13:30", body)
        self.assertTrue(tag)
        self.set_clock(f"{NOW} + 40 * 60000")
        self.assertEqual(len(self.sent()), 1, "not again")

    def test_no_pop_up_for_an_alert_that_began_before_the_page_opened(self):
        self.open(reminder("a", "2026-03-18", "12:30"))
        self.fake_notifications()
        self.eval("renderReminders()")
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length > 0"), True, "the dot is there")

    def test_a_reminder_made_inside_the_hour_notifies_at_once(self):
        self.open()
        self.fake_notifications()
        self.add("Stand-up", "12:30")
        self.assertEqual([n[0] for n in self.sent()], ["Stand-up"])
        self.page.click("#cal-list .cal-text")
        self.page.click("#cal-text")
        self.page.type("!")
        self.page.click("#cal-save")
        self.assertEqual(len(self.sent()), 1, "changing the words is not news")
        self.page.click("#cal-list .cal-text")
        self.page.js("document.getElementById('cal-time').value = '12:20'")
        self.page.click("#cal-save")
        self.assertEqual(len(self.sent()), 2, "a new time is")

    def test_snooze_ending_notifies_again_and_done_never_does(self):
        self.open(reminder("a", "2026-03-18", "12:30"))
        self.fake_notifications()
        self.eval('openCalendar("2026-03-18")')
        self.page.click("#cal-list .cal-done")
        self.page.click("#cal-list .cal-done")
        self.page.click("#cal-list .cal-snooze")
        self.page.click("#cal-list .cal-snooze-choice")
        self.assertEqual(self.sent(), [])
        self.set_clock(f"{NOW} + 11 * 60000")
        self.assertEqual([n[0] for n in self.sent()], ["Reminder a"])

    def test_permission_is_asked_once_when_first_saving_and_never_when_refused(self):
        self.open()
        self.fake_notifications("default")
        self.add("Far off", "09:00", "2026-03-25")
        self.assertEqual(self.page.js("return asked.length"), 1)
        self.add("Another", "10:00", "2026-03-26")
        self.assertEqual(self.page.js("return asked.length"), 1, "once")
        self.open()
        self.fake_notifications("denied")
        self.add("Soon", "12:30")
        self.assertEqual(self.page.js("return asked.length"), 0)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.dots("2026-03-18"), ["dot red"], "the dots still come")

    def test_the_first_reminder_inside_the_hour_notifies_once_permission_is_given(self):
        self.open()
        self.fake_notifications("default")
        self.add("Soon", "12:30")
        self.page.wait("return sent.length === 1")
        self.assertEqual(self.sent()[0][0], "Soon")

    def test_works_where_notifications_do_not_exist(self):
        self.open(reminder("a", "2026-03-18", "13:30"))
        self.page.js("window.Notification = undefined")
        self.set_clock(f"{NOW} + 31 * 60000")
        self.assertEqual(self.page.js("return document.getElementById('calendar-badge').getClientRects().length > 0"), True)
        self.add("Fine", "09:00", "2026-03-25")
        self.assertEqual(len(self.stored()), 2)

    def test_clicking_a_notification_opens_the_calendar_on_its_day(self):
        self.open(reminder("a", "2026-03-20", "13:30"))
        self.fake_notifications()
        self.set_clock("new Date(2026, 2, 20, 13, 0).getTime()")
        self.assertEqual(len(self.sent()), 1)
        self.page.js("sent[0].onclick()")
        self.assertTrue(self.page.js("return document.getElementById('calendar-dialog').open"))
        self.assertEqual(self.page.js("return document.querySelector('#cal-grid .selected').dataset.day"), "2026-03-20")


if __name__ == "__main__":
    unittest.main()
