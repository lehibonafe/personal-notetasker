# Code Formats As You Type: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the note's text box and formatted view with one editor in which finished backtick code becomes code on Enter and is edited in place.

**Architecture:** `code-text.js` converts note text to blocks and back, with no DOM. `editor.js` wraps ProseMirror around those blocks and knows nothing about notes or storage. `app.js` mounts the editor and saves the text it reports. Tasks 1–6 add new files only, so the owner's running app (`http://localhost:8000` serves this folder) is unchanged until Task 7.

**Tech Stack:** Plain HTML, CSS and JavaScript (classic scripts), ProseMirror as one vendored file, Python 3 standard library and Firefox for tests.

**Spec:** `docs/superpowers/specs/2026-12-03-code-as-you-type-design.md`

## Global Constraints

- Static files only; nothing loaded from other sites; `index.html` opened directly from disk still works, so no `type="module"`.
- `body` stays plain text with backticks, in the same storage and backup format.
- Opening a note never rewrites it. No character of text may be lost between saving and reopening.
- The look of code stays as it is now, in both themes. Reuse the class names `code-inline`, `code-block` and `code-bar`.
- No Node on this computer. Build tools go in a temporary folder and are not kept in the project.
- Tests use a throwaway Firefox profile, deleted afterwards. Firefox is a snap and cannot read `/tmp`, so make the profile with `mktemp -d ~/snap/firefox/common/notes-test-XXXXXX`. Never touch the owner's Firefox or clipboard; stop only the process started with that profile. Use ports 8765 (pages) and 28765 (Marionette), never 8000.
- Non-goals: syntax colours, bold, checkboxes, Tab indenting in code, pictures between lines, moving notes between folders.
- The project is not a git repository. Where a task says **Checkpoint**, run the whole suite and commit only if the owner has asked for git.

## Review Focus

1. A code box is the first thing in a note and the owner wants a line above it: Up arrow on its first line adds one (Task 5).
2. Select all and delete in a note with boxes: leaves an empty, usable note (Task 5).
3. The owner switches to another window halfway through typing code: nothing formats and the cursor stays (Task 4).
4. An old note with tabs, runs of spaces, HTML and emoji is edited: all of it survives (Task 4).
5. A 5,000-line log is pasted: it all arrives, and the next keystroke takes under 200 ms (Task 6).

## Files

| File | Responsibility |
| --- | --- |
| `vendor/prosemirror.js`, `vendor/LICENSE-prosemirror.txt` | The library as one script defining `PM`, and its licences |
| `vendor/build-prosemirror.sh` | Rebuilds that script from pinned versions |
| `code-text.js` | Note text to blocks and back |
| `editor.js` | The editor |
| `app.js`, `index.html`, `style.css`, `README.md` | Wired to the editor in Task 7 |
| `tests/run.py`, `tests/firefox.py` | Test command; drives Firefox with real keys and clicks |
| `tests/app-checks.html`, `tests/test_*.py`, `tests/editor.html` | The tests and a bare page holding only the editor |

---

### Task 1: Tests in the project

**Files:** Create `tests/run.py`, `tests/firefox.py`, `tests/app-checks.html`, `tests/test_app.py`

**Interfaces:**
- Produces: `python3 tests/run.py [name]` runs every `tests/test_*.py` (or only those whose test id contains `name`) with `unittest`; exit code 0 only if all pass.
- Produces: `tests/firefox.py` with `class Page` and methods `open(path)`, `js(script, *args)`, `type(text)`, `press(*keys)`, `click(selector, dx=None, dy=None)`, `wait(script, seconds=5)`, and key constants `ENTER, BACKSPACE, LEFT, RIGHT, UP, DOWN, CTRL, SHIFT`. `type` and `press` send trusted key events through Marionette. `shared_page()` returns the one `Page` for the run.

The sources are in `/tmp/claude-1000/-home-hayzle-Documents-Note/47d46039-4157-4760-b29e-f8b70f7dbb41/scratchpad`: `site/test.html` (the 108 checks), `srv.py` (test server), `mk.py` (Marionette client) and `paste.sh` (how Firefox is started). If that folder is gone, stop and tell the owner.

- [ ] **Step 1:** Write `tests/test_app.py` with `test_app_checks`: open `/tests/app-checks.html`, wait for `window.report`, assert that no line starts with `FAIL` and that exactly 108 start with `PASS`.
- [ ] **Step 2:** Write `tests/firefox.py` and `tests/run.py` from the sources. The server serves the project folder and keeps the `/zip`, `/rezip.zip` and `/slow` behaviour of `srv.py`, writing only to a temporary folder. Always stop Firefox and the server and delete the profile, even after a failure.
- [ ] **Step 3:** Run `python3 tests/run.py`. Expected: FAIL, because `app-checks.html` does not exist.
- [ ] **Step 4:** Copy `site/test.html` to `tests/app-checks.html`. Load `/index.html` instead of `index.html`, and set `window.report` to the result lines instead of posting them.
- [ ] **Step 5:** Run `python3 tests/run.py`. Expected: PASS, 108 checks.
- [ ] **Step 6:** Prove the checks can catch a fault. In a temporary copy of the project, one at a time: make `saveNote` return without storing; make `exportBackup` skip attached files; make `eraseNote` keep the note. Run that copy's suite. Expected: FAIL each time. If one passes, add the missing check.
- [ ] **Step 7: Checkpoint.** Also confirm that no `notes-test-*` folder remains in `~/snap/firefox/common`.

### Task 2: The library as one file

**Files:** Create `vendor/build-prosemirror.sh`, `vendor/prosemirror.js`, `vendor/LICENSE-prosemirror.txt`, `tests/test_vendor.py`

**Interfaces:**
- Produces: global `PM` with `Schema, Slice, Fragment, EditorState, Plugin, PluginKey, TextSelection, Selection, AllSelection, EditorView, Decoration, DecorationSet, keymap, baseKeymap, newlineInCode, history, undo, redo, closeHistory`.

- [ ] **Step 1:** Write the failing tests in `tests/test_vendor.py`. They load the script into a blank page:

```python
def test_exports(self):      # every name listed above is defined on window.PM
def test_is_self_contained(self):  # no "import(", "require(" or "sourceMappingURL" in the file
def test_size(self):         # os.path.getsize("vendor/prosemirror.js") < 300_000
```

- [ ] **Step 2:** Run `python3 tests/run.py vendor`. Expected: FAIL, file missing.
- [ ] **Step 3:** Write and run `vendor/build-prosemirror.sh`. It works in `mktemp -d`, downloads the npm tarballs, checks each against a sha512 written in the script, and bundles with `esbuild --bundle --minify --format=iife --global-name=PM --legal-comments=inline`. Pin: `prosemirror-model 1.25.13`, `-transform 1.12.7`, `-state 1.4.4`, `-view 1.44.0`, `-keymap 1.2.3`, `-commands 1.7.2`, `-history 1.5.2`, `orderedmap 2.1.1`, `w3c-keyname 2.2.8`, `rope-sequence 1.3.4`, `@esbuild/linux-x64 0.28.2`. Put the ten library licences in `LICENSE-prosemirror.txt`.
- [ ] **Step 4:** Run `python3 tests/run.py vendor`. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 3: Text to blocks and back

**Files:** Create `code-text.js`, `tests/test_code_text.py`

**Interfaces:**
- Produces, as globals:
  - `parseBody(text) -> Block[]`, where `Block` is `{type: "line", parts: [{text, code}]}` or `{type: "code", language, text}`. Parts are never empty; an empty line has `parts: []`. `parseBody("")` is one empty line.
  - `serializeBody(blocks) -> string`
  - `insideOpenFence(text) -> boolean`: true if `text` ends after an opening fence that has not been closed.
  - `withoutBackticks(text) -> string`: as in `app.js` now, but a fence may be three or more backticks.

Rules the tests do not fully determine:
- Scan left to right. A run of exactly three backticks opens a box anywhere and closes at the next three, as `CODE` in `app.js` does now. A run of four or more opens one only at the start of a line, and closes at a line holding exactly that many.
- An opening fence that is never closed makes everything after it plain.
- Language, and the single newline trimmed at each end of a box, work as `drawBody` in `app.js` does now.
- Text before or after a fence on the same line becomes its own line.
- `serializeBody` writes a box as fence, language, newline, text, newline, fence. The fence is three backticks, or one more than the longest run in the text if that run is three or more. Single-line code gets single backticks. Blocks are joined with newlines.

- [ ] **Step 1:** Write the failing tests:

```python
CASES = [  # text, expected blocks written as: "L:" line with code in [brackets], "C(lang):" box
  ("", ["L:"]),
  ("Run `npm ci` or ``npm test``", ["L:Run [npm ci] or [npm test]"]),
  ("```js\nlet a = `x`;\n```\nafter", ["C(js):let a = `x`;", "L:after"]),
  ("```one\nliner```", ["C(one):liner"]),
  ("```quick```", ["C():quick"]),
  ("a ```x``` b", ["L:a ", "C():x", "L: b"]),
  ("open ``` then `x`", ["L:open ``` then `x`"]),
  ("````\n```\n````", ["C():```"]),
  ("```\n\n```", ["C():"]),
]
def test_parse(self)                       # each case
def test_tidied_form(self):                # "``a``" -> "`a`"; "```quick```" -> "```\nquick\n```"
def test_text_without_backticks_is_exact(self):  # serialize(parse(s)) == s for tabs, double spaces, blank lines, "<b>", emoji
def test_inside_open_fence(self):          # "x\n```js\na" True; "```a```" False; "````\n```" True
def test_without_backticks(self):          # "````js\nx\n````" -> "x\n"
def test_random_blocks_survive(self):      # 5,000 seeded random block lists: lines from "ab \t<", boxes from "ab`\n ", languages "" or "js";
                                           # parse(serialize(b)) == b
def test_random_text_survives(self):       # 5,000 seeded random strings from "ab`\n": t = serialize(parse(s));
                                           # serialize(parse(t)) == t, and s and t are equal once "`" and "\n" are removed
```

- [ ] **Step 2:** Run `python3 tests/run.py code_text`. Expected: FAIL, `parseBody is not defined`.
- [ ] **Step 3:** Implement `code-text.js`.
- [ ] **Step 4:** Run it again. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 4: An editor that formats on Enter

**Files:** Create `editor.js`, `tests/editor.html`, `tests/test_editor.py`

**Interfaces:**
- Consumes: `PM`, `parseBody`, `serializeBody`.
- Produces: `createEditor(mount, {placeholder, onChange, onPaste, copyText}) -> {show(id, text, readOnly), text(), focus(), view}`.
  - `onChange(text)` fires on every edit, never from `show`. `onPaste(event) -> boolean` returns true when the app has taken the paste. `copyText(text) -> Promise<boolean>`.
  - `show` with the same `id`, text and `readOnly` does nothing. Anything else replaces the content; with the same `id` it keeps the cursor as near as it can.
  - `text()` returns the exact text given to `show` until the first edit.
  - `view` is the ProseMirror `EditorView`.
- Produces: `formatFinished(view, upTo)`, internal to `editor.js`: re-reads each stretch of lines between boxes, as far as position `upTo`, with `parseBody(serializeBody(...))`, and replaces a stretch only if the result differs. Calls `PM.closeHistory` first, so that one Undo restores the backticks.
- `tests/editor.html` mounts the editor with the app's `style.css` and records calls in `window.changes`.

Schema: `doc` holds `line | code_block`; `line` holds text with a `code` mark; `code_block` holds plain text and has a `language` attribute. The editor always keeps a line after a last box. That line is saved like any other.

- [ ] **Step 1:** Write the failing tests, using real keys:

```python
def test_inline_on_enter(self):        # type "Run `git pull`" ENTER -> one .code-inline "git pull"; saved "Run `git pull`\n"
def test_not_before_enter(self):       # type "`a` b" -> no .code-inline
def test_box_on_enter(self):           # "```js" ENTER "a" ENTER "```" -> no .code-block; ENTER -> box "a", label "js"; then "z" -> saved "```js\na\n```\nz"
def test_open_fence_stays_plain(self): # "```" ENTER "`x`" ENTER -> no code
def test_undo_brings_backticks_back(self)
def test_leaving_the_text_formats(self):   # type "`a`", click another control -> .code-inline
def test_window_blur_does_not_format(self): # dispatch blur on the editor while document.activeElement is still it -> no .code-inline
def test_opening_formats_but_never_saves(self): # show("1", "``a``") -> .code-inline "a", changes == [], text() == "``a``"
def test_old_text_survives_an_edit(self): # show "\tx  y <b>hi</b> 😀\n\n``a``\nend", type "!" at the end -> "\tx  y <b>hi</b> 😀\n\n`a`\nend!"
def test_same_text_keeps_cursor(self)
def test_changed_text_replaces(self)
def test_read_only(self):              # typing changes nothing
def test_placeholder(self):            # visible only when empty
```

- [ ] **Step 2:** Run `python3 tests/run.py test_editor`. Expected: FAIL, `createEditor is not defined`.
- [ ] **Step 3:** Implement. The editable element has `role="textbox"`, `aria-multiline="true"` and `aria-label="Note"`. Code has `spellcheck="false"`. The box is a node view with the label (or "Code") and a Copy button, which Task 6 makes work.
- [ ] **Step 4:** Run it again. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 4b: Headings and lists (added during the build)

**Files:** Modify `code-text.js`, `editor.js`, `style.css` (new rules only), `tests/test_code_text.py`, `tests/test_editor.py`

**Interfaces:** A line block becomes `{type: "line", prefix, parts}`. `prefix` is the exact text that makes the line special (`"## "`, `"  - "`, `"3. "`) or `""`, so saving is `prefix` plus the parts. `withoutBackticks` is replaced by `plainText(text)`, which also drops prefixes.

- [ ] Write failing tests for each numbered point under "Headings and lists" in the spec, see them fail, implement, see them pass, checkpoint.

### Task 5: Editing code in place

**Files:** Modify `editor.js`, `tests/test_editor.py`

- [ ] **Step 1:** Write the failing tests:

```python
def test_type_inside_box(self):            # click in the box, type -> saved inside the fences; no backticks visible
def test_enter_inside_box_adds_line(self)
def test_down_leaves_last_line_of_box(self)
def test_click_below_box_leaves_it(self)
def test_up_from_first_box_adds_line(self): # note starts with a box; UP on its first line, type "t" -> text starts "t\n```"
def test_backspace_at_start_unformats_box(self): # "```\na\nb\n```" -> two plain lines "a" and "b"
def test_fence_typed_in_box_survives(self): # type "```" in a box, show() the saved text again -> same box text
def test_typing_at_end_extends_inline(self): # "`git pul`" + "l" -> "`git pull`"
def test_right_steps_out_of_inline(self):   # at the end of `a`: RIGHT "b" -> "`a`b"
def test_left_steps_out_at_line_start(self): # line starts with `a`: cursor at its start, LEFT "b" -> "b`a`"
def test_ctrl_e_unformats_inline(self):     # "x `a` y" -> "x a y"
def test_backtick_ignored_in_inline(self)
def test_select_all_delete(self):           # note with boxes: CTRL+a BACKSPACE -> saved "" and "hi" can be typed
```

- [ ] **Step 2:** Run `python3 tests/run.py test_editor`. Expected: the new tests FAIL on their assertions, except that behaviour ProseMirror already provides may pass. For each test that passes at once, break the behaviour briefly and see the test fail before keeping it.
- [ ] **Step 3:** Implement as one `PM.keymap` placed before `baseKeymap` (`Mod-e` for Ctrl+E and Cmd+E), plus `handleTextInput` for the backtick rule.
- [ ] **Step 4:** Run it again. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 6: Copy and paste

**Files:** Modify `editor.js`, `style.css` (new rules only), `tests/test_editor.py`

- [ ] **Step 1:** Write the failing tests. Copying uses real clicks and a real Ctrl+V into a plain textarea on `editor.html`:

```python
def test_copy_box(self):            # exact text, no fences or label; button reads "Copied"
def test_copy_inline_icon(self):    # .copy-inline after the code: copies "git pull"
def test_copy_works_when_read_only(self)
def test_icon_does_not_move_text(self): # position of the text after the code is the same with and without hover
def test_clicking_inline_edits(self):   # cursor lands in the code; nothing copied
def test_copy_selection_in_code(self):  # selection inside one piece: code only
def test_copy_wide_selection(self):     # "x `a` y" selected whole -> "x `a` y"
def test_paste_is_plain_text(self):     # text/html on the clipboard is ignored
def test_paste_formats_finished_code(self)
def test_paste_after_open_fence_stays_plain(self)
def test_paste_in_inline(self):         # "a`b\nc" goes in as "ab c"
def test_paste_in_box_is_exact(self)
def test_app_can_take_paste(self):      # onPaste returns true -> editor unchanged
def test_file_drop_is_left_to_app(self) # a drop with Files changes nothing in the editor and reaches window
def test_large_paste(self):             # 5,000 lines arrive; the next typed letter reaches onChange in under 200 ms
```

- [ ] **Step 2:** Run `python3 tests/run.py test_editor`. Expected: the new tests FAIL; treat any early pass as in Task 5.
- [ ] **Step 3:** Implement with `handlePaste`, `handleDOMEvents.drop`, `clipboardTextSerializer`, and a widget decoration after each piece of single-line code: `button.copy-inline`, label "Copy code". With a mouse it takes no width, and appears on hover or when the cursor is in the code. Under `@media (hover: none)` it always shows and always has its own space. After copying, its title reads "Copied" for two seconds.
- [ ] **Step 4:** Run it again. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 7: Switch the app over

**Files:** Modify `index.html`, `app.js`, `style.css`, `README.md`, `tests/app-checks.html`, `tests/test_app.py`

**Interfaces:** Consumes `createEditor` (Task 4) and `plainText` (Task 4b).

- [ ] **Step 1:** Copy `index.html`, `app.js`, `style.css` and `README.md` to `/home/hayzle/Documents/Note-before-editor/`, outside the published folder. If it exists, stop and ask.
- [ ] **Step 2:** In `tests/app-checks.html`, add a helper that replaces the open note's text with real edits through ProseMirror (`noteEditor.view.dispatch`), and use it wherever a check sets `#body`'s value. Remove only the checks about Done, the hidden view, Esc, Enter-to-edit and click-to-copy on single-line code. Set the expected count in `test_app.py` to the new total and list the removed checks in the report to the owner.
- [ ] **Step 3:** Add failing tests to `tests/test_app.py`:

```python
def test_enter_formats_and_saves(self):  # new note, type "`a`" ENTER -> .code-inline, and localStorage holds "`a`\n"
def test_no_done_button(self)
def test_title_enter_moves_to_text(self)
def test_other_tab_updates_open_note(self)
def test_trash_is_read_only_and_copies(self)
def test_image_paste_attaches(self)      # through the app's existing paste rules
def test_opening_old_note_does_not_rewrite_it(self): # localStorage string for the note is identical after opening and leaving
def test_editor_missing(self):           # serve a 404 for vendor/prosemirror.js: #problem is shown, notes unchanged, Download backup works
def test_opens_from_disk(self):          # file:// copy inside the throwaway profile folder: type and format
```

- [ ] **Step 4:** Run `python3 tests/run.py test_app`. Expected: the new tests FAIL.
- [ ] **Step 5:** Wire it up:
  - `index.html`: `#body` becomes a `div`; remove `#view` and `#done`; load `vendor/prosemirror.js`, `code-text.js` and `editor.js` before `app.js`.
  - `app.js`: a global `const noteEditor`. `renderEditor` calls `noteEditor.show(note.id, note.body, note.deleted)`; `editNote` reads `noteEditor.text()`. Turn the document `paste` listener's rules into `pasteFiles(event) -> boolean`, used by `onPaste` and by that listener when the event is not already handled. Delete the "Code" section except `copyText`, and the `done`, `view` and `body` key and focus handlers.
  - If `PM` is missing, call `showProblem("The editor could not load, so notes cannot be opened or changed. Reload the page. Your notes are safe, and Download backup still works.")`, and leave `#body` empty and read-only.
  - `style.css`: move the `#view` rules to `#body` and remove the rest of the `#view` rules.
  - Placeholder: ``Start writing. Put code between `backticks`, or ``` for several lines, then press Enter.``
- [ ] **Step 6:** Run `python3 tests/run.py`. Expected: everything passes.
- [ ] **Step 7:** Take screenshots of a note with both kinds of code at 1400×800 light and dark, 900×700 and 375×700. Compare them with `Note-before-editor`. Expected: the code looks the same, apart from the copy icon.
- [ ] **Step 8:** Update `README.md`: the code line in the feature list, the new files in the table, and that `docs`, `tests` and `.claude` need not be uploaded.
- [ ] **Step 9: Checkpoint.** Tell the owner what needs a hand check: Chrome, Safari, and a phone keyboard.
