---
description: Produce plan.md for an approved spec, checking constitution gates
argument-hint: <spec number, e.g. 002>
---

Create or update the implementation plan for spec `$ARGUMENTS`.

Steps:
1. Locate `.claude/specs/$ARGUMENTS-*/spec.md`. If its status is not `Approved`, stop and tell the user. If it
   has unresolved P1 `[NEEDS CLARIFICATION]` items, ask about them first.
2. Read `.claude/specs/constitution.md`, the specs this one depends on (including their `plan.md`), and the
   relevant existing source files, so the plan reuses existing code instead of reinventing it.
3. Write `.claude/specs/$ARGUMENTS-*/plan.md` from `.claude/specs/_templates/plan-template.md`:
   - Concrete file layout, data models, contracts (signatures, endpoints, props).
   - A reuse table that maps existing functions to their new locations.
   - Every new dependency, with a justification.
   - The **Constitution gates** checklist, filled in honestly. Justify any failure under "Complexity / deviations".
   - A Verification section with exact commands.
4. Make sure every FR in the spec is addressed somewhere in the plan.
5. Update the README status table and summarize the design and any failed gates for the user.
