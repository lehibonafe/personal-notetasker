"use strict";

// The tasks, on the right: a table, or a board with a column per status. Tasks are kept
// apart from notes, each under its own key in localStorage.
// Uses the helpers in app.js, which loads after this file and calls startTasks().

const TASK_KEY = "plain-notes:task:";
const TASK_VIEW_KEY = "plain-notes:task-view"; // "table" or "board"

const STATUSES = { todo: "To Do", doing: "In progress", done: "Done" };
const PRIORITIES = { high: "High", medium: "Medium", low: "Low" };

// id -> { id, text, due, time, status, priority, notes, created, updated }
// due is "2026-12-31" or null, time "13:30" or null, priority may be null
const tasks = new Map();

/* ---------- Dates ---------- */

// A day as the date fields write it, in this device's time zone.
const dayOf = (date) =>
  `${String(date.getFullYear()).padStart(4, "0")}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

function dateOf(day) {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date);
}

const isDay = (value) => typeof value === "string" && /^[1-9]\d{3}-\d\d-\d\d$/.test(value) && dayOf(dateOf(value)) === value;

function formatDue(day) {
  const now = new Date();
  const near = (days) => dayOf(new Date(now.getFullYear(), now.getMonth(), now.getDate() + days));
  const name = { [near(-1)]: "Yesterday", [near(0)]: "Today", [near(1)]: "Tomorrow" }[day];
  if (name) return name;
  const options = { weekday: "short", day: "numeric", month: "short" };
  if (dateOf(day).getFullYear() !== now.getFullYear()) options.year = "numeric";
  return dateOf(day).toLocaleDateString([], options);
}

const isTime = (value) => typeof value === "string" && /^([01]\d|2[0-3]):[0-5]\d$/.test(value);

function isLate({ due, time, status }) {
  if (!due || status === "done") return false;
  const now = new Date();
  const today = dayOf(now);
  return due < today || (due === today && Boolean(time) && time < now.toTimeString().slice(0, 5));
}

/* ---------- Storage ---------- */

// Returns a well-formed task from stored data, or null. Older tasks were only done or not.
function cleanTask(raw) {
  if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || !raw.id) return null;
  if (typeof raw.text !== "string" || !raw.text.trim()) return null;
  const number = (value) => (Number.isFinite(value) ? value : 0);
  const due = isDay(raw.due) ? raw.due : null;
  return {
    id: raw.id,
    text: raw.text.trim(),
    due,
    time: due && isTime(raw.time) ? raw.time : null,
    status: Object.hasOwn(STATUSES, raw.status) ? raw.status : raw.done === true ? "done" : "todo",
    priority: Object.hasOwn(PRIORITIES, raw.priority) ? raw.priority : null,
    notes: typeof raw.notes === "string" ? raw.notes.trim() : "",
    created: number(raw.created),
    updated: number(raw.updated),
  };
}

function saveTask(task) {
  tasks.set(task.id, task);
  store(TASK_KEY + task.id, task);
}

function eraseTask(id) {
  tasks.delete(id);
  sync?.erased("task:" + id);
  try { localStorage.removeItem(TASK_KEY + id); } catch { /* already reported by load() */ }
}

const openTasks = () => [...tasks.values()].filter((task) => task.status !== "done");

/* ---------- Changing tasks ---------- */

function showTaskChange() {
  renderTabs(); // the count
  renderTasks();
}

const focusTask = (key) =>
  [...$("task-list").querySelectorAll("[data-key]")].find((node) => node.dataset.key === key)?.focus({ preventScroll: true });

function newTask(values) {
  const now = Date.now();
  const task = cleanTask({ ...values, id: newId(), created: now, updated: now });
  if (task) saveTask(task);
  return task;
}

function changeTask(id, changes) {
  const task = tasks.get(id);
  if (!task) return;
  saveTask({ ...task, ...changes, updated: Date.now() });
  showTaskChange();
}

function deleteTasks(gone) {
  gone.forEach((task) => eraseTask(task.id));
  showTaskChange();
  showToast(gone.length === 1 ? "Task deleted" : `${gone.length} tasks deleted`, () => {
    gone.forEach(saveTask);
    showTaskChange();
  });
}

/* ---------- The box for adding or changing a task ---------- */

let editedTask = null; // as it was when the box was opened; null for a new one

function openTaskDialog(task, status = "todo") {
  editedTask = task;
  const shown = task || { text: "", due: "", time: "", status, priority: "", notes: "" };
  $("task-dialog-title").textContent = task ? "Edit task" : "New task";
  $("edit-text").value = shown.text;
  $("edit-due").value = shown.due || "";
  $("edit-time").value = shown.time || "";
  $("edit-status").value = shown.status;
  $("edit-priority").value = shown.priority || "";
  $("edit-notes").value = shown.notes;
  $("edit-delete").hidden = !task;
  $("task-dialog").showModal();
  $("edit-text").focus();
}

function submitTask(event) {
  event.preventDefault();
  const values = {
    text: $("edit-text").value, due: $("edit-due").value, time: $("edit-time").value, status: $("edit-status").value,
    priority: $("edit-priority").value, notes: $("edit-notes").value,
  };
  if (!values.text.trim()) return $("edit-text").focus();
  $("task-dialog").close();
  let task = editedTask;
  if (task) {
    // Only what was changed here, as the rest may have been changed elsewhere meanwhile.
    const wanted = cleanTask({ ...task, ...values });
    const changed = Object.keys(values).filter((name) => JSON.stringify(wanted[name]) !== JSON.stringify(task[name]));
    const now = tasks.get(task.id) || task;
    if (changed.length) saveTask(cleanTask({ ...now, ...Object.fromEntries(changed.map((name) => [name, wanted[name]])), updated: Date.now() }));
  } else {
    task = newTask(values);
  }
  showTaskChange();
  focusTask("open:" + task.id);
}

function deleteEdited() {
  $("task-dialog").close();
  const task = tasks.get(editedTask.id);
  if (task) deleteTasks([task]);
  $("task-new").focus();
}

/* ---------- Rendering ---------- */

// Drawn like the notes' icons. The stroke is thicker because they are smaller, so the lines look as heavy.
const TASK_ICON = (path, size = 16) =>
  `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;

const LABEL_ICONS = {
  todo: '<circle cx="12" cy="12" r="8.5"/>',
  doing: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>',
  done: '<circle cx="12" cy="12" r="8.5"/><path d="M8 12.5l3 3 5-6.5"/>',
  high: '<path d="M12 20V4M5 11l7-7 7 7"/>',
  medium: '<path d="M5 9h14M5 15h14"/>',
  low: '<path d="M12 4v16M5 13l7 7 7-7"/>',
};

// A status or priority with its icon. Without a value it is just the text.
function labelChip(className, value, text) {
  const chip = el("span", `chip ${className}-${value || "none"}`, text);
  if (value) chip.insertAdjacentHTML("afterbegin", TASK_ICON(LABEL_ICONS[value], 14));
  return chip;
}

const order = (names) => (name) => (name ? Object.keys(names).indexOf(name) : 99);
const byText = (a, b) => a.localeCompare(b, undefined, { sensitivity: "base", numeric: true });

// The table's columns. Those with a compare can be sorted by; what is empty always comes last.
const COLUMNS = [
  { key: "text", name: "Tasks", icon: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 12.5l3 3 5-6.5"/>', compare: (a, b) => byText(a.text, b.text) },
  { key: "due", name: "Deadline", icon: '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M8 3v4M16 3v4"/>', empty: (task) => !task.due,
    compare: (a, b) => `${a.due} ${a.time || "24"}`.localeCompare(`${b.due} ${b.time || "24"}`) },
  { key: "status", name: "Status", icon: LABEL_ICONS.doing,
    compare: (a, b) => order(STATUSES)(a.status) - order(STATUSES)(b.status) },
  { key: "priority", name: "Priority", icon: '<path d="M5 21V4h13l-3 4.5 3 4.5H5"/>', empty: (task) => !task.priority,
    compare: (a, b) => order(PRIORITIES)(a.priority) - order(PRIORITIES)(b.priority) },
  { key: "notes", name: "Notes", icon: '<rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M9 8h6M9 12h6M9 16h3"/>' },
];

let taskView = "table";
let sortBy = { key: "due", down: false };

function sorted(list, { key, down } = sortBy) {
  const { compare, empty = () => false } = COLUMNS.find((column) => column.key === key);
  return list.sort((a, b) => empty(a) - empty(b) || (empty(a) ? 0 : compare(a, b) * (down ? -1 : 1)) || a.created - b.created);
}

// A coloured label with the browser's own menu lying over it, unseen.
function chooser(task, field, names, empty) {
  const value = task[field];
  const chip = labelChip(field, value, value ? names[value] : empty);
  const select = el("select");
  select.dataset.key = `${field}:${task.id}`;
  select.setAttribute("aria-label", `${field === "status" ? "Status" : "Priority"} of ${task.text}`);
  select.append(...(empty ? [new Option("None", "")] : []), ...Object.entries(names).map(([key, name]) => new Option(name, key)));
  select.value = value || "";
  select.onchange = () => changeTask(task.id, { [field]: select.value || null });
  chip.append(select);
  return chip;
}

function openButton(task) {
  const button = el("button", "task-open");
  button.type = "button";
  button.title = "Edit task";
  button.dataset.key = "open:" + task.id;
  button.append(el("span", "task-text", task.text));
  return button;
}

function deadline(task) {
  if (!task.due) return "";
  return el("span", isLate(task) ? "task-due late" : "task-due", [formatDue(task.due), task.time].filter(Boolean).join(" "));
}

// Clicking anywhere on a task opens it, except on its menus or at the end of selecting its text.
function opensTask(node, task) {
  node.onclick = (event) => {
    const selection = getSelection();
    const selecting = String(selection) && node.contains(selection.anchorNode) && !event.target.closest("button");
    if (!event.target.closest("select") && !selecting) openTaskDialog(tasks.get(task.id) || task);
  };
}

function taskTable() {
  const table = el("table", "task-table");
  const head = el("tr");
  for (const { key, name, icon, compare } of COLUMNS) {
    const cell = el("th");
    cell.scope = "col";
    const title = el(compare ? "button" : "span", "column", name);
    title.insertAdjacentHTML("afterbegin", TASK_ICON(icon));
    if (compare) {
      title.type = "button";
      title.title = `Sort by ${name.toLowerCase()}`;
      title.dataset.key = "sort:" + key;
      title.onclick = () => {
        sortBy = { key, down: sortBy.key === key && !sortBy.down };
        renderTasks();
      };
      if (sortBy.key === key) {
        cell.setAttribute("aria-sort", sortBy.down ? "descending" : "ascending");
        title.append(el("span", "sorted", sortBy.down ? "↓" : "↑"));
      }
    }
    cell.append(title);
    head.append(cell);
  }
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const task of sorted([...tasks.values()])) {
    const row = el("tr", "task");
    const cells = [
      [openButton(task)], [deadline(task)], [chooser(task, "status", STATUSES)], [chooser(task, "priority", PRIORITIES, "–")],
      [el("span", "task-notes", task.notes)],
    ];
    row.append(...cells.map((content) => {
      const cell = el("td");
      cell.append(...content);
      return cell;
    }));
    opensTask(row, task);
    body.append(row);
  }
  return table;
}

function taskBoard() {
  const board = el("div", "task-board");
  for (const [status, name] of Object.entries(STATUSES)) {
    const inside = sorted([...tasks.values()].filter((task) => task.status === status), { key: "due", down: false });
    const column = el("section");
    const heading = el("h3");
    heading.append(labelChip("status", status, name), el("span", "count", inside.length));
    const list = el("ul");
    for (const task of inside) {
      const card = el("li", "task card");
      const labels = el("div", "labels");
      labels.append(chooser(task, "status", STATUSES), chooser(task, "priority", PRIORITIES, "–"));
      card.append(openButton(task), deadline(task), labels);
      opensTask(card, task);
      list.append(card);
    }
    const add = el("button", "add-task", "+ New task");
    add.type = "button";
    add.dataset.key = "add:" + status;
    add.setAttribute("aria-label", `New task: ${name}`);
    add.onclick = () => openTaskDialog(null, status);
    column.append(heading, list, add);
    board.append(column);
  }
  return board;
}

// What the page shows that changes by itself as time passes.
const timely = () => dayOf(new Date()) + [...tasks.values()].filter(isLate).length;

function renderTasks() {
  $("task-list").dataset.timely = timely();
  for (const name of ["table", "board"]) $(`view-${name}`).setAttribute("aria-pressed", String(taskView === name));
  $("tasks-clear").hidden = openTasks().length === tasks.size;
  refill($("task-list"), [taskView === "table" ? taskTable() : taskBoard()]);
}

function showTaskView(name) {
  taskView = name;
  saveSetting(TASK_VIEW_KEY, name);
  renderTasks();
}

// Gives the tasks the open note's room too.
function widenTasks(wide) {
  document.body.classList.toggle("tasks-wide", wide);
  label($("tasks-widen"), wide ? "Show the note beside the tasks" : "Use the full width for tasks");
  $("tasks-widen").setAttribute("aria-pressed", String(wide));
}

function startTasks() {
  if (readSetting(TASK_VIEW_KEY) === "board") taskView = "board";
  widenTasks(false);
  $("view-table").onclick = () => showTaskView("table");
  $("view-board").onclick = () => showTaskView("board");
  $("tasks-widen").onclick = () => widenTasks(!document.body.classList.contains("tasks-wide"));
  $("list").addEventListener("click", () => widenTasks(false)); // even for the note that is already open
  $("task-new").onclick = () => openTaskDialog(null);
  $("tasks-clear").onclick = () => deleteTasks([...tasks.values()].filter((task) => task.status === "done"));
  $("edit-status").append(...Object.entries(STATUSES).map(([key, name]) => new Option(name, key)));
  $("edit-priority").append(new Option("None", ""), ...Object.entries(PRIORITIES).map(([key, name]) => new Option(name, key)));
  $("edit-form").onsubmit = submitTask;
  $("edit-cancel").onclick = () => $("task-dialog").close();
  $("edit-delete").onclick = deleteEdited;
  // A deadline can pass while the page is open.
  setInterval(() => { if ($("task-list").dataset.timely !== timely()) renderTasks(); }, 30000);
}
