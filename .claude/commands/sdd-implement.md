---
description: Implement the next unchecked task of a spec on its spec branch, verify it, and commit it
argument-hint: <spec number> [task ID]
---

Implement a task from spec `$ARGUMENTS`.

Steps:
1. Parse the arguments: the spec number, plus an optional task ID. Read the spec's `spec.md`, `plan.md`, `tasks.md`
   and `.claude/specs/constitution.md`.
2. Follow `.claude/skills/spec-branch-workflow/SKILL.md`. Make sure you are on `spec/NNN-name` (create it from an
   up-to-date `development` if it doesn't exist) before changing anything.
3. Pick the given task, or the first unchecked `- [ ]` task. Check that all earlier non-`[P]` tasks are done.
   If one is not, tell the user and stop.
4. If the spec status is `Approved`, change it to `In Progress` (both in the spec and in the README table).
5. Implement **only that task**, following `plan.md` exactly. If the plan is wrong or incomplete, stop,
   propose a spec or plan amendment (with a Changelog entry), and ask the user before continuing.
6. Run the task's **Verify** step and show the real output. If it fails, fix the problem or report it honestly.
   Never tick or commit a task that failed.
7. Tick the checkbox in `tasks.md` and commit the task's changes, including the tick, as
   `type(scope): summary (T-NNN-XX)`, with no Co-Authored-By or AI attribution (see the skill).
8. If every task is ticked, run the plan's Verification section. If it passes, set the status to `Done`, commit it,
   push the branch to `origin`, and give the user the PR compare link. Do not open or merge the PR.
