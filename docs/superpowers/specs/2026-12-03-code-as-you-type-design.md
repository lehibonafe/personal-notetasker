# Code formats as you type: design

Status: approved by the owner on 3 December 2026. Built the same day.

Each point is marked **[decided]** (the owner said it) or **[proposed]** (the
designer's call, approved with this document).

## Intent

The owner wants backtick code in a note to turn into code when they press Enter,
with no need to click Done. Today a note is a plain text box that swaps with a
separate formatted view. This replaces both with one editor that shows formatted
code while you write.

## Goals

- Finished backtick code becomes code on Enter. [decided]
- The Done button and the two-view swap are gone. [decided]
- Formatted code is edited in place, and its backticks never come back when you
  click into it. [decided]
- Code can still be copied with one click. [proposed]
- Existing notes, search and backups keep working. [proposed]

## Non-goals

Syntax colours, bold, checkboxes, Tab indenting in code, pictures between lines of
text, and moving notes between folders. [proposed]

## It has failed if

- Any text in a note is lost or garbled, including by opening an old note.
- Plain typing feels slower or odder than it does now.

## How it behaves

### Turning into code

1. **Single line.** `` `git pull` `` (or double backticks) becomes code when you
   press Enter on that line. [decided]
2. **Several lines.** Inside an unfinished ```` ``` ```` block, Enter adds a line.
   Enter after the closing ```` ``` ```` makes the box and puts the cursor on the
   line below it. [proposed, shown to the owner without objection]
3. A single word after the opening ```` ``` ```` becomes the box's label, as now.
   [proposed]
4. Finished code also formats when you open a note, leave the text, or paste, so a
   last line without Enter is covered. [proposed]
5. An unfinished ```` ``` ```` leaves everything after it as plain text until it is
   closed. Otherwise backticks inside half-written code would format too early.
   This differs slightly from today. [proposed]
6. Ctrl+Z straight after formatting brings the typed backticks back. [proposed]

### Editing code

1. Click in a box or in single-line code and type. [decided]
2. In a box, Enter adds a line. The Down arrow on the last line, or a click below,
   leaves it. There is always a line to type on after a box. [proposed]
3. Backspace at the very start of a box turns it back into ordinary lines.
   [proposed, shown to the owner without objection]
4. Typing at the right-hand end of single-line code extends it. The Right arrow
   steps out of it. Ctrl+E (Cmd+E on a Mac) turns it back into ordinary text.
   [proposed]
5. Single-line code cannot contain a backtick, the same limit as today. Typing one
   there does nothing, and pasting into it drops them. [proposed]

### Copying

1. Boxes keep their Copy button. [proposed]
2. Clicking single-line code now edits it, so a small copy icon appears beside it
   on hover or when the cursor is in it. On touch screens it always shows. It must
   not move the text. [proposed, shown to the owner without objection]
3. A selection inside one piece of code copies only the code. A wider selection
   copies text with its backticks. [proposed]

### Headings and lists (added by the owner on 3 December 2026, during the build)

The owner asked for "headers and lists features". The details are the designer's
calls, made without a further approval step, and are open to change.

1. `# `, `## ` and `### ` at the start of a line make three sizes of heading. `- ` or
   `* ` makes a bullet and `1. ` a numbered item. They format on the space. There
   is no toolbar.
2. Enter in an item starts the next one. Enter in an empty item ends the list. Enter
   after a heading starts an ordinary line.
3. Tab and Shift+Tab move an item in and out. Outside a list, Tab leaves the text.
4. Backspace at the start of the line makes it ordinary text. Ctrl+Z straight after
   formatting brings the typed characters back.
5. Numbers stay in order in the list being edited. Other lists are left as they are.
6. Nothing formats inside code or after an unfinished ```` ``` ````, where `# ` and
   `- ` are often part of the code.
7. They are saved exactly as typed (`- milk`). Old notes whose lines start this way
   show as lists and headings, and their saved text does not change.

### Unchanged

- The look of code in both themes, the title, saving on every change, the photos
  row, shortcuts, and the phone layout.
- Pasted or dropped images and files still attach. Other pastes go in as plain
  text, as now.
- Notes in the trash are read-only, and their code can still be copied.
- If a note changes in another tab, the open editor updates. The cursor stays put
  when the text is the same.
- Opening `index.html` directly from disk still works.

## How notes are saved

- `body` stays plain text with backticks, in the same storage and backup format.
- Opening a note never rewrites it. It is saved only when the owner edits it.
- On the first edit, code is tidied: double backticks around single-line code
  become single, and a box gets its ```` ``` ```` on lines of their own. All other
  text stays exactly the same, including blank lines and spaces.
- If a box contains ```` ``` ````, it is saved with a longer fence (four or more
  backticks), and reading understands that. This removes a limit in today's app.
- No character of text may be lost between saving and reopening. Literal backticks
  that look like finished code may appear as code when the note is reopened.
- If the editor file fails to load, the app says so. Notes stay untouched.

## Approaches

| Approach | Trade-off | Result |
| --- | --- | --- |
| **1. ProseMirror library** | Handles undo, pasting, cursor and phone keyboards. First outside code in the app. | **Picked by the owner** |
| 2. Own editor on the browser's built-in editing | No outside code, but more risk of bugs in browsers we cannot test here. | Not picked |
| 3. Text boxes stacked with code boxes | Cannot show single-line code within a sentence. | Ruled out |

## Constraints

- Static files only, free hosting, and nothing loaded from other sites.
- ProseMirror is MIT licensed. The seven core packages and their three small
  dependencies measured 220 KB minified, 74 KB compressed (3 December 2026).
- The library is saved in the project as one ordinary script with fixed versions,
  its licence, and a short note on how to rebuild it. [proposed]
- This computer has no Node. The build tool is downloaded to a temporary folder,
  not installed or kept in the project. [proposed]

## Tests

- The owner invoked test-driven development, so each behaviour above gets a test
  that is seen to fail before its code is written.
- The tests live in `tests/` in the project. The existing 108 checks move there
  first, and the ones about Done and the old view are replaced. [proposed]
- Saving and reopening is also tested with many randomly generated notes, using
  plain text, backticks and blank lines.
- Copying is tested with real clicks and a real paste in Firefox. Chrome, Safari
  and phone keyboards cannot be tested here and need a hand check by the owner.

## Left to the builder

File layout, names, how the editor is wired to the existing code, the copy icon's
drawing, and the build recipe, within the limits above.
