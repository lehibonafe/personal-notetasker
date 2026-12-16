# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A plain notes-and-tasks web app: static files, no build step, no package manager, no dependencies loaded from other sites. It must keep working when `index.html` is opened straight from disk (`file://`). It is deployed to GitHub Pages from `main`: https://lehibonafe.github.io/personal-notetasker/. Pushing to `main` publishes it.

## Commands

- Run locally: `python3 serve.py`, then open http://127.0.0.1:8000/. It's like `http.server`, but browsers check for changed files on every reload.
- Tests: `python3 tests/run.py [part of a test name]`, for example `app`, `sync`, `tasks`, `editor`, `draw` or a single test name like `test_folders_drop_down`. They need Firefox. `tests/firefox.py` serves the project and drives a windowless Firefox over Marionette with its own throwaway profile.
- Rebuilding the vendored ProseMirror bundle: `vendor/build-prosemirror.sh`.

There is no linter or formatter.

## Rules that are easy to miss

- **Version numbers.** Every script and the stylesheet are loaded with version numbers in `index.html` (`app.js?v=13`, `style.css?v=18`, `vendor/prosemirror.js?v=1`, …). Raise the number of every file you change, including the ProseMirror bundle after a rebuild, or browsers keep the old copy. `test_page_loads_every_file_with_a_version` checks that none is missing.
- **The check count.** `tests/app-checks.html` is one long in-browser script of `ok(name, condition)` checks. It is run by `test_app_checks`, which also compares the number of passes with `CHECKS` in `tests/test_app.py`. Adding a check means raising `CHECKS`.
- **The test server.** It always serves an empty `config.js`, so tests never touch the real Supabase project. Sync tests replace Supabase with `FakeSupabase` in `tests/test_sync.py` through the `Handler.stand_in` hook.
- **`config.js`.** It holds only the Supabase project URL and its publishable key. Never put the Google client secret, `sb_secret_`/`service_role` keys or the database password in it.

## Architecture

Classic scripts sharing one global scope, loaded in this order: `vendor/prosemirror.js` (global `PM`) → `code-text.js` → `highlight.js` → `editor.js` → `contents.js` → `draw.js` → `config.js` (global `SYNC`) → `sync.js` → `tasks.js` → `reminders.js` → `app.js`. `app.js` is last and wires everything together. Its helpers (`$`, `el`, …) are also used by `tasks.js`. The lower modules deliberately know nothing about notes or storage:

- **`code-text.js`: the note format.** A note's body is stored as plain text with light markup, and this file converts text to blocks and back:
  - code in backticks or ``` fences
  - `#` headings, `- ` and `1. ` lists, `- [ ]` checklists
  - `**bold**`, `_italic_`, `[name](url)`
  - `{red}…{/red}` for colours
  - `{file:id}` for photos, files and drawings

  Everything else (editor, search, sync, backup) works on that text.
- **`highlight.js`: code colours.** `highlightCode(language, text)` returns the pieces of a code box to colour; the editor shows them as `tok-*` decorations. With no language named it guesses from the first line.
- **`editor.js`: the editor.** `createEditor(mount, {onChange, …})` is a ProseMirror editor that is given text and reports new text after each edit. Formatting is applied as you type.
- **`contents.js`: Contents.** The list of the open note's headings, floating over its top right when the editor is wide enough, else behind a button. It gets the headings from the editor.
- **`draw.js`: drawings.** The full-screen drawing pad. A drawing is a JSON list of shapes, saved as a file and shown in the note through `{file:id}`.
- **`sync.js`: sync.** `createSync({url, key, items, receive, keepBoth, files, …})` signs in with Google through Supabase (PKCE) and keeps generic *items* (id plus text) the same as one Supabase `items` table. Each item carries a `rev`. An upload names the rev it replaces, so a change made elsewhere is never overwritten: the two versions are kept side by side through `keepBoth`, which makes the "(other copy)" notes. File contents go to Supabase Storage. Schema: `docs/supabase.sql`.
- **`tasks.js`: tasks.** The tasks panel, shown as a table or as a board grouped by status. Each task is stored under its own `plain-notes:task:<id>` key.
- **`reminders.js`: reminders and the calendar.** A reminder is text, a date and a time, stored under `plain-notes:reminder:<id>`. `alertOf` says whether it is `waiting`, `alert` (from an hour before its time until marked done or snoozed), `snoozed` or `done`; `renderReminders()` redraws the header dot and the open calendar, and runs every 30 s. A chime (a WAV file the code makes itself, played through an `Audio` element) and a browser notification go out when an alert begins while the page is open; browsers only allow sound after a click, tap or key press, which `unlockSound` waits for. `clock.now` is the time everything is judged by, so tests can set it.
- **`app.js`: everything else.** Notes, folders, the sidebar, search, trash, backup and restore, keyboard shortcuts, and `createAppSync()`, which connects `sync.js` to notes, folders, tasks, reminders and files.

**State and rendering.** `app.js` holds module-level state: `notes` (a Map), `folders`, `view` (what was last clicked in the sidebar), `viewShown` (whether All notes or Trash is expanded; both start closed), `query`, and `openId` (the open note, which is also the URL hash). `render()` redraws the tabs, sidebar, note list, editor and tasks from that state. Each folder holds one note: clicking it opens that note (`openFolder`), and `mergeFolders()` joins several found in one folder, at start and after a sync or restore. The browser's Back button works through `hashchange` and `followAddress()`.

**Storage.**
- Each note is under its own `plain-notes:note:<id>` key in localStorage, so tabs editing different notes don't clash. A `storage` event keeps tabs in step.
- Folders, the theme, the session and sync bookkeeping are other `plain-notes:` keys.
- File contents are in IndexedDB (`plain-notes`).
- A blank new note isn't written to storage until something is typed.

**The sign-in screen.** A script in `<head>` sets `data-locked` on `<html>` before anything paints whenever there is no `plain-notes:session`, whatever `config.js` says, because it runs before `config.js` loads. CSS then hides the app and shows `#login`. At the end of `app.js`, `lock(false)` unlocks the page when sync isn't configured, so the app must always reach that line. While sync is on, it locks the page whenever you're signed out. Keyboard shortcuts are ignored while locked.

**Styling.** It's all in `style.css`. The theme is black and white: the interface is greys only, with colour left for code, text coloured in a note, task statuses (`--status-*`), task priorities (`--priority-*`) and `--danger`. Colours are CSS variables defined for light and `[data-theme=dark]` (the page follows the computer's setting until the sun/moon button is pressed); code colours are the `--code-*` ones; each status and priority chip has a background variable and a `-text` partner (priorities: red high, orange medium, blue-grey low). Every text colour must reach WCAG AA (4.5:1) in both themes; `test_text_is_easy_to_read_in_both_themes` checks the pairs. Corners are `--radius` (3px). Fonts are bundled in `fonts/` (`--font-head` Newsreader for headings, `--font-body` IBM Plex Sans for the interface and note text, `--font-mono` IBM Plex Mono), one file per character set; never load a font from another site. Each component is styled in one place, in its own section; don't add a later block that overrides earlier rules.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues on lehibonafe/personal-notetasker, using the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `CONTEXT.md` and `docs/adr/` at the repo root, created only when needed. See `docs/agents/domain.md`.
