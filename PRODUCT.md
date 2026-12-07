# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One person: the owner. Notes is a personal tool built for its author's own use. Other people can deploy their own copy (the README explains how), but that is a side effect, not a goal, and design decisions are made for the owner.

## Product Purpose

A plain place to write and keep notes and tasks, mainly:

- **Developer notes and code:** commands, snippets and technical notes, with code boxes coloured by language and copied in one click.
- **General writing:** personal notes, lists and ideas.

Tasks (a table or a board) and drawings are supporting features. Success means the app is quick to open, quick to write in, and never loses anything.

## Positioning

Notes is owned completely by the person using it. It is free to run, with no account needed. Notes stay in the user's own browser, or in a Supabase project the user owns when sync is on. It is plain text with light markup underneath, formatted as you type, and it has a look of its own rather than borrowing another product's.

## Operating Context

- Used on a computer alongside development work, and on phones (notes and tasks become two tabs).
- Keyboard-driven: Ctrl+K search, Alt+N new note, Alt+Shift+N new folder, Ctrl+B/I, Ctrl+Enter to tick, and markdown-style formatting applied as you type.
- Deployed to GitHub Pages from `main`; also runs opened straight from disk or through `python3 serve.py`.

## Capabilities and Constraints

- Notes in folders, pinned notes, search that highlights matches, a trash with undo, and automatic saving.
- Note bodies are stored as plain text with light markup: headings, lists, checklists, code fences, bold/italic, links, `{colour}` spans and `{file:id}` embeds for photos, files and drawings. A Contents list appears for notes with two or more headings.
- Tasks have a deadline, status, priority and notes, shown as a table or a board grouped by status.
- Backup and restore saves everything, files included, as one file.
- Optional Google sign-in and sync through the owner's own Supabase project. When sync is on, a sign-in screen locks the app.
- Technical rules from CLAUDE.md: static files, no build step, no dependencies loaded from other sites, and it must keep working from `file://`.

## Brand Commitments

- **Its own look, "Signal"** (chosen 2026-12-07, replacing an earlier GitHub look for the sake of personality): graphite and ink with one amber signal colour, mint for done, coral for warnings; serif headings (Newsreader) with IBM Plex Sans and IBM Plex Mono, bundled; sharp 3px corners. Light and dark versions. Every text colour meets WCAG AA. The look should feel like the owner's own app, not like any other product.
- The name is "Notes". The interface copy is plain, short and literal (for example "New note", "Delete all done tasks", "Restore from a backup…").

## Evidence on Hand

None needed, and none to invent: this is a personal tool with no marketing surface, customers, testimonials or metrics.

## Product Principles

1. **Writing comes first.** Opening the app and getting words or code down should take no effort; the interface stays out of the way.
2. **Its own character, familiar behaviour.** The look is distinctive; the way things work stays conventional and predictable.
3. **Never lose anything.** Saving as you type, undo, the trash and backups matter more than features.
4. **Plain underneath.** The text format stays readable as text, so notes are never locked into the app.
