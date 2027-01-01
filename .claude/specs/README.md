# Specs Index: Comic Lens AI

This folder is the single source of truth for *what* the system does and *how* we will build it.
Start with [`constitution.md`](constitution.md), then the [baseline](000-baseline/spec.md).

## Status

| ID | Feature | Spec | Plan | Tasks | Status | Depends on |
|---|---|---|---|---|---|---|
| 000 | [Baseline (as-is analysis)](000-baseline/spec.md) | ✅ | n/a | n/a | Done | n/a |
| 001 | [Core pipeline refactor](001-core-pipeline/spec.md) | ✅ | ✅ | ✅ | In Progress | 000 |
| 002 | [Backend API](002-backend-api/spec.md) | ✅ | ✅ | ✅ | Draft | 001 |
| 003 | [Translation workflow](003-translation-workflow/spec.md) | ✅ | ✅ | ✅ | Draft | 002 |
| 004 | [Frontend app](004-frontend-app/spec.md) | ✅ | ✅ | ✅ | Draft | 002 (003, 005 for later screens) |
| 005 | [Typesetting & export](005-typesetting-export/spec.md) | ✅ | ✅ | ✅ | Draft | 002 |
| 006 | [Deployment](006-deployment/spec.md) | ✅ | ✅ | ✅ | Draft | 002, 004 |

**Status lifecycle:** `Draft` → `Approved` (human sign-off) → `In Progress` → `Done` (Verification section passes).

### Recommended build order
```
001 core pipeline ─▶ 002 backend API ─┬─▶ 003 translation ─┐
                                      ├─▶ 005 typesetting ─┼─▶ 004 frontend (screens land incrementally)
                                      └─▶ 006 deployment skeleton (early), finalized last
```
Ship the 006 skeleton (Dockerfile + `/api/health`) right after 002 so the HF Space stays deployable throughout.

## Non-destructive localization (Constitution XI)

The product edits text; it never regenerates a page. The cross-cutting requirements added on 2027-01-01 are:

| Invariant | Requirements |
|---|---|
| Text regions have an inner text-safe area that excludes outlines, borders and balloon tails | FR-001-13, FR-002-17 |
| No image-generation model; output page keeps the original width and height | FR-001-14, FR-002-16, FR-002-18, FR-005-12 |
| Only pixels inside text-safe areas may change; artwork, logos, borders and tails stay identical | FR-001-07, FR-001-15, FR-005-12 (NFR-001-05, NFR-005-04) |
| Text is clipped to the safe area; source lettering style is matched by default | FR-001-16, FR-005-08, FR-005-10, FR-005-11 |
| Untranslated or failed bubbles keep their original pixels under `keep_original` | FR-003-07, FR-003-13 |
| One-click path from upload to English (default) rendered page | FR-003-12, FR-003-13, FR-004-08, FR-004-16 |

The supplied reference page has three caption boxes, one oval speech balloon with a tail and a logo that must not be
edited. It is kept locally in gitignored `samples/local/`; CI uses a synthetic equivalent so third-party art is not
committed. The reference applies to AC-001-10…13, AC-003-11/12, AC-004-10/11 and AC-005-09…12.

## The SDD loop

```
/sdd-specify  →  spec.md   (what & why; reviewed and Approved by a human)
/sdd-plan     →  plan.md   (how; must pass constitution gates)
/sdd-tasks    →  tasks.md  (ordered, FR-traceable, verifiable)
/sdd-implement→  code + tests, ticking tasks one at a time
```

## ID conventions

| Prefix | Meaning | Example |
|---|---|---|
| `D-NN` | Defect in the legacy code (000-baseline) | `D-04` |
| `FR-NNN-NN` | Functional requirement | `FR-002-05` |
| `NFR-NNN-NN` | Non-functional requirement | `NFR-001-02` |
| `AC-NNN-NN` | Acceptance criterion (Given/When/Then) | `AC-003-01` |
| `T-NNN-NN` | Task | `T-004-12` |
| `[P]` | Task can run in parallel with adjacent `[P]` tasks | |

Requirement keywords follow RFC 2119 (**MUST**, **SHOULD**, **MAY**).

## Constitution XI amendments (2027-01-01)

Constitution version 1.1.0 adds Article XI. It applies to every plan's gates:

- 001: regions/safe boxes, canvas lock, mask-limited cleaning, clipped rendering.
- 002: untouched original bytes, dimension checks, bubble fidelity metadata, `canvas_mismatch`.
- 003: English target default, source auto-detect, `localize` job, `keep_original` on failure.
- 004: primary Localize action, result dimension check, PNG download, original comparison.
- 005: source-style inference, bundled OFL comic font, lossless PNG default export.
- 006: live fidelity walkthrough on the sample page.

## Defect → requirement traceability

| Defect | Resolved by |
|---|---|
| D-01 duplicate font key | FR-005-01 |
| D-02 `st.secrets` coupling | FR-001-01, FR-001-02 |
| D-03 models reloaded per call | FR-001-03 |
| D-04 re-OCR in step 2 | FR-003-01, FR-002-04 |
| D-05 hard-coded score threshold | FR-001-09 |
| D-06 shared dict mutation | FR-001-09 |
| D-07 retired Gemini model | FR-001-05 |
| D-08 zip-slip | FR-002-03 |
| D-09 unmatched bubbles left blank | FR-003-07, FR-005-04 |
| D-10 unreadable images crash | FR-001-04, FR-002-03 |
| D-11 CSV lacks page/bubble linkage | FR-003-04 |
| D-12 text-fit bugs | FR-001-08 |
| D-13 no progress feedback | FR-002-07, FR-004-07 |
| D-14 duplicated `preprocess_text` | FR-001-09 |
| D-15 implicit sklearn dependency | FR-001-10 |
| D-16 fixed black text, no styling | FR-005-02 |

## Folder layout
```
specs/
  README.md            ← you are here
  constitution.md
  _templates/          ← spec / plan / tasks templates used by the /sdd-* commands
  000-baseline/
  NNN-feature-name/{spec.md, plan.md, tasks.md}
```
