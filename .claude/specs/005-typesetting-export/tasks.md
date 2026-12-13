# Tasks 005: Typesetting & Export

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

## Phase 1: Setup
- [ ] **T-005-01**: DB changes: `Project.default_style_json`, `Bubble.overflow`, the `ProjectFont` table, `Job.result_json`, the `export` kind; `schemas/style.py` and `schemas/export.py`
  - FRs: FR-005-02, FR-005-07 · Verify: earlier tests still pass; schema tests

## Phase 2: Tests first
- [ ] **T-005-02** [P]: `test_fonts.py`: 6 shipped fonts with unique IDs (Tahoma Bold included); invalid upload rejected
  - FRs: FR-005-01, FR-005-09 · Verify: red
- [ ] **T-005-03** [P]: `test_typeset_style.py`: color/stroke pixel sampling, alignment, fixed size, uppercase, overflow flag, default == legacy
  - FRs: FR-005-02, FR-005-08 · Verify: red
- [ ] **T-005-04** [P]: `test_export.py`: auto-render of stale/missing pages, ZIP/CBZ/PDF contents and order, ComicInfo, JPEG + CSV options, download 404 before done
  - FRs: FR-005-04, FR-005-05, FR-005-06, FR-005-07 · Verify: red

## Phase 3: Core implementation
- [ ] **T-005-05**: `services/fonts.py` FontRegistry; replace the 002 fonts route
  - FRs: FR-005-01 · Verify: AC-005-01
- [ ] **T-005-06**: Extend `pipeline/typeset.py` (stroke, align, spacing, uppercase, fixed size, overflow)
  - FRs: FR-005-02, FR-005-08 · Verify: T-005-03 passes; AC-005-07
- [ ] **T-005-07**: Effective-style merge in render; project style GET/PUT; `effective_style` in BubbleOut
  - FRs: FR-005-02 · Verify: AC-005-02
- [ ] **T-005-08**: `POST /pages/{id}/render` preview with a per-page lock
  - FRs: FR-005-03 · Verify: AC-005-03 with timing
- [ ] **T-005-09**: `services/export.py`: render-if-needed, then the ZIP/CBZ/PDF packagers and ComicInfo; the export job kind and the download route
  - FRs: FR-005-04, FR-005-05, FR-005-06, FR-005-07 · Verify: AC-005-04, AC-005-05, AC-005-06
- [ ] **T-005-10** [P]: Project font upload (fontTools validation, size limit) and registry scope
  - FRs: FR-005-09 · Verify: AC-005-08

## Phase 4: Integration & polish
- [ ] **T-005-11**: Re-export OpenAPI; manual parity check of the default style against legacy output; CBZ checked in a reader
  - FRs: FR-005-02, FR-005-05 · Verify: plan.md §10; NFR-005-03 signed off

## Coverage check
| FR | Tasks |
|---|---|
| FR-005-01 | T-005-02, T-005-05 |
| FR-005-02 | T-005-01, T-005-03, T-005-06, T-005-07, T-005-11 |
| FR-005-03 | T-005-08 |
| FR-005-04 | T-005-04, T-005-09 |
| FR-005-05 | T-005-04, T-005-09, T-005-11 |
| FR-005-06 | T-005-04, T-005-09 |
| FR-005-07 | T-005-01, T-005-04, T-005-09 |
| FR-005-08 | T-005-03, T-005-06 |
| FR-005-09 | T-005-02, T-005-10 |
