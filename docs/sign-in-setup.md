# Turn on Google sign-in and syncing

About 15 minutes, once. Everything here is on free plans. Menu names may differ a little.

## 1. Make the Supabase project

1. Sign up at https://supabase.com and create a project. Keep the database password somewhere safe; the app does not need it.
2. Open **SQL Editor**, paste all of [supabase.sql](supabase.sql), and press **Run**. This makes the table for notes and the store for photos, files and drawings. If you set your project up before files synced, run the file again: the second half is safe to repeat.
3. In the project's settings, find the **Project URL** (`https://SOMETHING.supabase.co`) and, under **API Keys**, the **publishable key** (`sb_publishable_…`).

## 2. Let Google sign you in

1. Open https://console.cloud.google.com and create a project.
2. Open **Google Auth Platform** (or "OAuth consent screen"). Choose **External**, and leave it in **Testing**. Under **Audience**, add your own Google address as a test user. Nobody else can then sign in.
3. Under **Clients**, create a client of the type **Web application**. As **Authorized redirect URI**, enter
   `https://SOMETHING.supabase.co/auth/v1/callback`
4. Copy the client ID and client secret.
5. In Supabase, open **Authentication → Sign In / Providers → Google**, switch it on, and paste both.

The client secret goes only into Supabase. Never put it in the app's files or send it to anyone.

## 3. Say where the app lives

In Supabase, open **Authentication → URL Configuration**:

- **Site URL**: the address of your site, such as `https://my-notes.netlify.app`
- **Redirect URLs**: add `http://localhost:8000/**` and your site's address followed by `/**`

## 4. Fill in config.js

```js
const SYNC = {
  url: "https://SOMETHING.supabase.co",
  key: "sb_publishable_…",
};
```

These two are not secret: they end up in every visitor's browser. The database rules protect your notes.

## 5. Sign in, then lock the door

1. Open the app and press **Sign in**. Notes already in that browser are uploaded.
2. In Supabase, under **Authentication → Sign In / Providers**, turn off **Allow new users to sign up**. Your account keeps working, and nobody can make another one.

Do this on each device: open the site and sign in.

## Good to know

- Free projects pause after about a week without use. Your notes stay on your devices. Restart the project on its Supabase page and they sync again.
- Photos, files and drawings sync too, in Supabase Storage. A file over 50 MB is more than a free project takes, so it stays on the device it was added on and the app says so. Free projects come with 1 GB.
- A file arrives shortly after the note that holds it, so a picture may show as a name for a moment on a device that is seeing it for the first time.
- A file nobody's notes name any more is removed from Supabase a day later, not at once, so a slow device is never left without one.
- Notes are stored on Supabase as ordinary text, not encrypted by the app.
- Signing out leaves the notes on that device. On a shared computer, also clear the site's data.
- If a note is changed on two devices before they sync, both are kept. One gets "(other copy)" in its title. A task whose name or notes were changed on both is also kept twice; if only its deadline, status or the like differs, the one on the device that syncs last stays.
