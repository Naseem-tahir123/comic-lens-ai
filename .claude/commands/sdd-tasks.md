---
description: Break plan.md into ordered, FR-traceable tasks (tasks.md)
argument-hint: <spec number, e.g. 002>
---

Generate `tasks.md` for spec `$ARGUMENTS`.

Steps:
1. Read `.claude/specs/$ARGUMENTS-*/spec.md` and `plan.md`. If `plan.md` is missing, stop and suggest `/sdd-plan $ARGUMENTS`.
2. Write `.claude/specs/$ARGUMENTS-*/tasks.md` from `.claude/specs/_templates/tasks-template.md`:
   - Phases: Setup → Tests first → Core implementation → Integration & polish.
   - Each task is roughly 30–90 minutes of work and has: an ID `T-NNN-xx`, the FRs it covers, the files it touches,
     and a concrete **Verify** step (a command or an observable result).
   - Mark tasks that are independent of each other with `[P]`.
   - Order tasks so each one leaves the repo in a working, testable state.
3. Fill in the Coverage check table. **Every FR must appear in at least one task.** List any gaps.
4. Report the number of tasks and any coverage gaps to the user.
