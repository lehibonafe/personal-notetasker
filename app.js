"use strict";

// Notes live in this browser's localStorage. Each note has its own key, so two
// open tabs editing different notes never overwrite each other.
const PREFIX = "plain-notes:";
const NOTE_KEY = PREFIX + "note:";
const FOLDERS_KEY = PREFIX + "folders";
const THEME_KEY = PREFIX + "theme"; // also read by the script in index.html
const LOOSE_KEY = PREFIX + "loose-files"; // id -> when it was taken out of a note

const $ = (id) => document.getElementById(id);

const notes = new Map(); // id -> { id, body, folderId, pinned, created, updated, deleted, files }
let folders = [];        // [{ id, name }]
let inTasks = false;     // on a phone, whether the Tasks tab is shown instead of Notes
let view = "all";        // what was last clicked in the sidebar: "all", "trash", or a folder id
let viewShown = false;   // whether All notes or Trash is dropped down to show its notes
let query = "";
let openId = null;
let sync = null;         // set at the end, if config.js is filled in

/* ---------- Storage ---------- */

function showProblem(text) {
  $("problem").textContent = text;
  $("problem").hidden = false;
}

function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    $("problem").hidden = true;
    sync?.soon();
    return true;
  } catch {
    showProblem("This browser could not save your changes. Its storage may be full or turned off.");
    return false;
  }
}

function parse(text) {
  try { return JSON.parse(text); } catch { return null; }
}

// Returns a well-formed note from stored data, or null. Notes have no title of their own any more:
// an older note's title becomes a heading on its first line.
function cleanNote(raw) {
  if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || !raw.id) return null;
  const time = (value) => (Number.isFinite(value) && Math.abs(value) < 8e15 ? value : 0);
  const title = typeof raw.title === "string" ? raw.title.trim().replace(/\s+/g, " ") : "";
  const body = typeof raw.body === "string" ? raw.body : "";
  return {
    id: raw.id,
    body: title ? `# ${title}${body ? "\n" + body : ""}` : body,
    folderId: typeof raw.folderId === "string" ? raw.folderId : null,
    pinned: raw.pinned === true,
    created: time(raw.created),
    updated: time(raw.updated),
    deleted: raw.deleted === true,
    files: cleanFiles(raw.files),
  };
}

function cleanFiles(raw) {
  if (!Array.isArray(raw)) return [];
  const files = raw
    .filter((f) => f && typeof f.id === "string" && /^[a-z0-9]+$/i.test(f.id))
    .map((f) => ({
      id: f.id,
      name: typeof f.name === "string" && f.name ? f.name : "file",
      type: typeof f.type === "string" ? f.type : "",
      size: Number.isFinite(f.size) ? f.size : 0,
    }));
  files.forEach((file) => fileInfo.set(file.id, file));
  return files;
}

function cleanFolders(raw) {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((f) => f && typeof f.id === "string" && f.id && typeof f.name === "string" && f.name.trim())
    .map((f) => ({ id: f.id, name: f.name.trim().slice(0, 60) }));
}

function load() {
  notes.clear();
  tasks.clear();
  reminders.clear();
  try {
    folders = cleanFolders(parse(localStorage.getItem(FOLDERS_KEY)));
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      const task = key.startsWith(TASK_KEY) && cleanTask(parse(localStorage.getItem(key)));
      if (task) tasks.set(task.id, task);
      const reminder = key.startsWith(REMINDER_KEY) && cleanReminder(parse(localStorage.getItem(key)));
      if (reminder) reminders.set(reminder.id, reminder);
      if (!key.startsWith(NOTE_KEY)) continue;
      const note = cleanNote(parse(localStorage.getItem(key)));
      if (note) notes.set(note.id, note);
    }
  } catch {
    showProblem("This browser is blocking storage, so notes cannot be saved here. Try a normal (not private) window.");
  }
}

const saveNote = (note) => store(NOTE_KEY + note.id, note);
const saveFolders = () => store(FOLDERS_KEY, folders);

// Two copies of a note can share a file.
function eraseUnused(files) {
  const used = new Set([...notes.values()].flatMap((n) => n.files.map((f) => f.id)));
  files.filter((f) => !used.has(f.id)).forEach((f) => eraseFile(f.id));
}

function eraseNote(id) {
  const files = notes.get(id)?.files || [];
  notes.delete(id);
  eraseUnused(files);
  sync?.erased("note:" + id);
  try { localStorage.removeItem(NOTE_KEY + id); } catch { /* already reported by load() */ }
}

const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10);

/* ---------- Helpers ---------- */

const folderOf = (note) => folders.find((f) => f.id === note.folderId) || null;
const isBlank = (note) => !note.body.trim() && !note.files.length;
const inTrash = () => [...notes.values()].filter((n) => n.deleted);

function notesIn(which) {
  return [...notes.values()].filter((n) => {
    if (which === "trash") return n.deleted;
    if (n.deleted) return false;
    if (which === "all") return true;
    return folderOf(n)?.id === which;
  });
}

const searchWords = () => query.toLowerCase().split(/\s+/).filter(Boolean);

// Matches any of the words searched for, or null when not searching.
function searchPattern() {
  const words = searchWords().sort((a, b) => b.length - a.length);
  return words.length ? new RegExp(words.map((w) => w.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&")).join("|"), "giu") : null;
}

// Text with the words searched for marked.
function marked(className, text, pattern) {
  const node = el("span", className);
  let from = 0;
  for (const match of pattern ? text.matchAll(pattern) : []) {
    node.append(text.slice(from, match.index), el("mark", "", match[0]));
    from = match.index + match[0].length;
  }
  node.append(text.slice(from));
  return node;
}

function visibleNotes() {
  const words = searchWords();
  const found = words.length
    ? notesIn("all").filter((n) => {
        const text = [withoutTags(n.body), ...n.files.map((f) => f.name)].join("\n").toLowerCase();
        return words.every((w) => text.includes(w));
      })
    : notesIn(view);
  return found.sort((a, b) => b.pinned - a.pinned || b.updated - a.updated);
}

function titleOf(note) {
  return plainText(note.body).trim().split("\n")[0].slice(0, 100) || note.files[0]?.name || "Untitled note";
}

// A copy of a note, its name marked with these words: added to its heading, or a new heading if it starts without one.
function copyOf(note, words) {
  const [first, ...rest] = note.body.split("\n");
  const body = /^#{1,6} \S/.test(first) ? [`${first} ${words}`, ...rest].join("\n") : `# ${titleOf(note)} ${words}${note.body ? "\n" + note.body : ""}`;
  return { ...note, id: newId(), body, pinned: false };
}

function previewOf(note, pattern) {
  const text = plainText(note.body).trim();
  const rest = text.split("\n").slice(1).join(" ");
  if (pattern) {
    // Start near the first word found, so it is in view.
    const line = rest.replace(/\s+/g, " ");
    const at = line.search(pattern);
    const start = at > 25 ? line.indexOf(" ", at - 15) + 1 : 0;
    if (start > 0) return "…" + line.slice(Math.min(start, at), at + 160).trim();
  }
  return rest.slice(0, 160).replace(/\s+/g, " ").trim();
}

function formatDate(time) {
  const date = new Date(time);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  const options = { day: "numeric", month: "short" };
  if (date.getFullYear() !== now.getFullYear()) options.year = "numeric";
  return date.toLocaleDateString([], options);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Replaces a container's children without dropping keyboard focus or scroll position.
function refill(container, children) {
  const focused = container.contains(document.activeElement) ? document.activeElement.dataset.key : null;
  const { scrollLeft } = container;
  container.replaceChildren(...children);
  container.scrollLeft = scrollLeft;
  if (focused) {
    [...container.querySelectorAll("[data-key]")].find((n) => n.dataset.key === focused)?.focus({ preventScroll: true });
  }
}

/* ---------- Rendering ---------- */

const KEBAB_ICON = '<svg viewBox="0 0 20 20" width="20" height="20" fill="currentColor" aria-hidden="true"><circle cx="10" cy="4" r="1.75"/><circle cx="10" cy="10" r="1.75"/><circle cx="10" cy="16" r="1.75"/></svg>';

const FOLDER_ICON = (path) =>
  `<svg class="folder-icon" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
const CLOSED_FOLDER = FOLDER_ICON('<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>');
const OPEN_FOLDER = FOLDER_ICON('<path d="M3 17V7a2 2 0 0 1 2-2h4l2 2.5h6a2 2 0 0 1 2 2V11"/><path d="M3 17l2.6-5.2A1.5 1.5 0 0 1 7 11h14l-2.6 6.2A3 3 0 0 1 15.6 19H5a2 2 0 0 1-2-2z"/>');

function renderViews() {
  closeFolderMenu();
  const items = [["all", "All notes"], ...folders.map((f) => [f.id, f.name]), ["trash", "Trash"]];

  const buttons = items.map(([id, name]) => {
    const button = el("button", "view");
    button.type = "button";
    button.dataset.key = id;
    const folder = folders.find((f) => f.id === id);
    const opened = notes.get(openId);
    const open = folder ? Boolean(opened && !opened.deleted && opened.folderId === id) : id === view && viewShown && !query.trim();
    button.append(el("span", "name", name));
    if (!folder) { // a folder has one note: nothing to drop down or count
      button.setAttribute("aria-expanded", String(open));
      button.append(el("span", "count", notesIn(id).length));
    }
    if (id === "trash") {
      // The same icon the Delete note button uses.
      button.firstChild.prepend($("trash").querySelector("svg").cloneNode(true));
      button.classList.add("trash");
    } else {
      button.insertAdjacentHTML("afterbegin", open ? OPEN_FOLDER : CLOSED_FOLDER);
    }
    if (id === view && !query.trim()) button.setAttribute("aria-current", "true");
    button.onclick = () => showView(id);
    if (!folder) return button;

    const kebab = el("button", "folder-kebab");
    kebab.type = "button";
    kebab.dataset.key = "kebab:" + id;
    kebab.title = "Folder options";
    kebab.setAttribute("aria-label", `Options for ${name}`);
    kebab.setAttribute("aria-haspopup", "menu");
    kebab.setAttribute("aria-expanded", "false");
    kebab.innerHTML = KEBAB_ICON;
    kebab.onclick = () => (menuFor?.kebab === kebab ? closeFolderMenu() : openFolderMenu(folder, kebab));
    const row = el("div", "folder");
    row.append(button, kebab);
    return row;
  });

  const add = el("button", "add-folder", "+ New folder");
  add.type = "button";
  add.dataset.key = "+";
  add.onclick = () => openFolderDialog(null);
  if (matchMedia("(hover: hover)").matches) add.title = /Mac|iPhone|iPad/.test(navigator.platform) ? "New folder (⌥⇧N)" : "New folder (Alt+Shift+N)";
  buttons.splice(-1, 0, add); // Trash stays last.

  const pane = $("list-pane");
  const searching = Boolean(query.trim());
  pane.hidden = !searching && !viewShown;
  if (!searching) {
    const at = buttons.findIndex((item) => item.dataset.key === view || item.firstChild.dataset?.key === view);
    buttons.splice(at + 1, 0, pane);
  }
  refill($("views"), buttons);
  if (searching) $("views").before(pane);
}

// Leaving the text can save it, which redraws the list. In the middle of a click on the
// list that would lose the click, so the redraw waits until the click is over.
let listPressed = false;
let listWaiting = false;

function releaseList() {
  listPressed = false;
  if (listWaiting) renderList();
}

function renderList() {
  listWaiting = listPressed;
  if (listPressed) return;
  const searching = Boolean(query.trim());
  const folder = folders.find((f) => f.id === view);
  const found = visibleNotes();
  const pattern = searchPattern();
  noteEditor?.highlight(pattern);

  // Not shown on the page: the list is under its folder. This names the list for screen readers.
  $("list-pane").setAttribute("aria-label", searching
    ? "Search results"
    : { all: "All notes", trash: "Trash" }[view] || folder.name);

  const actions = [];
  const action = (text, onclick) => {
    const button = el("button", "", text);
    button.type = "button";
    button.dataset.key = text;
    button.onclick = onclick;
    actions.push(button);
  };
  if (!searching && view === "trash" && found.length) action("Empty trash", emptyTrash);
  refill($("list-actions"), actions);

  refill($("list"), found.map((note) => {
    const link = el("a");
    link.href = "#" + encodeURIComponent(note.id);
    link.dataset.key = note.id;
    if (note.id === openId) link.setAttribute("aria-current", "true");
    link.append(marked("note-title", titleOf(note), pattern));
    const preview = previewOf(note, pattern);
    if (preview) link.append(marked("note-preview", preview, pattern));
    const namedFile = pattern && note.files.find((f) => f.name.search(pattern) >= 0)?.name;
    const attached = namedFile || (note.files.length === 1 ? "1 file" : note.files.length && note.files.length + " files");
    const meta = [note.pinned && "Pinned", formatDate(note.updated), attached, (searching || view === "all") && folderOf(note)?.name];
    const details = el("span", "note-meta");
    meta.filter(Boolean).forEach((part, i) => details.append(i ? " · " : "", part === namedFile ? marked("", part, pattern) : part));
    link.append(details);
    const item = el("li");
    item.append(link);
    return item;
  }));

  $("list-empty").hidden = found.length > 0;
  $("list-empty").textContent = searching
    ? "No notes match your search."
    : view === "trash" ? "Trash is empty." : "No notes here yet.";
}

function renderEditor() {
  const note = notes.get(openId);
  document.body.classList.toggle("note-open", Boolean(note));
  $("editor").hidden = !note;
  $("no-note").hidden = Boolean(note);
  document.title = note ? titleOf(note) + " – Notes" : inTasks ? "Tasks" : "Notes";
  if (!note) return;

  noteEditor?.show(note.id, bodyWithFiles(note), note.deleted);
  contents?.update(note.id);

  $("pin").classList.toggle("on", note.pinned);
  label($("pin"), note.pinned ? "Unpin note" : "Pin note");
  for (const id of ["pin", "bold", "italic", "colour", "draw", "trash"]) $(id).hidden = note.deleted;
  if (!noteEditor) for (const id of ["bold", "italic", "colour", "draw"]) $(id).hidden = true;
  for (const id of ["restore", "delete-forever"]) $(id).hidden = !note.deleted;
  renderStatus(note);
}

function renderStatus(note) {
  if (note.deleted) $("status").textContent = "In trash. Restore it to edit.";
  else if (!$("problem").hidden) $("status").textContent = "Not saved";
  else if (isBlank(note)) $("status").textContent = "Saves as you type";
  else $("status").textContent = "Saved " + formatDate(note.updated);
}

function renderTabs() {
  document.body.classList.toggle("tasks-open", inTasks);
  for (const [tab, shown] of [[$("notes-tab"), !inTasks], [$("tasks-tab"), inTasks]]) {
    if (shown) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  $("tasks-count").textContent = openTasks().length || "";
}

function render() {
  if (!["all", "trash"].includes(view) && !folders.some((f) => f.id === view)) view = "all";
  renderTabs();
  renderViews();
  renderList();
  renderEditor();
  renderTasks();
}

/* ---------- Moving around ---------- */

// Opens a folder's note. All notes and Trash drop down to show their notes, or close if they are open.
function showView(id) {
  if (folders.some((f) => f.id === id)) return openFolder(id);
  viewShown = id !== view || !viewShown || Boolean(query.trim());
  view = id;
  query = $("search").value = "";
  render();
}

// The open note is in the address (#id), so the browser's Back button works. #tasks is the Tasks tab on a phone.
function followAddress() {
  let id = location.hash.slice(1);
  try { id = decodeURIComponent(id); } catch { /* use as typed */ }
  if (id !== openId) drawPad?.finish(); // Back was pressed while drawing; this begins saving it
  const previous = notes.get(openId);
  if (previous && previous.id !== id && !previous.deleted && isBlank(previous) && !attaching.has(previous.id)) eraseNote(previous.id);
  const changed = id !== openId;
  inTasks = id === "tasks";
  openId = !inTasks && notes.has(id) ? id : null;
  if (changed && openId) widenTasks(false);
  render();
  if (changed) $("body").scrollTop = 0;
}

function closeNote() {
  history.replaceState(null, "", location.pathname + location.search);
  followAddress();
}

/* ---------- Notes ---------- */

function openNote(id) {
  location.hash = encodeURIComponent(id);
  followAddress();
}

function startNote(folderId) {
  const now = Date.now();
  const note = {
    id: newId(), title: "", body: "", folderId,
    pinned: false, created: now, updated: now, deleted: false, files: [],
  };
  notes.set(note.id, note); // first written to storage once something is typed
  openNote(note.id);
  $("title").focus();
}

// A note in no folder, as each folder has only its own one.
function createNote() {
  view = "all";
  viewShown = true;
  query = $("search").value = "";
  startNote(null);
}

// Opens a folder's one note, or starts it.
function openFolder(id) {
  view = id;
  viewShown = false;
  query = $("search").value = "";
  const inside = notesIn(id);
  const note = inside.find((n) => !isBlank(n)) || inside[0];
  if (note) openNote(note.id);
  else startNote(id);
}

// Joins the notes of any folder that has several (from before folders had one note each, or from another device)
// into the oldest, each under its title. The others go to the trash, as a safety copy.
// Every device gives the same result, and a note whose text is already in the joined one is not added again.
function mergeFolders() {
  let merged = false;
  for (const folder of folders) {
    const [kept, ...rest] = notesIn(folder.id).filter((n) => !isBlank(n))
      .sort((a, b) => a.created - b.created || (a.id < b.id ? -1 : 1));
    if (!rest.length) continue;
    merged = true;
    kept.body = bodyWithFiles(kept);
    for (const note of rest) {
      const title = note.title.trim();
      const section = [title && "# " + title, bodyWithFiles(note)].filter(Boolean).join("\n");
      if (!kept.body.includes(section)) kept.body = [closeFence(kept.body), section].filter((text) => text.trim()).join("\n\n");
      kept.files = [...kept.files, ...note.files.filter((file) => !kept.files.some((other) => other.id === file.id))];
      kept.pinned ||= note.pinned;
      kept.updated = Math.max(kept.updated, note.updated);
    }
    if (!saveNote(kept)) continue; // storage is full: leave the others where they are
    for (const note of rest) {
      note.deleted = true;
      note.folderId = null;
      saveNote(note);
      if (location.hash === "#" + encodeURIComponent(note.id)) history.replaceState(null, "", "#" + encodeURIComponent(kept.id));
    }
  }
  if (merged) showToast("Each folder now has one note. Its notes were joined, and the originals are in the trash.");
  return merged;
}

// A fence of code never closed would take in the text joined after it.
function closeFence(text) {
  const { open } = findFences(text);
  return open < 0 ? text : `${text}\n${text.slice(open).match(/^`+/)[0]}`;
}

// If its folder has another note by now, it comes back outside the folder.
function restoreNote(id) {
  const note = notes.get(id);
  if (!note) return;
  const taken = folderOf(note) && notesIn(note.folderId).some((n) => !isBlank(n));
  changeNote(id, taken ? { deleted: false, folderId: null } : { deleted: false });
}

function editNote() {
  const note = notes.get(openId);
  if (!note || note.deleted || !noteEditor) return;
  const before = note.files;
  note.body = noteEditor.text();
  note.files = infoOf(filesIn(note.body));
  keepForNow(before.filter((file) => !note.files.some((other) => other.id === file.id)));
  note.updated = Date.now();
  saveNote(note);
  document.title = titleOf(note) + " – Notes";
  renderStatus(note);
  renderList();
  contents?.update(note.id);
}

function changeNote(id, changes) {
  const note = notes.get(id);
  if (!note) return;
  Object.assign(note, changes);
  saveNote(note);
  render();
}

function trashNote() {
  const note = notes.get(openId);
  if (!note) return;
  if (isBlank(note)) return closeNote();
  changeNote(note.id, { deleted: true });
  closeNote();
  showToast("Moved to trash", () => restoreNote(note.id));
}

function deleteForever() {
  const note = notes.get(openId);
  if (!note || !confirm(`Delete "${titleOf(note)}" forever? This cannot be undone.`)) return;
  eraseNote(note.id);
  closeNote();
}

function emptyTrash() {
  const trashed = inTrash();
  const what = trashed.length === 1 ? "1 note" : trashed.length + " notes";
  if (!confirm(`Delete ${what} forever? This cannot be undone.`)) return;
  const closing = trashed.some((n) => n.id === openId);
  trashed.forEach((n) => eraseNote(n.id));
  if (closing) closeNote();
  else render();
}

/* ---------- Folders ---------- */

let renaming = null;

function openFolderDialog(folder) {
  renaming = folder;
  $("folder-dialog-title").textContent = folder ? "Rename folder" : "New folder";
  $("folder-save").textContent = folder ? "Rename" : "Create folder";
  $("folder-name").value = folder ? folder.name : "";
  $("folder-dialog").showModal();
  $("folder-name").select();
}

function submitFolder() {
  const name = $("folder-name").value.trim();
  if (!name) return;
  const made = renaming ? null : { id: newId(), name };
  if (made) folders.push(made);
  else folders = folders.map((f) => (f.id === renaming.id ? { ...f, name } : f));
  folders.sort((a, b) => a.name.localeCompare(b.name));
  saveFolders();
  if (!made) return render();
  $("folder-dialog").close(); // or the new note's title could not be focused
  openFolder(made.id);
}

// The folder whose menu is open, and its kebab button.
let menuFor = null;

// Shows a menu under its button, placed against the window, because what scrolls would cut it off.
function showMenu(menu, button) {
  button.setAttribute("aria-expanded", "true");
  menu.hidden = false;
  const at = button.getBoundingClientRect();
  const below = at.bottom + 4;
  const fits = below + menu.offsetHeight <= innerHeight - 8;
  menu.style.top = `${fits ? below : Math.max(8, at.top - 4 - menu.offsetHeight)}px`;
  menu.style.left = `${Math.max(8, Math.min(at.left, innerWidth - 8 - menu.offsetWidth))}px`;
}

function openFolderMenu(folder, kebab) {
  menuFor = { folder, kebab };
  showMenu($("folder-menu"), kebab);
  $("folder-rename").focus({ preventScroll: true });
}

function closeFolderMenu() {
  if (!menuFor) return;
  const { kebab } = menuFor;
  menuFor = null;
  kebab.setAttribute("aria-expanded", "false");
  if ($("folder-menu").contains(document.activeElement)) kebab.focus({ preventScroll: true });
  $("folder-menu").hidden = true;
}

function chooseFolderOption(run) {
  const { folder } = menuFor;
  closeFolderMenu();
  run(folder);
}

function moveInMenu(e, close) {
  const items = [...e.currentTarget.querySelectorAll("button")];
  const at = items.indexOf(document.activeElement);
  const next = {
    ArrowDown: (at + 1) % items.length,
    ArrowUp: at <= 0 ? items.length - 1 : at - 1,
    Home: 0,
    End: items.length - 1,
  }[e.key];
  if (next !== undefined) {
    e.preventDefault();
    items[next].focus();
  } else if (e.key === "Escape" || e.key === "Tab") {
    // Focus goes back to the menu's button, so Tab carries on from there.
    close();
  }
}

let deleting = null;

function openDeleteDialog(folder) {
  deleting = folder;
  const count = notesIn(folder.id).filter((n) => !isBlank(n)).length;
  $("delete-title").textContent = `Delete the folder "${folder.name}"?`;
  $("delete-text").textContent = count
    ? `It has ${count === 1 ? "1 note" : count + " notes"}. Deleted notes go to the trash, where you can restore them.`
    : "It has no notes.";
  $("delete-keep").textContent = count ? "Delete folder, keep its note" : "Delete folder";
  $("delete-all").hidden = !count;
  $("delete-dialog").showModal();
  $("delete-cancel").focus();
}

function deleteFolder(withNotes) {
  $("delete-dialog").close();
  const folder = deleting;
  const wasShown = view === folder.id;
  const inside = [...notes.values()].filter((n) => n.folderId === folder.id);
  const trashed = withNotes ? inside.filter((n) => !n.deleted) : [];

  folders = folders.filter((f) => f.id !== folder.id);
  sync?.erased("folder:" + folder.id);
  saveFolders();
  for (const note of inside) {
    note.folderId = null;
    if (trashed.includes(note)) note.deleted = true;
    if (!isBlank(note)) saveNote(note);
  }
  if (trashed.some((n) => n.id === openId) || inside.some((n) => n.id === openId && isBlank(n))) closeNote();
  render(); // Shows All notes if this folder was being shown.
  ($("views").querySelector("[aria-current]") || $("views").querySelector("button")).focus();

  showToast(withNotes ? "Folder and notes deleted" : "Folder deleted", () => {
    folders.push(folder);
    folders.sort((a, b) => a.name.localeCompare(b.name));
    saveFolders();
    // Look notes up again: some may have been changed or erased since.
    for (const { id } of inside) {
      const note = notes.get(id);
      if (!note) continue;
      note.folderId = folder.id;
      if (trashed.some((n) => n.id === id)) note.deleted = false;
      if (!isBlank(note)) saveNote(note);
    }
    if (wasShown) showView(folder.id);
    else render();
  });
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Older way, for pages not served over https.
    const focused = document.activeElement;
    const area = el("textarea");
    area.value = text;
    area.style.cssText = "position:fixed;top:0;opacity:0";
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    focused?.focus({ preventScroll: true });
    return copied;
  }
}

/* ---------- Photos and files ---------- */

// A note's text says where its photos and files are ({file:id}), and the note lists them
// ({ id, name, type, size }). The contents are in IndexedDB, which has far more room than localStorage.
const MAX_FILE = 100 * 1024 * 1024;

// Types every browser can draw. Anything else, including SVG (which can hold scripts), is download only.
const PHOTO_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/bmp"];

let database = null;

function openDatabase() {
  database ||= new Promise((resolve, reject) => {
    const request = indexedDB.open("plain-notes", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("files");
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      request.result.onclose = () => { database = null; };
      resolve(request.result);
    };
    request.onerror = () => reject(request.error);
  }).catch((error) => {
    database = null;
    throw error;
  });
  return database;
}

async function withFiles(mode, run) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction("files", mode);
    const request = run(transaction.objectStore("files"));
    transaction.oncomplete = () => resolve(request.result);
    transaction.onabort = () => reject(transaction.error);
  });
}

const readFile = (id) => withFiles("readonly", (files) => files.get(id));
const writeFile = (id, blob) => withFiles("readwrite", (files) => files.put(blob, id));
const eraseFile = (id) => withFiles("readwrite", (files) => files.delete(id)).catch(() => { /* only wastes space */ });

function formatSize(bytes) {
  if (bytes < 1000) return bytes + " B";
  if (bytes < 1e6) return Math.round(bytes / 1000) + " KB";
  return (bytes / 1e6).toFixed(1) + " MB";
}

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = el("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// What is known about each file, by id. Also files taken out of their note, so Undo and pasting can bring them back.
const fileInfo = new Map();
const infoOf = (ids) => ids.map((id) => fileInfo.get(id)).filter(Boolean);

const isPhoto = (file) => PHOTO_TYPES.includes(file?.type);
const isDrawing = (file) => file?.type === DRAWING_TYPE;

const attaching = new Set(); // notes with files still being saved, so they are not thrown away as blank

// Saves a file's contents and returns what is known about it.
async function keepFile(file) {
  const id = newId();
  await file.slice(0, 1).arrayBuffer(); // fails for folders and unreadable files
  await writeFile(id, file);
  const info = { id, name: file.name || "file", type: file.type, size: file.size };
  fileInfo.set(id, info);
  return info;
}

const whyNotKept = (error, file) =>
  (error?.name === "QuotaExceededError" ? "This browser's storage is full." : `${file.name} could not be added.`);

// Saves files and puts them in the open note's text, at a spot held there (see holdSpot).
async function addFiles(list, spot = noteEditor?.holdSpot()) {
  const noteId = openId;
  if (!noteEditor || !notes.has(noteId) || notes.get(noteId).deleted || attaching.has(noteId) || !list.length) return;
  const problems = [];
  const added = [];
  attaching.add(noteId);
  $("status").textContent = "Adding…";
  for (const file of list) {
    if (file.size > MAX_FILE) {
      problems.push(`${file.name} is over 100 MB.`);
      continue;
    }
    try {
      added.push(await keepFile(file));
    } catch (error) {
      problems.push(whyNotKept(error, file));
    }
  }
  placeFiles(noteId, spot, added);
  if (problems.length) showToast([...new Set(problems)].join(" "));
}

// Puts saved files in a note's text: at the spot if it is still open, else at the end.
function placeFiles(noteId, spot, added) {
  attaching.delete(noteId);
  const note = notes.get(noteId);
  const inEditor = note && noteId === openId && !note.deleted;
  noteEditor.insertFiles(spot, inEditor ? added.map((file) => ({ id: file.id, large: isPhoto(file) || isDrawing(file) })) : []);
  if (!note) added.forEach((file) => eraseFile(file.id)); // erased meanwhile
  else if (!inEditor && added.length) {
    note.files = [...note.files, ...added];
    note.body = bodyWithFiles(note);
    note.updated = Date.now();
    saveNote(note);
  }
  if (note && noteId !== openId && isBlank(note)) eraseNote(noteId);
  render();
}

// Files added before they could be in the text come after it.
function bodyWithFiles(note) {
  const placed = filesIn(note.body);
  const rest = note.files.filter((file) => !placed.includes(file.id)).map((file) => fileTag(file.id));
  return [...(note.body || !rest.length ? [note.body] : []), ...rest].join("\n");
}

async function openFile(id, nth) {
  const file = fileInfo.get(id);
  const blob = file && await readFile(id).catch(() => null);
  if (!blob) return showToast(sync ? "That file has not reached this device yet." : "That file is not in this browser.");
  if (isDrawing(file)) return changeDrawing(id, nth, blob);
  if (!isPhoto(file)) return download(blob, file.name);
  if ($("photo-dialog").open) return;
  $("photo").src = URL.createObjectURL(blob);
  $("photo").alt = $("photo-name").textContent = file.name;
  $("photo-download").onclick = () => download(blob, file.name);
  $("photo-dialog").showModal();
}

const fileName = (id) => fileInfo.get(id)?.name || fileTag(id);

// Pictures on the page whose contents are not on this device; another one may still send them.
const awaited = new Set();

const fileArrived = () => [...awaited].forEach((show) => show());

// Shows a photo or drawing, or another file's name and size, in the note's text.
function drawFile(id, dom) {
  const file = fileInfo.get(id);
  dom.title = fileName(id);
  dom.append(el("span", "file-name", fileName(id)));
  if (file) dom.append(el("span", "file-size", formatSize(file.size)));
  let url = null;
  let gone = false;

  const drawPhoto = (blob) => {
    const image = el("img");
    image.alt = file.name;
    image.draggable = false; // its frame is what can be dragged
    image.src = url = URL.createObjectURL(blob);
    image.onload = () => {
      dom.classList.add("photo");
      dom.replaceChildren(image);
    };
  };

  const drawShapes = async (blob) => {
    const shapes = readDrawing(await blob.text());
    if (gone || !shapes?.length) return;
    dom.classList.add("photo", "drawing");
    dom.replaceChildren(drawingPicture(shapes));
  };

  const show = () => readFile(id).then((blob) => {
    if (gone || !blob) return;
    awaited.delete(show);
    return isPhoto(file) ? drawPhoto(blob) : drawShapes(blob);
  }).catch(() => { /* the name stays in place of the picture */ });

  if (isPhoto(file) || isDrawing(file)) {
    awaited.add(show);
    show();
  }
  return () => {
    gone = true;
    awaited.delete(show);
    if (url) URL.revokeObjectURL(url);
  };
}

// A file taken out of a note is kept for a day, as Undo or pasting may put it back. Then the next start erases it.
const DAY = 24 * 60 * 60 * 1000;

function keepForNow(files) {
  if (!files.length) return;
  const loose = parse(readSetting(LOOSE_KEY)) || {};
  for (const { id } of files) loose[id] = Date.now();
  saveSetting(LOOSE_KEY, JSON.stringify(loose));
}

function eraseLoose() {
  const loose = Object.entries(parse(readSetting(LOOSE_KEY)) || {});
  const old = loose.filter(([, since]) => !(since > Date.now() - DAY));
  if (!old.length) return;
  eraseUnused(old.map(([id]) => ({ id })));
  saveSetting(LOOSE_KEY, JSON.stringify(Object.fromEntries(loose.filter((entry) => !old.includes(entry)))));
}

/* ---------- Backup ---------- */

// A backup is one file: a first line naming it, a line with the size in bytes of what follows,
// that much JSON (notes, folders, tasks, and where each file's contents are), then the contents of the files.
// Files are read straight from it, so a large backup never has to fit in memory.
const BACKUP_MARK = "PLAIN-NOTES-BACKUP 1\n";
const LAST_BACKUP_KEY = PREFIX + "last-backup";

function showBackupDate() {
  const when = Number(readSetting(LAST_BACKUP_KEY));
  $("backup-when").textContent = when ? `Last downloaded ${formatDate(when)}.` : "No backup downloaded from this browser yet.";
}

async function backingUp(text, run) {
  const buttons = ["backup-download", "backup-restore"].map($);
  buttons.forEach((button) => { button.disabled = true; });
  $("backup-when").textContent = text;
  try {
    await run();
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

const downloadBackup = () => backingUp("Making the backup…", async () => {
  const kept = [...notes.values()].filter((note) => !isBlank(note)).map(cleanNote);
  const files = new Map(kept.flatMap((note) => note.files).map((file) => [file.id, file]));
  const contents = [];
  const placed = [];
  let missing = 0;
  for (const file of files.values()) {
    const blob = await readFile(file.id).catch(() => null);
    if (!blob) {
      missing++;
      continue;
    }
    placed.push({ ...file, at: contents.reduce((sum, other) => sum + other.size, 0), size: blob.size });
    contents.push(blob);
  }
  const header = new TextEncoder().encode(JSON.stringify({
    app: "plain-notes", saved: Date.now(), folders, notes: kept, tasks: [...tasks.values()], reminders: [...reminders.values()], files: placed,
  }));
  download(new Blob([BACKUP_MARK, `${header.length}\n`, header, ...contents]), `notes-backup-${dayOf(new Date())}.notesbackup`);
  saveSetting(LAST_BACKUP_KEY, String(Date.now()));
  showBackupDate();
  if (missing) $("backup-when").textContent += ` ${missing === 1 ? "1 file was" : missing + " files were"} left out: not in this browser.`;
});

async function readBackup(file) {
  const start = await file.slice(0, 64).text();
  if (!start.startsWith(BACKUP_MARK)) return null;
  const sizeLine = start.slice(BACKUP_MARK.length).match(/^(\d+)\n/);
  if (!sizeLine) return null;
  const from = new TextEncoder().encode(BACKUP_MARK + sizeLine[0]).length;
  const size = Number(sizeLine[1]);
  const header = parse(await file.slice(from, from + size).text());
  if (header?.app !== "plain-notes") return null;
  const list = (value) => (Array.isArray(value) ? value : []);
  return { ...header, folders: list(header.folders), notes: list(header.notes), tasks: list(header.tasks), reminders: list(header.reminders), files: list(header.files), from: from + size };
}

const restoreBackup = (file) => backingUp("Restoring…", async () => {
  const backup = await readBackup(file).catch(() => null);
  const say = (text) => { $("backup-when").textContent = text; };
  if (!backup) return say("That is not a backup from this app.");
  // Files first, so no note comes back without its photos.
  for (const { id, type, at, size } of backup.files) {
    if (typeof id !== "string" || !/^[a-z0-9]+$/i.test(id) || !(at >= 0 && size >= 0) || backup.from + at + size > file.size) continue;
    if (await readFile(id).catch(() => null)) continue;
    try {
      await writeFile(id, file.slice(backup.from + at, backup.from + at + size, typeof type === "string" ? type : ""));
    } catch (error) {
      return say(error?.name === "QuotaExceededError" ? "This browser's storage is full, so nothing was restored." : "The backup could not be read.");
    }
  }
  const count = { notes: 0, copies: 0, tasks: 0, reminders: 0 };
  for (const folder of cleanFolders(backup.folders)) if (!folders.some((other) => other.id === folder.id)) folders.push(folder);
  folders.sort((a, b) => a.name.localeCompare(b.name));
  saveFolders();
  const written = (note) => JSON.stringify([note.body, note.files, note.folderId, note.deleted]);
  for (const note of backup.notes.map(cleanNote).filter(Boolean)) {
    const here = notes.get(note.id);
    if (here && written(here) === written(note)) continue;
    const kept = here ? { ...note, id: newId(), title: `${titleOf(note)} (from backup)`, pinned: false, folderId: null } : note;
    notes.set(kept.id, kept);
    saveNote(kept);
    count[here ? "copies" : "notes"]++;
  }
  for (const task of backup.tasks.map(cleanTask).filter(Boolean)) {
    if (tasks.has(task.id)) continue;
    saveTask(task);
    count.tasks++;
  }
  for (const reminder of backup.reminders.map(cleanReminder).filter(Boolean)) {
    if (reminders.has(reminder.id)) continue;
    saveReminder(reminder);
    handleQuietly(reminder);
    count.reminders++;
  }
  if (mergeFolders()) followAddress();
  else render();
  renderReminders();
  const told = [[count.notes, "note"], [count.copies, "copy of a changed note", "copies of changed notes"], [count.tasks, "task"], [count.reminders, "reminder"]]
    .filter(([n]) => n).map(([n, one, many = one + "s"]) => `${n} ${n === 1 ? one : many}`);
  showToast(told.length ? `Restored ${told.join(", ")}.` : "Everything in the backup is already here.");
  $("backup-dialog").close();
});

/* ---------- Drawings (see draw.js) ---------- */

// A drawing is kept as a file. Changing it makes a new file in place of the old one,
// so Undo in the note brings the old one back.
let drawing = null; // the one in the pad: { noteId, spot } if new, else { noteId, id, nth }

function newDrawing() {
  if (attaching.has(openId)) return showToast("Files are still being added. Try again in a moment.");
  drawing = { noteId: openId, spot: noteEditor.holdSpot() };
  drawPad.open([]);
}

async function changeDrawing(id, nth, blob) {
  const noteId = openId;
  const shapes = readDrawing(await blob.text());
  if (!shapes) return showToast("That drawing could not be read.");
  if (drawing || noteId !== openId || !notes.has(noteId)) return; // opened twice, or left meanwhile
  if (notes.get(noteId).deleted) return showToast("Restore the note to change its drawings.");
  if (attaching.has(noteId)) return showToast("Files are still being added. Try again in a moment.");
  drawing = { noteId, id, nth };
  drawPad.open(shapes);
}

async function saveDrawing(shapes, changed) {
  const { noteId, spot, id, nth } = drawing;
  const was = drawing;
  drawing = null;
  if (!changed) {
    if (spot) noteEditor.insertFiles(spot, []);
    return;
  }
  attaching.add(noteId);
  let info = null;
  if (shapes.length) {
    const file = new File([writeDrawing(shapes)], "Drawing", { type: DRAWING_TYPE });
    try {
      info = await keepFile(file);
    } catch (error) {
      attaching.delete(noteId);
      drawing = was;
      drawPad.open(shapes, `Not saved. ${whyNotKept(error, file)} Press Done to try again.`);
      return;
    }
  }
  const note = notes.get(noteId);
  if (!id || !note) placeFiles(noteId, spot, info ? [info] : []);
  else if (noteId === openId && !note.deleted) {
    attaching.delete(noteId);
    if (!noteEditor.replaceFile(id, nth, info?.id) && info) placeFiles(noteId, null, [info]);
  } else {
    // The note was left meanwhile.
    attaching.delete(noteId);
    const before = note.files;
    let count = 0;
    note.body = bodyWithFiles(note).replaceAll(fileTag(id), (tag) => (count++ === nth ? (info ? fileTag(info.id) : "") : tag));
    note.files = infoOf(filesIn(note.body));
    note.updated = Date.now();
    keepForNow(before.filter((file) => !note.files.includes(file)));
    saveNote(note);
    render();
  }
  if (noteId === openId && matchMedia("(hover: hover)").matches) noteEditor.focus();
}

/* ---------- Coloured text ---------- */

function openColourMenu(byKeyboard) {
  const menu = $("colour-menu");
  const current = noteEditor.colour() || "";
  for (const item of menu.children) item.setAttribute("aria-checked", String(item.dataset.colour === current));
  showMenu(menu, $("colour"));
  // With a mouse or finger the cursor stays in the note, so the selection stays in view.
  if (byKeyboard) menu.querySelector("[aria-checked=true]").focus({ preventScroll: true });
}

function closeColourMenu() {
  const menu = $("colour-menu");
  if (menu.hidden) return;
  $("colour").setAttribute("aria-expanded", "false");
  if (menu.contains(document.activeElement)) $("colour").focus({ preventScroll: true });
  menu.hidden = true;
}

function chooseColour(name) {
  closeColourMenu();
  if (!noteEditor.setColour(name || null)) showToast("Code and links keep their own colours.");
  noteEditor.focus();
}

/* ---------- Appearance ---------- */

const systemDark = matchMedia("(prefers-color-scheme: dark)");

function readSetting(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function saveSetting(key, value) {
  try { localStorage.setItem(key, value); } catch { /* still applies until the page closes */ }
}

function label(button, text) {
  button.title = text;
  button.setAttribute("aria-label", text);
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  label($("theme"), theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
}

// Until a theme is chosen here, follow the device.
function loadTheme() {
  const saved = readSetting(THEME_KEY);
  setTheme(["light", "dark"].includes(saved) ? saved : systemDark.matches ? "dark" : "light");
}

/* ---------- Toast ---------- */

let toastTimer;

function showToast(text, undo) {
  clearTimeout(toastTimer);
  $("toast-text").textContent = text;
  $("toast-undo").hidden = !undo;
  $("toast-undo").onclick = () => {
    $("toast").hidden = true;
    undo();
  };
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 7000);
}

/* ---------- Signing in and syncing (see sync.js) ---------- */

// What is synced: each note as "note:<id>", each folder as "folder:<id>", each task as "task:<id>" and each reminder as "reminder:<id>".
// A new note is stored once something is typed; one whose text was cleared stays until it is left.
const syncedNotes = () =>
  [...notes.values()].filter((note) => !isBlank(note) || localStorage.getItem(NOTE_KEY + note.id) !== null);

function syncedItems() {
  const items = new Map(folders.map((f) => ["folder:" + f.id, JSON.stringify({ id: f.id, name: f.name })]));
  for (const note of syncedNotes()) items.set("note:" + note.id, JSON.stringify(cleanNote(note)));
  for (const task of tasks.values()) items.set("task:" + task.id, JSON.stringify(cleanTask(task)));
  for (const reminder of reminders.values()) items.set("reminder:" + reminder.id, JSON.stringify(cleanReminder(reminder)));
  return items;
}

// The photos, files and drawings those notes still name.
const syncedFiles = () => [...new Set(syncedNotes().flatMap((note) => note.files.map((file) => file.id)))];

function cleanSynced(key, text) {
  const raw = parse(text);
  const kind = key.slice(0, key.indexOf(":"));
  const item = { note: cleanNote, task: cleanTask, reminder: cleanReminder, folder: (folder) => cleanFolders([folder])[0] }[kind]?.(raw);
  return item && key.endsWith(":" + item.id) ? JSON.stringify(item) : null;
}

function receiveSynced(changes) {
  if (!changes.length) return;
  for (const { id: key, text } of changes) {
    const id = key.slice(key.indexOf(":") + 1);
    const item = parse(text);
    if (key.startsWith("folder:")) {
      folders = folders.filter((f) => f.id !== id);
      if (item) folders.push(item);
    } else if (key.startsWith("task:")) {
      if (item) saveTask(item);
      else eraseTask(id);
    } else if (key.startsWith("reminder:")) {
      if (item) receiveReminder(item);
      else eraseReminder(id);
    } else if (item) {
      const before = notes.get(id)?.files || [];
      notes.set(id, item);
      // Not erased yet: it may have been moved to a note that is still to arrive.
      keepForNow(before.filter((file) => !item.files.some((other) => other.id === file.id)));
      saveNote(item);
    } else {
      eraseNote(id);
    }
  }
  folders.sort((a, b) => a.name.localeCompare(b.name));
  if (changes.some(({ id }) => id.startsWith("folder:"))) saveFolders();
  const merged = mergeFolders();
  if (openId && !notes.has(openId)) closeNote();
  else if (merged) followAddress();
  else render();
  renderReminders();
}

// Changed here and on another device: the one here stays, and the other becomes a note of its own.
function keepBothNotes(key, mineText, theirsText) {
  if (key.startsWith("task:")) {
    const theirs = parse(theirsText);
    const written = (task) => JSON.stringify([task.text, task.notes]);
    if (written(theirs) === written(parse(mineText))) return; // only another status, date or the like
    saveTask({ ...theirs, id: newId() });
    render();
    showToast("A task was changed in two places. Both are kept.");
    return;
  }
  if (key.startsWith("reminder:")) {
    const theirs = parse(theirsText);
    const written = (reminder) => JSON.stringify([reminder.text, reminder.date, reminder.time]);
    if (written(theirs) === written(parse(mineText))) return; // only done or snoozed
    receiveReminder({ ...theirs, id: newId() });
    renderReminders();
    showToast("A reminder was changed in two places. Both are kept.");
    return;
  }
  if (!key.startsWith("note:")) return;
  const [mine, theirs] = [cleanNote(parse(mineText)), cleanNote(parse(theirsText))];
  if (!theirs) return;
  const written = (n) => JSON.stringify([n?.body, n?.files]);
  if (written(mine) === written(theirs)) return; // only moved, pinned or the like
  const copy = { ...theirs, id: newId(), title: `${titleOf(theirs)} (other copy)`, pinned: false, folderId: null };
  notes.set(copy.id, copy);
  saveNote(copy);
  render();
  showToast("A note was changed in two places. Both are kept.");
}

function showSync({ email, state, text }) {
  lock(state === "out");
  $("sign-in").hidden = state !== "out";
  $("account").hidden = state === "out";
  $("account").dataset.state = state;
  label($("account"), state === "problem" ? "Account: not synced" : "Account");
  $("account-email").textContent = email;
  $("account-text").textContent = text;
  if (state === "out") $("account-dialog").close();
}

// The sign-in screen covers everything while signed out.
function lock(locked) {
  if (locked) document.documentElement.dataset.locked = "";
  else delete document.documentElement.dataset.locked;
  if (locked) document.querySelector("dialog[open]")?.close();
}

function createAppSync() {
  if (typeof SYNC === "undefined" || typeof createSync === "undefined" || !SYNC.url || !SYNC.key || !location.protocol.startsWith("http")) return null;
  if (isSecretKey(SYNC.key)) {
    showProblem("config.js holds a secret Supabase key. Replace it with the publishable key, and renew the secret one if this site was online.");
    return null;
  }
  return createSync({
    ...SYNC, items: syncedItems, clean: cleanSynced, receive: receiveSynced, keepBoth: keepBothNotes, show: showSync, say: (text) => showToast(text),
    files: {
      wanted: syncedFiles,
      here: () => withFiles("readonly", (kept) => kept.getAllKeys()),
      read: (id) => readFile(id).catch(() => null),
      write: writeFile,
      name: fileName,
      arrived: fileArrived,
    },
  });
}

/* ---------- Events ---------- */

$("new-note").onclick = () => createNote();
$("search").oninput = () => {
  query = $("search").value;
  renderViews();
  renderList();
};
// Missing if its files did not load.
const noteEditor = typeof PM === "undefined" ? null : createEditor($("body"), {
  placeholder: "Start writing. # heading, - list, `code`, or ``` for several lines of code.",
  onChange: editNote,
  onPaste: pasteFiles,
  copyText,
  drawFile,
  openFile,
  fileName,
});
const drawPad = createDrawPad($("draw-dialog"), { onDone: saveDrawing });
const contents = noteEditor && createContents({ pane: $("editor"), button: $("contents-button"), nav: $("contents"), body: $("body"), editor: noteEditor });
$("draw").onclick = newDrawing;
$("list").addEventListener("pointerdown", () => { listPressed = true; });
for (const type of ["pointerup", "pointercancel"]) {
  addEventListener(type, () => { if (listPressed) setTimeout(releaseList); });
}
$("theme").onclick = () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  saveSetting(THEME_KEY, theme);
  setTheme(theme);
};
systemDark.addEventListener("change", loadTheme);
// Puts pasted files in the open note. Returns false when the paste should go in as text.
function pasteFiles(e) {
  const files = [...(e.clipboardData?.files || [])];
  const note = notes.get(openId);
  if (!files.length || !note || note.deleted || !$("editor").offsetParent || e.target === $("search") || document.querySelector("dialog[open]")) return false;
  // Text copied from some programs comes with a picture of itself; prefer the text.
  // A copied image or file may come with its own link, path or name; prefer the file.
  const lines = e.clipboardData.getData("text/plain").split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const isAddress = (line) => /^((https?|file|data|blob):\S+|\/.+|[a-z]:\\.+)$/i.test(line) || files.some((f) => f.name === line);
  if (!lines.every(isAddress)) return false;
  addFiles(files);
  return true;
}
// The editor asks pasteFiles itself; this is for when the cursor is elsewhere.
document.addEventListener("paste", (e) => {
  if (!e.defaultPrevented && pasteFiles(e)) e.preventDefault();
});
for (const type of ["dragover", "dragleave", "drop"]) {
  window.addEventListener(type, (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault(); // a file dropped anywhere must not replace the page
    const over = Boolean(e.target.closest?.("#editor")) && !notes.get(openId)?.deleted;
    $("editor").classList.toggle("dropping", over && type === "dragover");
    if (type === "dragover") e.dataTransfer.dropEffect = over ? "copy" : "none";
    if (type === "drop" && over) addFiles([...e.dataTransfer.files], noteEditor?.holdSpot(e));
  });
}
$("sign-in").onclick = () => sync.signIn();
$("account").onclick = () => $("account-dialog").showModal();
$("backup").onclick = () => {
  showBackupDate();
  $("backup-dialog").showModal();
};
$("backup-download").onclick = downloadBackup;
$("backup-restore").onclick = () => $("backup-input").click();
$("backup-input").onchange = async () => {
  const [file] = $("backup-input").files;
  $("backup-input").value = "";
  if (file) await restoreBackup(file);
};
$("backup-close").onclick = () => $("backup-dialog").close();
$("sync-now").onclick = () => sync.sync();
$("sign-out").onclick = () => sync.signOut();
$("account-close").onclick = () => $("account-dialog").close();
$("photo-close").onclick = () => $("photo-dialog").close();
$("photo-dialog").onclick = (e) => {
  if (e.target === $("photo-dialog")) $("photo-dialog").close();
};
$("photo-dialog").onclose = () => {
  URL.revokeObjectURL($("photo").src);
  $("photo").removeAttribute("src");
};
$("back").onclick = closeNote;
$("pin").onclick = () => changeNote(openId, { pinned: !notes.get(openId).pinned });
$("trash").onclick = trashNote;
$("restore").onclick = () => restoreNote(openId);
$("delete-forever").onclick = deleteForever;
$("folder-form").onsubmit = submitFolder;
$("folder-cancel").onclick = () => $("folder-dialog").close();
$("folder-rename").onclick = () => chooseFolderOption(openFolderDialog);
$("folder-delete").onclick = () => chooseFolderOption(openDeleteDialog);
$("delete-keep").onclick = () => deleteFolder(false);
$("delete-all").onclick = () => deleteFolder(true);
$("delete-cancel").onclick = () => $("delete-dialog").close();
$("folder-menu").onkeydown = (e) => moveInMenu(e, closeFolderMenu);
$("colour-menu").append(...["", ...COLOURS].map((name) => {
  const item = el("button", "", name ? name[0].toUpperCase() + name.slice(1) : "No colour");
  item.type = "button";
  item.tabIndex = -1;
  item.dataset.colour = name;
  item.setAttribute("role", "menuitemradio");
  item.prepend(el("span", name ? `swatch colour-${name}` : "swatch"));
  item.onclick = () => chooseColour(name);
  return item;
}));
$("colour").onclick = (e) => ($("colour-menu").hidden ? openColourMenu(e.detail === 0) : closeColourMenu());
$("colour-menu").onkeydown = (e) => moveInMenu(e, closeColourMenu);
for (const id of ["colour", "colour-menu", "bold", "italic"]) $(id).onmousedown = (e) => e.preventDefault();
for (const look of ["bold", "italic"]) {
  $(look).onclick = () => {
    if (!noteEditor.toggle(look)) showToast("Code and links keep their own look.");
    noteEditor.focus();
  };
}
document.addEventListener("pointerdown", (e) => {
  if (!$("colour-menu").contains(e.target) && !$("colour").contains(e.target)) closeColourMenu();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" || !($("colour-menu").contains(e.target) || $("colour").contains(e.target))) closeColourMenu();
});
document.addEventListener("scroll", closeColourMenu, true);
addEventListener("resize", closeColourMenu);
document.addEventListener("pointerdown", (e) => {
  if (menuFor && !$("folder-menu").contains(e.target) && !menuFor.kebab.contains(e.target)) closeFolderMenu();
});
document.addEventListener("scroll", closeFolderMenu, true);
addEventListener("resize", closeFolderMenu);
const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
document.addEventListener("keydown", (e) => {
  if (document.documentElement.hasAttribute("data-locked") || document.querySelector("dialog[open]")) return;
  const main = isMac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
  if (main && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (!$("search").offsetParent) closeNote(); // on a phone the Tasks tab or the open note hides the search box
    $("search").focus();
    $("search").select();
  } else if (e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.code === "KeyN") {
    e.preventDefault();
    createNote();
  } else if (e.altKey && e.shiftKey && !e.ctrlKey && !e.metaKey && e.code === "KeyN") {
    e.preventDefault();
    openFolderDialog(null);
  }
});
if (matchMedia("(hover: hover)").matches) {
  $("search").placeholder = isMac ? "Search (⌘K)" : "Search (Ctrl+K)";
  $("new-note").title = isMac ? "New note (⌥N)" : "New note (Alt+N)";
}

window.addEventListener("hashchange", followAddress);

// Keep up with changes made in another tab.
window.addEventListener("storage", (e) => {
  if (e.key === null) {
    load();
    loadTheme();
  } else if (e.key === THEME_KEY) {
    return loadTheme();
  } else if (e.key === FOLDERS_KEY) {
    folders = cleanFolders(parse(e.newValue));
  } else if (e.key.startsWith(TASK_KEY)) {
    const task = cleanTask(parse(e.newValue));
    if (task) tasks.set(task.id, task);
    else tasks.delete(e.key.slice(TASK_KEY.length));
  } else if (e.key.startsWith(REMINDER_KEY)) {
    const reminder = cleanReminder(parse(e.newValue));
    if (reminder) {
      reminders.set(reminder.id, reminder);
      if (alertOf(reminder) === "alert") handleQuietly(reminder); // the other tab gives the pop-up
    } else reminders.delete(e.key.slice(REMINDER_KEY.length));
    renderReminders();
  } else if (e.key.startsWith(NOTE_KEY)) {
    const note = cleanNote(parse(e.newValue));
    if (note) notes.set(note.id, note);
    else notes.delete(e.key.slice(NOTE_KEY.length));
  } else return;
  if (!notes.has(openId)) openId = null;
  render();
});

loadTheme();
startTasks();
load();
startReminders();
mergeFolders();
eraseLoose();
if (!noteEditor) showProblem("The editor could not load, so notes cannot be opened or changed. Reload the page. Your notes are safe.");
sync = createAppSync();
if (sync) sync.start();
else lock(false); // sign-in is not set up: notes stay in this browser, open to whoever uses it
followAddress();
