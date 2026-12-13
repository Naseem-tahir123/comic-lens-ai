---
description: Implement the next unchecked task of a spec and verify it
argument-hint: <spec number> [task ID]
---

Implement a task from spec `$ARGUMENTS`.

Steps:
1. Parse the arguments: the spec number, plus an optional task ID. Read the spec's `spec.md`, `plan.md`, `tasks.md`
   and `.claude/specs/constitution.md`.
2. Pick the given task, or the first unchecked `- [ ]` task. Check that all earlier non-`[P]` tasks are done.
   If one is not, tell the user and stop.
3. If the spec status is `Approved`, change it to `In Progress` (both in the spec and in the README table).
4. Implement **only that task**, following `plan.md` exactly. If the plan is wrong or incomplete, stop,
   propose a spec or plan amendment (with a Changelog entry), and ask the user before continuing.
5. Run the task's **Verify** step and show the real output. If it fails, fix the problem or report it honestly.
   Never tick a task that failed.
6. Tick the checkbox in `tasks.md`. Suggest a commit message that starts with the task ID, for example
   `T-002-03: add project upload endpoint`.
7. If every task is ticked, run the plan's Verification section. If it passes, set the status to `Done`.
