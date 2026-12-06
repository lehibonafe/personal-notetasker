"use strict";

// Reminders, and the calendar they are set in. A reminder is a line of text with a date and a time. From an
// hour before that time it alerts, shown as a red dot, until it is marked done or snoozed.
// Kept apart from notes and tasks, each under its own key in localStorage.
// Uses the helpers in app.js and tasks.js, and is started by app.js with startReminders().

const REMINDER_KEY = "plain-notes:reminder:";
const ALERT_BEFORE = 60 * 60 * 1000;
const SNOOZES = [["10 minutes", 10 * 60 * 1000], ["1 hour", 60 * 60 * 1000], ["1 day", 24 * 60 * 60 * 1000]];

// id -> { id, text, date, time, done, snoozed, created, updated }
// date is "2026-12-31" and time "13:30", on this device's clock; snoozed is when the snooze ends, or 0
const reminders = new Map();

// The time everything here is judged by. Only tests change it.
const clock = { now: () => Date.now() };

/* ---------- The rules ---------- */

function cleanReminder(raw) {
  if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || !raw.id) return null;
  if (typeof raw.text !== "string" || !raw.text.trim()) return null;
  if (!isDay(raw.date) || !isTime(raw.time)) return null;
  const number = (value) => (Number.isFinite(value) && value > 0 ? value : 0);
  return {
    id: raw.id,
    text: raw.text.trim().slice(0, 200),
    date: raw.date,
    time: raw.time,
    done: raw.done === true,
    snoozed: number(raw.snoozed),
    created: number(raw.created),
    updated: number(raw.updated),
  };
}

function timeOf({ date, time }) {
  const [hours, minutes] = time.split(":").map(Number);
  const day = dateOf(date);
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), hours, minutes).getTime();
}

// "done"; "waiting" (more than an hour away); "alert" (from an hour before, and for good after, until dealt with);
// or "snoozed" (it would alert, but is hidden for a while).
function alertOf(reminder, now = clock.now()) {
  if (reminder.done) return "done";
  if (now < timeOf(reminder) - ALERT_BEFORE) return "waiting";
  return reminder.snoozed > now ? "snoozed" : "alert";
}

const alerting = () => [...reminders.values()].filter((reminder) => alertOf(reminder) === "alert");

/* ---------- Notifications ---------- */

// What each reminder's alert was last dealt with for: "<date> <time> <snoozed>", so a changed time or a snooze
// that has ended is news again, and a changed text is not. Alerts already there when the page opened,
// or that arrived from elsewhere, are marked without a pop-up: you have the dot, and the other device had the pop-up.
const handled = new Map(); // id -> signature
const delivered = new Map(); // id -> signature, for those that got a pop-up

const signatureOf = (reminder) => `${reminder.date} ${reminder.time} ${reminder.snoozed}`;
const mayNotify = () => isSecureContext && typeof Notification !== "undefined" && Notification.permission === "granted";

function notifyAbout(reminder) {
  if (!mayNotify()) return;
  const day = dateOf(reminder.date).toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
  try {
    const popUp = new Notification(reminder.text, { body: `${reminder.time} · ${day}`, tag: "reminder:" + signatureOf(reminder), icon: "favicon.svg" });
    popUp.onclick = () => {
      window.focus();
      openCalendar(reminder.date);
      popUp.close?.();
    };
    delivered.set(reminder.id, signatureOf(reminder));
  } catch { /* some browsers only allow pop-ups from a service worker */ }
}

// A pop-up for each alert that has just begun.
function notifyNew() {
  for (const reminder of alerting()) {
    if (handled.get(reminder.id) === signatureOf(reminder)) continue;
    handled.set(reminder.id, signatureOf(reminder));
    notifyAbout(reminder);
  }
}

const handleQuietly = (reminder) => handled.set(reminder.id, signatureOf(reminder));

// The alerts already waiting when the page opens: the dot, not a pop-up.
function markAlertsSeen() {
  for (const reminder of alerting()) handleQuietly(reminder);
}

// Asked the first time a reminder is saved, which is a click, as browsers want. If it is given, a
// reminder that is already alerting gets its pop-up.
function askToNotify(reminder) {
  if (!isSecureContext || typeof Notification === "undefined" || Notification.permission !== "default") return;
  try {
    Promise.resolve(Notification.requestPermission()).then((answer) => {
      const now = reminders.get(reminder.id);
      if (answer === "granted" && now && alertOf(now) === "alert" && delivered.get(now.id) !== signatureOf(now)) notifyAbout(now);
    }).catch(() => {});
  } catch { /* an old browser */ }
}

// A reminder that came from another device or tab.
function receiveReminder(reminder) {
  saveReminder(reminder);
  if (alertOf(reminder) === "alert") handleQuietly(reminder);
}

/* ---------- Storage ---------- */

function saveReminder(reminder) {
  reminders.set(reminder.id, reminder);
  store(REMINDER_KEY + reminder.id, reminder);
}

function eraseReminder(id) {
  reminders.delete(id);
  handled.delete(id);
  delivered.delete(id);
  sync?.erased("reminder:" + id);
  try { localStorage.removeItem(REMINDER_KEY + id); } catch { /* already reported by load() */ }
}

/* ---------- The calendar ---------- */

let month = null;      // the first day of the month shown
let selected = null;   // the day chosen, "2026-12-31"
let editing = null;    // the id of the reminder in the form, or null for a new one
let snoozing = null;   // the id of the reminder whose snooze choices are showing
let deleted = null;    // the reminder just deleted, for Undo

const today = () => dayOf(new Date(clock.now()));
const clockTime = (ms) => new Date(ms).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// The red dot in the header: how many reminders are alerting.
function drawBadge() {
  const count = alerting().length;
  $("calendar-badge").hidden = !count;
  $("calendar-badge").textContent = count > 1 ? String(count) : "";
  label($("calendar-button"), count ? `Calendar, ${count} reminder${count === 1 ? "" : "s"} to look at` : "Calendar");
}

const dot = (kind) => el("span", `dot ${kind}`);

// One dot for a day: red if anything alerts, grey if only snoozed ones wait.
function dotFor(day) {
  const states = [...reminders.values()].filter((reminder) => reminder.date === day).map((reminder) => alertOf(reminder));
  return states.includes("alert") ? dot("red") : states.includes("snoozed") ? dot("grey") : null;
}

function drawGrid() {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const start = new Date(first.getFullYear(), first.getMonth(), 1 - ((first.getDay() + 6) % 7)); // a Monday
  $("calendar-title").textContent = first.toLocaleDateString([], { month: "long", year: "numeric" });
  const cells = [];
  for (let i = 0; i < 7; i++) {
    cells.push(el("span", "cal-weekday", new Date(start.getFullYear(), start.getMonth(), start.getDate() + i).toLocaleDateString([], { weekday: "short" })));
  }
  for (let i = 0; i < 42; i++) {
    const date = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const day = dayOf(date);
    const count = [...reminders.values()].filter((reminder) => reminder.date === day).length;
    const cell = el("button", "cal-day");
    cell.type = "button";
    cell.dataset.day = day;
    cell.dataset.key = day;
    cell.classList.toggle("outside", date.getMonth() !== first.getMonth());
    cell.classList.toggle("today", day === today());
    cell.classList.toggle("selected", day === selected);
    if (day === today()) cell.setAttribute("aria-current", "date");
    cell.setAttribute("aria-pressed", String(day === selected));
    cell.setAttribute("aria-label", date.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long", year: "numeric" })
      + (count ? `, ${count} reminder${count === 1 ? "" : "s"}` : ""));
    cell.append(el("span", "cal-number", date.getDate()));
    const marker = dotFor(day);
    if (marker) cell.append(marker);
    cells.push(cell);
  }
  refill($("cal-grid"), cells);
}

function drawList() {
  $("cal-day-title").textContent = dateOf(selected).toLocaleDateString([], { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const mine = [...reminders.values()].filter((reminder) => reminder.date === selected).sort((a, b) => a.time.localeCompare(b.time));
  $("cal-list").hidden = !mine.length;
  refill($("cal-list"), mine.map((reminder) => {
    const state = alertOf(reminder);
    const item = el("li", "cal-item" + (state === "done" ? " done" : ""));
    const row = el("div", "cal-row");
    const done = el("button", "cal-done");
    done.type = "button";
    done.dataset.key = "done:" + reminder.id;
    done.setAttribute("role", "checkbox");
    done.setAttribute("aria-checked", String(state === "done"));
    done.setAttribute("aria-label", "Done");
    done.onclick = () => changeReminder(reminder.id, { done: !reminder.done });
    const text = el("button", "cal-text", reminder.text);
    text.type = "button";
    text.dataset.key = "edit:" + reminder.id;
    text.onclick = () => editReminder(reminder.id);
    row.append(done, el("span", "cal-time", reminder.time), state === "alert" ? dot("red") : state === "snoozed" ? dot("grey") : "", text);
    if (state === "alert" || state === "snoozed") {
      const snooze = el("button", "cal-snooze", "Snooze");
      snooze.type = "button";
      snooze.dataset.key = "snooze:" + reminder.id;
      snooze.setAttribute("aria-expanded", String(snoozing === reminder.id));
      snooze.onclick = () => { snoozing = snoozing === reminder.id ? null : reminder.id; drawList(); };
      row.append(snooze);
    }
    item.append(row);
    if (state === "snoozed") item.append(el("p", "cal-note", `Snoozed until ${clockTime(reminder.snoozed)}`));
    if (snoozing === reminder.id) {
      const choices = el("div", "cal-snooze-choices");
      for (const [name, length] of SNOOZES) {
        const choice = el("button", "cal-snooze-choice", name);
        choice.type = "button";
        choice.dataset.key = `snooze:${reminder.id}:${name}`;
        choice.onclick = () => { snoozing = null; changeReminder(reminder.id, { snoozed: clock.now() + length }); };
        choices.append(choice);
      }
      item.append(choices);
    }
    return item;
  }));
}

function drawForm() {
  const reminder = editing && reminders.get(editing);
  if (editing && !reminder) editing = null;
  $("cal-form-title").textContent = reminder ? "Edit reminder" : "New reminder";
  $("cal-delete").hidden = $("cal-cancel").hidden = !reminder;
  $("cal-text").value = reminder ? reminder.text : "";
  $("cal-date").value = reminder ? reminder.date : selected;
  // A new reminder today starts at the next full hour; on another day, at 09:00.
  const next = new Date(clock.now());
  next.setHours(next.getHours() + 1, 0, 0, 0);
  $("cal-time").value = reminder ? reminder.time : selected === today() && dayOf(next) === selected ? next.toTimeString().slice(0, 5) : "09:00";
}

function drawUndo() {
  $("cal-undo").hidden = !deleted;
  if (deleted) $("cal-undo-text").textContent = `Deleted “${deleted.text}”.`;
}

function drawCalendar() {
  drawGrid();
  drawList();
  drawUndo();
}

// Redraws what depends on the time: call it when the clock moves on or reminders change.
function renderReminders() {
  notifyNew();
  drawBadge();
  if ($("calendar-dialog").open) drawCalendar();
}

function selectDay(day) {
  selected = day;
  month = dateOf(day);
  editing = snoozing = deleted = null;
  drawCalendar();
  drawForm();
}

function openCalendar(day) {
  selectDay(day || today());
  $("calendar-dialog").showModal();
}

function moveMonth(by) {
  month = new Date(month.getFullYear(), month.getMonth() + by, 1);
  drawGrid();
}

function editReminder(id) {
  editing = id;
  snoozing = deleted = null;
  drawUndo();
  drawForm();
  $("cal-text").focus();
}

function changeReminder(id, changes) {
  const reminder = reminders.get(id);
  if (!reminder) return;
  const changed = { ...reminder, ...changes, updated: Date.now() };
  saveReminder(changed);
  if ("done" in changes) handleQuietly(changed); // you are looking at it
  renderReminders();
}

function submitReminder(event) {
  event.preventDefault();
  const values = { text: $("cal-text").value, date: $("cal-date").value, time: $("cal-time").value };
  const old = editing && reminders.get(editing);
  const now = Date.now();
  // Moving a reminder starts it afresh: a snooze belongs to the time it was made for.
  const moved = old && (old.date !== values.date || old.time !== values.time);
  const reminder = cleanReminder(old
    ? { ...old, ...values, snoozed: moved ? 0 : old.snoozed, updated: now }
    : { ...values, id: newId(), done: false, snoozed: 0, created: now, updated: now });
  if (!reminder) return;
  saveReminder(reminder);
  if (!old) askToNotify(reminder);
  selectDay(reminder.date);
  renderReminders();
  $("cal-text").focus();
}

function deleteReminder() {
  const reminder = reminders.get(editing);
  if (!reminder) return;
  eraseReminder(reminder.id);
  selectDay(selected);
  deleted = reminder;
  drawUndo();
  renderReminders();
}

function undoDelete() {
  if (!deleted) return;
  saveReminder({ ...deleted, updated: Date.now() });
  selectDay(deleted.date);
  renderReminders();
}

function startReminders() {
  markAlertsSeen();
  $("calendar-button").onclick = () => openCalendar();
  $("cal-prev").onclick = () => moveMonth(-1);
  $("cal-next").onclick = () => moveMonth(1);
  $("cal-today").onclick = () => selectDay(today());
  $("cal-close").onclick = () => $("calendar-dialog").close();
  $("cal-grid").addEventListener("click", (event) => {
    const cell = event.target.closest(".cal-day");
    if (cell) selectDay(cell.dataset.day);
    $("cal-grid").querySelector(`[data-day="${cell?.dataset.day}"]`)?.focus({ preventScroll: true });
  });
  $("cal-form").onsubmit = submitReminder;
  $("cal-cancel").onclick = () => { editing = null; drawForm(); };
  $("cal-delete").onclick = deleteReminder;
  $("cal-undo-button").onclick = undoDelete;
  renderReminders();
  // An alert can begin while the page is open.
  setInterval(renderReminders, 30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) renderReminders(); });
}
