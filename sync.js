"use strict";

// Signs in with Google through Supabase and keeps this browser's items the same as the
// online copy. It knows nothing about notes: an item is an id and a text, and the app
// says what is here and puts what arrives in place. Files are kept the same way, except
// that their contents go to Supabase Storage rather than into an item.
//
// For each item it remembers the online version (rev) and a hash of the text both sides
// last had. What differs from that hash was changed here; what has another rev was
// changed elsewhere. An upload names the rev it replaces, so it never overwrites a
// change it has not seen.

const SESSION_KEY = "plain-notes:session";
const SYNC_KEY = "plain-notes:sync";
const ERASED_KEY = "plain-notes:erased:"; // items erased here and not yet online
const VERIFIER_KEY = "plain-notes:sign-in"; // only for this tab, while away at Google

function hashOf(text) {
  if (text === null) return "erased";
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 2654435761);
    b = Math.imul(b ^ code, 1597334677);
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
  return (b >>> 0).toString(36) + (a >>> 0).toString(36) + text.length.toString(36);
}

const SIGNED_OUT = "Sign in again to keep syncing. Your notes are still on this device.";

// items()          -> Map of id -> text, everything here worth keeping
// clean(id, text)  -> the text as items() would give it, or null if it is unusable
// receive(changes) -> puts [{ id, text }] in place; a null text erases
// keepBoth(id, mine, theirs) -> called when both sides changed; mine stays
// show({ email, state, text })  -> state is "out", "busy", "synced" or "problem"
// say(text)        -> tells the user something once
// files            -> left out, no file syncing. Otherwise:
//   wanted()       -> the ids of the files the items still name
//   here()         -> the ids of the files whose contents are on this device
//   read(id)       -> its contents, or null
//   write(id, blob)-> keeps contents that arrived
//   name(id)       -> what to call it when something goes wrong
//   arrived()      -> some contents arrived, so show them
function createSync({ url, key, items, clean, receive, keepBoth, show, say, files }) {
  const base = url.replace(/\/+$/, "");
  let timer = null;
  let running = false;
  let again = false;
  let receiving = false;

  const read = (name) => {
    try { return JSON.parse(localStorage.getItem(name)); } catch { return null; }
  };
  const write = (name, value) => {
    try {
      if (value === null) localStorage.removeItem(name);
      else localStorage.setItem(name, JSON.stringify(value));
    } catch { /* storage is full: the next sync just has more to compare */ }
  };
  const session = () => read(SESSION_KEY);
  const tell = (state, text) => show({ email: session()?.email || "", state: session() ? state : "out", text });

  // Only one tab at a time may renew the session or sync.
  const alone = (run) => (navigator.locks ? navigator.locks.request("plain-notes-sync", run) : run());

  /* ---------- Signing in ---------- */

  // raw sends a file, and wants: "blob" asks for one. Files are given longer, as they can be large.
  async function ask(path, { method = "GET", body, raw, wants, token, prefer } = {}) {
    const headers = { apikey: key };
    if (body) headers["Content-Type"] = "application/json";
    if (raw) headers["Content-Type"] = raw.type || "application/octet-stream";
    if (token) headers.Authorization = `Bearer ${token}`;
    if (prefer) headers.Prefer = prefer;
    const response = await fetch(base + path, {
      method, headers, body: raw || (body && JSON.stringify(body)), cache: "no-store",
      signal: AbortSignal.timeout(raw || wants ? 300000 : 30000),
    });
    if (wants === "blob" && response.ok) return response.blob();
    const text = await response.text();
    let answer = null;
    try { answer = JSON.parse(text); } catch { /* not from Supabase itself */ }
    if (!response.ok) {
      throw Object.assign(new Error(answer?.msg || answer?.message || answer?.error_description || `error ${response.status}`), { status: response.status });
    }
    return answer;
  }

  function keepSession(answer) {
    if (!answer?.access_token || !answer.refresh_token || !answer.user?.id) throw new Error("the answer was incomplete");
    write(SESSION_KEY, {
      token: answer.access_token,
      refresh: answer.refresh_token,
      until: Date.now() + answer.expires_in * 1000,
      user: answer.user.id,
      email: answer.user.email || "",
    });
  }

  const base64url = (bytes) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

  async function signIn() {
    if (!crypto.subtle) return say("Signing in needs an https address, or localhost.");
    const verifier = base64url(crypto.getRandomValues(new Uint8Array(48)));
    const challenge = base64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
    try {
      sessionStorage.setItem(VERIFIER_KEY, JSON.stringify({ verifier, hash: location.hash }));
    } catch {
      return say("This browser is blocking storage, so signing in cannot work.");
    }
    location.assign(`${base}/auth/v1/authorize?` + new URLSearchParams({
      provider: "google",
      redirect_to: location.origin + location.pathname,
      code_challenge: challenge,
      code_challenge_method: "s256",
    }));
  }

  // Back from Google: takes the answer out of the address, then finishes signing in.
  async function finishSignIn() {
    const query = new URLSearchParams(location.search);
    const fragment = new URLSearchParams(location.hash.slice(1));
    const code = query.get("code");
    const refused = query.get("error_description") || query.get("error") || fragment.get("error_description") || fragment.get("error");
    if (!code && !refused) return;
    let started = null;
    try {
      started = JSON.parse(sessionStorage.getItem(VERIFIER_KEY));
      sessionStorage.removeItem(VERIFIER_KEY);
    } catch { /* storage blocked */ }
    history.replaceState(null, "", location.pathname + (started?.hash || ""));
    if (!started) return; // not a sign-in begun in this tab
    if (refused) return say(`Could not sign in: ${refused}.`);
    try {
      keepSession(await ask("/auth/v1/token?grant_type=pkce", { method: "POST", body: { auth_code: code, code_verifier: started.verifier } }));
    } catch (error) {
      say(`Could not sign in: ${error.message}.`);
    }
  }

  async function renew(current) {
    try {
      keepSession(await ask("/auth/v1/token?grant_type=refresh_token", { method: "POST", body: { refresh_token: current.refresh } }));
    } catch (error) {
      if ([400, 401, 403].includes(error.status)) {
        write(SESSION_KEY, null);
        throw Object.assign(error, { ended: true });
      }
      throw error;
    }
  }

  function signOut() {
    return alone(async () => {
      const token = session()?.token;
      write(SESSION_KEY, null);
      tell("out", "");
      if (token) await ask("/auth/v1/logout?scope=local", { method: "POST", token }).catch(() => { /* this device has forgotten it anyway */ });
    });
  }

  // The session may have expired early, so a refusal is tried once more with a new one.
  async function signedIn(run) {
    if (session() && session().until < Date.now() + 60000) await renew(session());
    const attempt = () => {
      const current = session();
      if (!current) throw Object.assign(new Error("signed out"), { ended: true });
      return run(current.token);
    };
    try {
      return await attempt();
    } catch (error) {
      if (error.status !== 401) throw error;
      await renew(session());
      return attempt();
    }
  }

  const table = (path, options) => signedIn((token) => ask(`/rest/v1/items?${path}`, { ...options, token }));
  const store = (path, options) => signedIn((token) => ask(`/storage/v1/${path}`, { ...options, token }));

  /* ---------- Syncing ---------- */

  async function download(state) {
    // Missing here without having been erased means this browser lost it: fetch it again.
    const here = items();
    for (const [id, [, hash]] of Object.entries(state.known)) {
      if (hash === "erased" || here.has(id) || localStorage.getItem(ERASED_KEY + id) !== null) continue;
      delete state.known[id];
      state.cursor = 0;
    }

    for (;;) {
      const rows = await table(`select=id,data,rev&rev=gt.${state.cursor}&order=rev.asc&limit=500`);
      if (!rows.length) return;
      const mineNow = items();
      const changes = [];
      const both = [];
      for (const { id, data, rev } of rows) {
        state.cursor = rev;
        const before = state.known[id];
        if (before?.[0] === rev) continue;
        const theirs = data === null ? null : clean(id, data);
        if (data !== null && theirs === null) continue;
        const mine = mineNow.get(id) ?? null;
        const changedHere = hashOf(mine) !== (before ? before[1] : "erased");
        if (mine !== theirs) {
          if (!changedHere || mine === null) changes.push({ id, text: theirs });
          else if (theirs !== null) both.push([id, mine, theirs]);
        }
        state.known[id] = [rev, hashOf(theirs)];
      }
      receiving = true;
      try {
        both.forEach((args) => keepBoth(...args));
        receive(changes);
      } finally {
        receiving = false;
      }
      changes.forEach(({ id }) => write(ERASED_KEY + id, null));
      write(SYNC_KEY, state);
    }
  }

  // Returns whether something had changed online meanwhile, so it must be downloaded first.
  async function upload(state) {
    let behind = false;
    const sent = (id, rev, text) => {
      state.known[id] = [rev, hashOf(text)];
      if (rev === state.cursor + 1) state.cursor = rev; // no need to download our own change
      write(SYNC_KEY, state);
    };
    const here = items();
    const added = [];
    const changed = [];
    for (const [id, text] of here) {
      write(ERASED_KEY + id, null);
      if (!state.known[id]) added.push({ id, data: text });
      else if (state.known[id][1] !== hashOf(text)) changed.push([id, text]);
    }
    for (const name of Object.keys(localStorage).filter((name) => name.startsWith(ERASED_KEY))) {
      const id = name.slice(ERASED_KEY.length);
      if (state.known[id] && state.known[id][1] !== "erased") changed.push([id, null]);
      else write(name, null);
    }

    for (let i = 0; i < added.length; i += 50) {
      const batch = added.slice(i, i + 50);
      const rows = await table("on_conflict=user_id,id&select=id,rev", {
        method: "POST", body: batch, prefer: "resolution=ignore-duplicates,return=representation",
      });
      const texts = new Map(batch.map(({ id, data }) => [id, data]));
      rows.forEach(({ id, rev }) => sent(id, rev, texts.get(id)));
      if (rows.length < batch.length) behind = true;
    }
    for (const [id, text] of changed) {
      const rows = await table(`id=eq.${encodeURIComponent(id)}&rev=eq.${state.known[id][0]}&select=id,rev`, {
        method: "PATCH", body: { data: text }, prefer: "return=representation",
      });
      if (!rows.length) {
        behind = true;
        continue;
      }
      sent(id, rows[0].rev, text);
      if (text === null) write(ERASED_KEY + id, null);
    }
    return behind;
  }

  /* ---------- The contents of photos, files and drawings ---------- */

  // One object per file, in the person's own folder of the bucket made by docs/supabase.sql.
  const BUCKET = "files";
  const PAGE = 1000;
  const DAY = 24 * 60 * 60 * 1000;
  const at = (user, id) => `object/${BUCKET}/${user}/${encodeURIComponent(id)}`;
  let toldAboutStore = false;

  // What is in the bucket: id -> when it was put there.
  async function stored(user) {
    const there = new Map();
    for (let offset = 0; ; offset += PAGE) {
      const rows = await store(`object/list/${BUCKET}`, { method: "POST", body: { prefix: `${user}/`, limit: PAGE, offset } });
      for (const row of rows) if (row?.name) there.set(row.name, Date.parse(row.created_at) || 0);
      if (rows.length < PAGE) return there;
    }
  }

  async function syncFiles(user) {
    let there;
    try {
      there = await stored(user);
    } catch (error) {
      // The bucket is missing: the project was set up before files synced.
      if (![400, 404].includes(error.status)) throw error;
      if (!toldAboutStore) say("Photos, files and drawings are not syncing yet: the files store is missing from your Supabase project. See docs/sign-in-setup.md.");
      toldAboutStore = true;
      return;
    }
    const wanted = new Set(files.wanted());
    const here = new Set(await files.here());
    const tooBig = [];
    let failed = 0;
    let came = false;
    for (const id of wanted) {
      try {
        if (here.has(id) && !there.has(id)) {
          const blob = await files.read(id);
          if (blob) await store(at(user, id), { method: "POST", raw: blob });
        } else if (!here.has(id) && there.has(id)) {
          await files.write(id, await store(at(user, id), { wants: "blob" }));
          came = true;
        }
      } catch (error) {
        if (error.status === 413) tooBig.push(files.name(id));
        else failed++;
      }
    }
    if (came) files.arrived();
    // Left a day, so a file is never taken for rubbish while the note that names it is still on its way.
    for (const [id, when] of there) {
      if (!wanted.has(id) && Date.now() - when > DAY) await store(at(user, id), { method: "DELETE" }).catch(() => { /* next time */ });
    }
    if (tooBig.length) say(`Too large to sync, so kept only on this device: ${[...new Set(tooBig)].join(", ")}.`);
    else if (failed) say(`${failed === 1 ? "A photo, file or drawing" : failed + " photos, files or drawings"} did not sync this time. It will be tried again.`);
  }

  async function syncOnce() {
    const { user } = session() || {};
    if (!user) return;
    let state = read(SYNC_KEY);
    if (state?.user !== user) state = { user, cursor: 0, known: {} };
    for (let round = 0; round < 5; round++) {
      await download(state);
      if (!(await upload(state))) break;
    }
    if (files) await syncFiles(user);
  }

  async function sync() {
    clearTimeout(timer);
    if (!session()) return tell("out", "");
    if (running) {
      again = true;
      return;
    }
    running = true;
    tell("busy", "Syncing…");
    try {
      await alone(syncOnce);
      tell("synced", `Synced at ${new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}.`);
    } catch (error) {
      if (error.ended) {
        tell("out", "");
        say(SIGNED_OUT);
      } else if (error.status && error.status < 500) {
        tell("problem", `Not synced: ${error.message}. Your notes are saved on this device.`);
      } else {
        tell("problem", "Not synced: could not reach Supabase. Your notes are saved on this device and will sync later. "
          + "If this lasts, the project may be paused: restart it at supabase.com.");
      }
    } finally {
      running = false;
      if (again) {
        again = false;
        soon();
      }
    }
  }

  // Waits for a pause in typing.
  function soon() {
    if (receiving || !session()) return;
    clearTimeout(timer);
    timer = setTimeout(sync, 2000);
    tell("busy", "Changes not synced yet.");
  }

  return {
    signIn,
    signOut,
    sync,
    soon,
    erased(id) {
      if (receiving || !(session() || read(SYNC_KEY))) return;
      write(ERASED_KEY + id, 1);
      soon();
    },
    // Call before the address is read: it takes the sign-in's answer out of it.
    start() {
      tell("busy", "");
      finishSignIn().then(sync);
      addEventListener("online", sync);
      addEventListener("storage", (e) => { if (e.key === SESSION_KEY || e.key === null) sync(); });
      document.addEventListener("visibilitychange", () => { if (!document.hidden) sync(); });
      setInterval(() => { if (!document.hidden) sync(); }, 60000);
    },
  };
}

// A key that could do anything must never be on a web page.
function isSecretKey(key) {
  if (key.startsWith("sb_secret_")) return true;
  try { return JSON.parse(atob(key.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).role === "service_role"; } catch { return false; }
}
