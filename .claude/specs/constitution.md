# Constitution: Comic Lens AI

> These principles override convenience. Every `plan.md` contains a **Constitution Gates** checklist that
> evaluates each article below. A plan with a failing gate cannot be Approved unless the deviation is
> justified in its "Complexity / Deviations" section.

**Version:** 1.1.0 · **Ratified:** 2026-12-13 · **Amended:** 2027-01-01

---

## Article I: Spec Before Code
1. No production code is written without an **Approved** `spec.md` and `plan.md`.
2. Specs describe *what* and *why*. Plans describe *how*. Tasks describe *in what order*.
3. Every task traces to at least one FR. Every FR traces to at least one task and one acceptance criterion.
4. When reality contradicts the spec, the spec is updated first (with a Changelog entry), then the code.

## Article II: Stable Identity for Every Bubble
1. Every detected text region is persisted as a `Bubble` with a stable ID (ULID) bound to its page and bbox.
2. Translations, styles and edits attach to the bubble ID. **Re-running OCR to rediscover which text
   belongs where is forbidden on the main path.** Semantic matching exists only for importing legacy CSVs.

## Article III: Framework-Agnostic Pipeline
1. `backend/app/pipeline/` contains pure, synchronous, typed functions (numpy/PIL in, data out).
2. The pipeline must not import `streamlit`, `fastapi`, `sqlmodel`, or read env vars or secrets directly.
   Configuration is passed in as arguments or as a settings object.
3. Heavy models (YOLO, keras-ocr, sentence-transformers) are **loaded once** through lazy singletons
   and reused across requests.

## Article IV: Configuration and Secrets
1. All configuration comes from environment variables through a single `pydantic-settings` `Settings` class.
2. Secrets (`GEMINI_API_KEY`) are never committed, logged, or returned by any API.
3. Model IDs (e.g. the Gemini model name) are configuration, not constants.

## Article V: Typed Contracts
1. Backend: full type hints. Pydantic models define every request and response. OpenAPI is the
   source of truth for the API contract.
2. Frontend: TypeScript `strict: true`. API types are **generated** from OpenAPI, never hand-written.
3. Errors use one envelope: `{ "error": { "code": str, "message": str, "details": object | null } }`.

## Article VI: Tests Ship With Features
1. Each feature's tasks include tests that cover its acceptance criteria.
2. The backend uses pytest. External services (Gemini) are **always mocked** in tests. The ML models may be
   replaced by fakes in unit tests and exercised by a small, marked `slow` integration test.
3. The frontend uses Vitest + Testing Library for logic and components.
4. CI (ruff, pytest, tsc, eslint, vitest, docker build) must pass before merging to `main`.

## Article VII: Platform Constraints (Hugging Face Docker Space)
1. One container serves both the API and the static SPA on **port 7860**.
2. Assume a CPU-only machine (2 vCPU / 16 GB RAM free tier). No GPU-only code paths without a CPU fallback.
3. The disk is **ephemeral** unless HF persistent storage is mounted at `/data`. The app must work either way
   (`DATA_DIR` setting) and clean up expired projects when storage is ephemeral.
4. No external infrastructure (no Redis, Postgres, or Celery). Use SQLite and an in-process job runner.
5. The container runs as a non-root user (HF requirement, uid 1000).

## Article VIII: Security
1. Archive extraction validates every member path (no zip-slip) and enforces limits on member count,
   total uncompressed size, and per-image size.
2. Uploads are type-checked by content (Pillow open), not by extension alone.
3. User-supplied file names are never used directly as filesystem paths. Storage uses IDs.

## Article IX: Parity Before Enhancement
1. The first working version must reproduce the legacy pipeline's output quality (detection → clean →
   typeset) on the same inputs before new capabilities are layered on.
2. Legacy CSV files (`original,translated`) remain importable.

## Article X: Simplicity
1. Prefer the standard library and the already-chosen stack. Every new dependency is justified in its `plan.md`.
2. No speculative abstraction. Build what the current spec requires.

## Article XI: Non-destructive Page Localization
1. The original page is never regenerated or edited by an image-generation model. Generative AI may read text (OCR)
   and produce translated text (MT) only; page pixels come from deterministic image operations and font rendering.
2. Every processed page preserves the original width, height, orientation and aspect ratio. No scaling, cropping,
   padding or perspective change is applied to the full page; only thumbnails may be resized.
3. Text editing is limited to the explicit text-safe regions attached to each bubble. Outside the union of those
   regions, decoded output pixels MUST equal the original for lossless outputs.
4. Balloon outlines and tails, caption borders, logos, SFX (unless explicitly selected by the user) and artwork are
   not editable and MUST survive cleaning and rendering unchanged.
5. A bubble without an applied translation MUST keep its original pixels under `keep_original`; original text is
   never erased without replacement.

---

## Amendments
| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-13 | Initial ratification |
| 1.1.0 | 2027-01-01 | Added Article XI: non-destructive, same-dimension, text-only page localization |
