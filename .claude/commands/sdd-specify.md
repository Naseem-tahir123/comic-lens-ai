---
description: Create a new feature spec (spec.md) from the SDD template
argument-hint: <short feature description>
---

You are creating a new feature specification using spec-driven development.

Feature description: $ARGUMENTS

Steps:
1. Read `.claude/specs/constitution.md`, `.claude/specs/README.md`, and `.claude/specs/000-baseline/spec.md`.
2. Find the highest existing `NNN-` folder under `.claude/specs/` and use the next number. Derive a short
   kebab-case name from the description.
3. Copy `.claude/specs/_templates/spec-template.md` to `.claude/specs/NNN-name/spec.md` and fill it in:
   - Describe **what and why only**. No frameworks, file names or code.
   - Number every requirement `FR-NNN-xx`, `NFR-NNN-xx`, `AC-NNN-xx`. Each AC cites the FRs it verifies.
   - Link any baseline defects (`D-NN`) this feature resolves.
   - Mark anything ambiguous as `[NEEDS CLARIFICATION]` under Open questions. Do not guess.
4. Add a row to the status table in `.claude/specs/README.md` with Status = Draft.
5. Report the open questions to the user and ask them to review the spec and approve it before running `/sdd-plan NNN`.

Do not write any application code.
