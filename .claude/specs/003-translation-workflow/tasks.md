# Tasks 003: Translation Workflow

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

## Phase 1: Setup
- [ ] **T-003-01**: Extract a shared Gemini client factory (`pipeline/gemini.py`) used by OCR and MT; add `Project.untranslated_policy` and the `GlossaryEntry` table
  - FRs: FR-003-07, FR-003-08 · Verify: the 001/002 tests still pass; migration on a fresh DB works

## Phase 2: Tests first
- [ ] **T-003-02** [P]: `test_translate.py`: prompt includes the glossary, one request per page, JSON parse, missing-ID retry, fallback
  - FRs: FR-003-03, FR-003-08, FR-003-09 · Verify: red
- [ ] **T-003-03** [P]: `test_csv_io.py`: export columns and order, BOM, round-trip with no changes, edits apply, problems reported, legacy preview/apply
  - FRs: FR-003-04, FR-003-05, FR-003-06 · Verify: red
- [ ] **T-003-04** [P]: `test_translation.py` (API): status transitions, skip edited/approved, overwrite, stats, approve page, render uses stored text without Gemini, `keep_original` pixel equality
  - FRs: FR-003-01, FR-003-02, FR-003-07, FR-003-10, FR-003-11 · Verify: red
- [ ] **T-003-13** [P]: Tests for language defaults/auto-detection and the `localize` job (mocked OCR/MT), including the four-region sample replica, same-dimension render, failed-bubble pixel equality and `completed_with_errors`
  - FRs: FR-003-12, FR-003-13 · Files: `tests/api/test_localize.py` · Verify: red

## Phase 3: Core implementation
- [ ] **T-003-05**: `pipeline/translate.py` (Translator protocol, GeminiTranslator with structured output)
  - FRs: FR-003-03, FR-003-08, FR-003-09 · Verify: T-003-02 passes
- [ ] **T-003-06**: Status rules in `services/bubbles.py` plus `POST /pages/{id}/approve` and the stats endpoint
  - FRs: FR-003-02, FR-003-10 · Verify: AC-003-09
- [ ] **T-003-07**: `services/translation.py` plus the `translate` job kind in the runner
  - FRs: FR-003-03, FR-003-11 · Verify: AC-003-02, AC-003-03
- [ ] **T-003-14**: Language defaults: target `en` when unset; auto-detect source from the MT structured response and persist it
  - FRs: FR-003-12 · Verify: AC-003-10
- [ ] **T-003-15**: Implement the `localize` job handler using the 002 page units (detect → OCR → MT → clean → render), per-bubble failures + `keep_original`
  - FRs: FR-003-13 · Verify: AC-003-11, AC-003-12; T-003-13 passes
- [ ] **T-003-08**: `services/csv_io.py` export and new-format import, with routes
  - FRs: FR-003-04, FR-003-05 · Verify: AC-003-04, AC-003-05
- [ ] **T-003-09**: Legacy import preview, the import-token cache, and the apply route
  - FRs: FR-003-06 · Verify: AC-003-06
- [ ] **T-003-10**: Render policy in `processing.render`: no OCR at render; `keep_original` per-bubble compositing
  - FRs: FR-003-01, FR-003-07 · Verify: AC-003-01, AC-003-07
- [ ] **T-003-11** [P]: Glossary GET/PUT routes
  - FRs: FR-003-08 · Verify: AC-003-08

## Phase 4: Integration & polish
- [ ] **T-003-12**: Re-export OpenAPI; manual end-to-end run with a real Gemini key on the sample page (target unset → English, localize → rendered PNG, same dimensions); record MT timing for NFR-003-01
  - FRs: all · Verify: plan.md §10 passes

## Coverage check
| FR | Tasks |
|---|---|
| FR-003-01 | T-003-04, T-003-10 |
| FR-003-02 | T-003-04, T-003-06 |
| FR-003-03 | T-003-02, T-003-05, T-003-07 |
| FR-003-04 | T-003-03, T-003-08 |
| FR-003-05 | T-003-03, T-003-08 |
| FR-003-06 | T-003-03, T-003-09 |
| FR-003-07 | T-003-01, T-003-04, T-003-10 |
| FR-003-08 | T-003-01, T-003-02, T-003-05, T-003-11 |
| FR-003-09 | T-003-02, T-003-05 |
| FR-003-10 | T-003-04, T-003-06 |
| FR-003-11 | T-003-04, T-003-07 |
| FR-003-12 | T-003-13, T-003-14 |
| FR-003-13 | T-003-13, T-003-15 |
