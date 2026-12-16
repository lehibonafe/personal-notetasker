# Notes

A plain, simple note-taking site. No account, no build step, no running costs.

- Folders, pinned notes, and search that highlights the words it finds
- **Bold** and _italic_: the B and I buttons, or Ctrl+B and Ctrl+I. Or write `**bold**` and `_italic_` and press Enter
- Checklists: write `- [ ] ` at the start of a line, or `[] ` and a space. Click a box to tick it, or press Ctrl+Enter. Ticked items are crossed out
- Code: put it between `` `backticks` ``, or between lines of ```` ``` ````, and press Enter. Copy it with one click. Boxes are coloured by language (shell commands, JavaScript, Python, SQL, JSON, YAML, HTML, CSS): name it after the opening fence, as in ```` ```bash ````, or it is guessed from the first line
- Headings (`# `, `## `, `### `) and lists (`- ` or `1. `), formatted as you type. Tab and Shift+Tab move list items in and out
- Coloured text: select words and choose a colour with the A button, or choose one and type. Enter goes back to the normal colour. Code and links keep their own
- Contents: a note with two or more headings gets a list of them at its top right (behind a button when space is tight). Choose one to go there
- Links: paste one and give it a name if you like, or paste it over selected words. Click it to rename or open it (Ctrl+click opens it straight away, ⌘+click on a Mac)
- Photos and files sit in the text, where you put them: paste or drag and drop them (up to 100 MB each). Click one to open it, Backspace to remove it, Undo to bring it back
- Drawings, in a hand-drawn style: the shapes button opens a full-screen pad with boxes, diamonds, ellipses, arrows, lines, a pen and text. Double-click a shape to label it. An arrow drawn from one shape to another stays attached: move either shape and the arrow follows. Done puts the drawing in the note; click it there to change it
- Notes on the left, the open note in the middle, tasks on the right. Each folder holds one note: click the folder to open it. New note asks for a name and makes a folder for it. Search finds every note, including any in no folder. Phones show notes and tasks as two tabs
- Backup and restore: the arrow button at the top right saves everything, photos, files and drawings included, as one file you can keep elsewhere
- Tasks: a table with a deadline, status, priority and notes, or a board with a column per status (to do is amber, in progress blue, done green). Click a task to change it, a column's name to sort by it. The arrows button gives tasks the full width. Search does not look in tasks
- Reminders: the calendar button, next to your profile icon, opens a month view (weeks start on Monday). Click a day, write a reminder and set a time. From an hour before that time it shows a red dot, on the day and on the button, with the number of reminders to look at, and a sound and a browser notification come if the app is open. Tick it done, or snooze it for 10 minutes, an hour or a day. The sound works in any browser or phone, but browsers only allow sound after you have clicked, tapped or pressed a key on the page once (if it was blocked, it plays at your next click), a phone on silent stays silent, and the Sound box in the calendar turns it off. Notifications need the site's web address (https) or `localhost`, and the browser asks for permission the first time you save a reminder
- Saves as you type
- Trash, with undo
- Light and dark themes, switched with the sun/moon button
- Black and white, in light and dark, with serif headings (Newsreader), IBM Plex Sans for text and IBM Plex Mono for code. The fonts come with the app, so it looks the same offline
- Shortcuts: Ctrl+K to search, Alt+N for a new note, Alt+Shift+N for a new folder, Ctrl+B and Ctrl+I for bold and italic, Ctrl+Enter to tick a checklist item (⌘ instead of Ctrl on a Mac)
- Works on phones and computers

## Try it on your computer

Open `index.html` in a browser.

Or run `python3 serve.py` and open http://127.0.0.1:8000/. Notes belong to one web address,
so the two ways do not share them.

## Put it online for free

Step by step, with the sign-in side and what to do when it goes wrong:
[docs/deploy.md](docs/deploy.md). The short version:

**Netlify (easiest, no code)**

1. Create a free account at https://app.netlify.com
2. Go to https://app.netlify.com/drop and drag this whole folder onto the page. (`docs`, `tests`, `.claude` and `serve.py` can be left out.)
3. You get a web address right away. You can change its name in the site settings.

**GitHub Pages**

1. Create a public repository and upload everything in this folder.
2. Open Settings → Pages, choose "Deploy from a branch", then `main` and `/ (root)`.
3. After a minute the site is at `https://YOUR-NAME.github.io/REPOSITORY/`.

Either way the site is only the app, about 700 KB. Your notes are never uploaded, so anyone
who opens the address gets an empty copy of Notes, with their own notes kept in their own browser.

**Taking your notes with you**

Notes belong to one web address, so the online copy starts empty. To move what you already have:

1. On the computer where your notes are, press the backup button (top right) and **Download backup**.
2. Open the new address, press the backup button there, and **Restore from a backup…**

Photos, files and drawings come along too.

## Sign in with Google and sync (optional)

Off until you fill in `config.js`. It uses a free Supabase project of your own:
follow [docs/sign-in-setup.md](docs/sign-in-setup.md).

Once it is on, the site opens on a "Sign in with Google" screen, and notes and tasks
appear only after you sign in. Signing out brings the screen back.

## Where your notes are kept

Notes are kept in the browser you write them in. Without sign-in, nothing is sent
to a server. That also means:

- Without sign-in, notes do **not** sync between devices or browsers.
- Without sign-in, clearing the browser's site data deletes them. Private windows forget them.
- Safari may delete them if you do not visit the site for about a week.
- They belong to one web address. If the address changes, they do not follow.
- Anyone using the same browser profile can read them, signed in or not. They are not encrypted.

With sign-in, everything is also kept in your Supabase project, and comes back when you sign
in again: notes, folders and tasks, and the contents of photos, files and drawings. Files over
50 MB are more than a free project takes, so those stay on the device they were added on.

Without sign-in, photos, files and drawings are kept only in the browser. One you remove from a note
is erased for good the next time you open the app, once a day has passed.

Use **Backup** (the arrow button at the top right) to save everything as one file, and keep that
file somewhere else. It is the only copy of your photos, files and drawings that does not depend
on this browser. Restoring adds what is missing and changes nothing else: a note that differs
here comes back as a copy beside yours, so nothing you have written is overwritten.

## Files

| File | What it is |
| --- | --- |
| `index.html` | The page |
| `style.css` | Colours, type, layout |
| `app.js` | Everything the app does |
| `tasks.js` | The tasks |
| `reminders.js` | Reminders and the calendar: the red dots, snoozing and notifications |
| `config.js` | Your Supabase project, for sign-in and syncing. Empty means off |
| `sync.js` | Signing in and syncing |
| `editor.js` | The text editor |
| `contents.js` | The list of a note's headings |
| `highlight.js` | The colours in boxes of code |
| `draw.js` | The drawing pad, and how drawings are kept and shown |
| `code-text.js` | Turns a note's saved text into code, headings, lists, colours, bold, italic, photos and files, and back |
| `vendor/` | ProseMirror, the library the editor uses, with its licences and how to rebuild it |
| `tests/` | Run with `python3 tests/run.py` (needs Firefox) |
| `serve.py` | Runs the app on this computer |
