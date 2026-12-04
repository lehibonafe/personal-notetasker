# Putting Notes online, step by step

Everything here is free. Pick **one** of the two hosts in part 2. Signing in across devices
(part 4) is optional: without it the app still works, with notes kept in each browser.

## 1. What goes on the web

The app is the files in the project's top folder, plus `fonts/` and `vendor/`. Leave these out:

| Leave out | Why |
| --- | --- |
| `docs/` | These instructions. Not part of the app |
| `tests/` | Only useful on your computer |
| `.claude/` | Editor settings |
| `serve.py` | For running it on your own computer |

Nothing needs building, compiling or installing. The files you have are the files that get served,
which is why `index.html` must sit at the top of whatever you upload, not inside a subfolder.

Together it comes to about 700 KB, most of it the fonts.

## 2. Choose a host

### GitHub Pages

Best if the code is already on GitHub. If it isn't yet, from the project folder:

```bash
git add -A
git commit -m "First version"           # skip if you have committed already
git remote add origin https://github.com/YOUR-NAME/REPOSITORY.git
git push -u origin main
```

Make the repository first at https://github.com/new, empty — no README, no .gitignore — or the
push is refused. GitHub asks for a password but wants a personal access token instead: make one at
https://github.com/settings/tokens with the **repo** box ticked, and paste that as the password.

Then:

1. Open the repository on GitHub → **Settings** → **Pages**.
2. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
3. Choose branch `main` and folder **/ (root)**. Press **Save**.
4. Wait a minute, then reload the page: it shows the address, which looks like
   `https://YOUR-NAME.github.io/REPOSITORY/`.

The repository must be **public** for Pages on a free account. `docs/` and `tests/` are served
too; harmless, since they hold no secrets, but see "Keeping the extras out" below if you'd rather
they weren't.

Every `git push` republishes the site, a minute or so later.

### Netlify

Best if you don't want to use git at all.

1. Make a free account at https://app.netlify.com
2. Open https://app.netlify.com/drop and drag the project folder onto the page.
3. The address appears straight away, like `https://random-words-123.netlify.app`.
4. **Site configuration → Change site name** gives it a name you'll remember.

To update it, drag the folder again onto the same site's **Deploys** tab. Or connect the GitHub
repository under **Add new site → Import an existing project**, and it republishes on every push —
in which case set the publish directory to the repository root and leave the build command empty.

## 3. Check it works

Open the address. You should see an empty Notes, with one blank note. Then:

- Type something, reload the page. It should still be there.
- Press the drawing button, draw a shape, press **Done**. It should appear in the note.
- Open the browser's console (F12) — it should be empty of errors.

If the page is blank or unstyled, the most likely cause is that `index.html` was not at the top of
what you uploaded. Check the address of the page: if it ends in a folder name you didn't expect,
re-upload from one level deeper.

## 4. Sign-in and syncing across devices

Only now, and only if you want your notes to follow you. Two jobs, in this order.

**4a. Set up Supabase and Google.** Follow [sign-in-setup.md](sign-in-setup.md) from the start.
It takes about 15 minutes and creates: a Supabase project, a table and a storage bucket
(from [supabase.sql](supabase.sql)), and a Google sign-in client.

**4b. Tell Supabase about your new address.** This is the step people miss. In Supabase, open
**Authentication → URL Configuration** and set:

- **Site URL** — your address, such as `https://my-notes.netlify.app`
- **Redirect URLs** — add both of these, each on its own line:
  - `https://my-notes.netlify.app/**`
  - `http://localhost:8000/**` (so it keeps working on your computer too)

A GitHub Pages address includes the repository: `https://YOUR-NAME.github.io/REPOSITORY/**`.

If this is wrong, pressing **Sign in** sends you to Google, Google sends you back, and the app
acts as though nothing happened.

**4c. Fill in `config.js`** with your project URL and publishable key, then upload again. Until
this file has both values, the app never shows a Sign in button.

```js
const SYNC = {
  url: "https://SOMETHING.supabase.co",
  key: "sb_publishable_…",
};
```

Those two are meant to be public: they are sent to every visitor's browser, and the database's
own rules are what keep your notes yours. **Never** put the secret (`service_role`) key or the
Google client secret in this file. The app warns you on screen if it spots a secret key.

**4d. Lock the door.** Once you have signed in once on the live site, open Supabase →
**Authentication → Sign In / Providers** and switch off **Allow new users to sign up**.
Your own account keeps working; nobody else can make one. Keeping your Google project in
**Testing**, with only your address as a test user, does the same job from the other side.

## 5. Moving your existing notes over

A new address starts empty — notes belong to one web address, always.

1. On the computer that has your notes, press the backup button (top right) → **Download backup**.
2. Open the new address, press its backup button → **Restore from a backup…** → choose that file.

Photos, files and drawings come along inside the same file. Restoring never overwrites: if a note
differs from one already there, it arrives as a separate copy beside it.

With sign-in turned on you can skip this — sign in on each device instead, and the first one to
sync uploads what it has.

## Keeping the extras out

If you'd rather `docs/` and `tests/` weren't on the web, there are two ways:

- **Netlify:** copy the app files to an empty folder and drag that instead.
- **GitHub Pages:** it publishes a whole branch, so the only real way is a second branch holding
  just the app — more bookkeeping than it is worth. Leaving them is fine: they are plain text and
  reveal nothing you haven't already published.

## When something goes wrong

| What you see | Why, and what to do |
| --- | --- |
| Page loads but looks unstyled | `index.html` isn't at the top level of the upload, or a file was missed. Compare the file list |
| An old version keeps appearing | The browser cached it. Reload with Ctrl+Shift+R. The app's own files carry `?v=` numbers for this reason, so this should be rare |
| **Sign in** does nothing, or returns to an empty app | The redirect URL in Supabase doesn't match the address exactly, `/**` included (4b) |
| Google says "redirect_uri_mismatch" | The Google client's redirect URI must be your **Supabase** callback, `https://SOMETHING.supabase.co/auth/v1/callback`, not your site |
| No **Sign in** button at all | `config.js` is empty, or wasn't uploaded |
| "Signed in, but syncing is off" | A secret key is in `config.js`. Replace it with the publishable one |
| Notes sync, pictures don't | The storage bucket is missing. Re-run the second half of [supabase.sql](supabase.sql) |
| Syncing stopped after a quiet week | Free Supabase projects pause when unused. Open the project's page and restart it. Your notes were never at risk |
| A file "stays on this device" | It's over 50 MB, which is more than a free project accepts. Use **Backup** to carry it instead |

## What this costs

Nothing, on these plans, for one person's notes:

- Netlify free: 100 GB of traffic a month. GitHub Pages free: 100 GB a month, 1 GB of site.
- Supabase free: 500 MB of database (notes are text — thousands of them fit), 1 GB of file storage,
  50 MB per file, and the pause-after-a-week rule above.
- Google sign-in in Testing mode: free, no review, no expiry while the user list is just you.

There is nothing to cancel and no card to give any of them.
