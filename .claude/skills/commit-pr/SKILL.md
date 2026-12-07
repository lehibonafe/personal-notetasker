---
name: commit-pr
description: Add every change, commit, push, and open a pull request, with a short and plain commit message and PR description.
disable-model-invocation: true
---

# Commit and pull request

Ship the working tree as one commit and one pull request. Every message is **short**: a reader gets the change from the title alone, and the body in ten seconds.

## Steps

1. **Read the diff.** Run `git status` and `git diff`, and read every changed file. If a file looks like a secret (`.env`, keys, tokens) or unrelated to the rest, stop and ask. Done when you can say what changed, and why, in one sentence.

2. **Pick the branch.** Find the default branch (`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`) and check the current branch's PRs (`gh pr list --head <branch> --state all`).
   - On the default branch, or on a branch whose PR is merged or closed: `git switch -c <type>/<slug>` (for example `fix/search-marks`).
   - On a branch with an open PR: stay; this commit joins that PR.

   Done when you are on a branch with no merged PR.

3. **Run the tests** for what changed, using the project's own test command (see CLAUDE.md or the README). If one fails, stop and report the output.

4. **Commit.** Run `git add -A`, then commit with:
   - **Subject:** `type: summary`. Use the imperative, lowercase after the colon, at most 50 characters, no full stop. Types: `feat`, `fix`, `style`, `refactor`, `test`, `docs`, `chore`.
   - **Body** (only when the why is not obvious from the subject): a blank line, then one to three lines on *why*, wrapped at 72 characters.
   - The attribution trailer, if the session gives one.

5. **Push:** `git push -u origin <branch>`.

6. **Open the PR** (skip this step if the branch already has an open PR). Run `gh pr create --base <default branch>`:
   - **Title:** the commit subject, in plain words.
   - **Body:** the template below, at most about 15 lines. One idea per bullet, one line per bullet, everyday words.
   - The attribution line, if the session gives one.

7. **Report** in three lines: the PR link, the branch, and the commit hash.

## PR body template

```markdown
## What
- <one change per bullet, at most 4>

## Why
<one sentence>

## Testing
- <what ran, and its result>
- <what did not run, if anything>
```

## Example

Commit:

```
fix: mark search words in link names

Search matched link addresses that the preview never shows,
so a note could be listed with nothing marked in it.
```

PR body:

```markdown
## What
- Search matches what the reader sees: titles, text and file names
- Link addresses no longer count as matches

## Why
A listed note should always show why it matched.

## Testing
- `python3 tests/run.py search`: 4 passed
```
