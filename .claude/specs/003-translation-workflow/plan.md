# Plan 003: Translation Workflow

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
- **Pipeline (pure)**: `pipeline/translate.py` defines a `Translator` protocol and `GeminiTranslator`.
  `translate_page(items: list[(id, text)], src, tgt, glossary) -> dict[id, str]` sends one request per page using
  Gemini structured output (`response_mime_type="application/json"` plus a response schema of `{id, translation}[]`).
  Missing IDs are retried singly. Retry and backoff reuse the tenacity policy from 001.
- **Services**: `services/translation.py` collects bubbles, applies the skip/overwrite rules, calls the pipeline per page
  inside a `translate` job (002 runner), and writes results with status `machine`.
- **CSV**: `services/csv_io.py` handles export (with a BOM, using the `csv` module) and import (detecting the format by header:
  the new format has `bubble_id`; the legacy format has `original,translated`). Legacy import uses `pipeline/matching.py` (001) against
  each bubble's `ocr_text`. The preview result is cached server-side under an `import_token` (in memory, 30 min TTL)
  so the apply step uses exactly the previewed matches.
- **Render policy**: `processing.render` (002) filters bubbles. Under `keep_original`, untranslated bubbles are excluded
  both from cleaning (the clean image is composited per bubble from the original) and from typesetting.

## 2. File layout
```
backend/app/pipeline/translate.py      # Translator protocol, GeminiTranslator, prompt builder, response parser
backend/app/services/translation.py    # MT job unit, status rules, stats
backend/app/services/csv_io.py         # export / import (new + legacy), import_token cache
backend/app/models/glossary.py         # GlossaryEntry table
backend/app/schemas/translation.py     # MT request, import preview/apply, stats, glossary I/O
backend/app/api/routes/translation.py  # endpoints below
backend/app/services/processing.py     # (modify) render policy (FR-003-07)
backend/tests/{pipeline/test_translate.py, api/test_translation.py, api/test_csv_io.py}
```

## 3. Data model changes
- `Project`: add `untranslated_policy: keep_original|blank = keep_original`. `source_lang` and `target_lang` already exist.
- `GlossaryEntry(id, project_id→, source, target, note?)`
- The `Bubble.translation_status` enum already exists from 002. The status rules live in `services/bubbles.py::apply_translation_edit`.

## 4. API contract
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/projects/{pid}/jobs` | `{kind:"translate", page_ids?, bubble_ids?, options:{overwrite?:bool}}` | `JobOut` 202 |
| GET | `/projects/{pid}/translation/stats` | n/a | `{project:{…counts}, pages:{page_id:{…counts}}}` |
| POST | `/pages/{page_id}/approve` | n/a | `PageDetail` (all translated bubbles → approved) |
| GET | `/projects/{pid}/translations.csv` | n/a | `text/csv` attachment |
| POST | `/projects/{pid}/translations/import` | multipart `file` | new format: `{applied, unchanged, problems[]}`; legacy: `{import_token, matches[{bubble_id, ocr_text, row_original, translated, score}], unmatched_bubbles[]}` |
| POST | `/projects/{pid}/translations/import/{token}/apply` | `{bubble_ids[]}` | `{applied}` |
| GET/PUT | `/projects/{pid}/glossary` | `GlossaryEntryIn[]` (PUT replaces) | `GlossaryEntryOut[]` |
| PATCH | `/projects/{pid}` | add `untranslated_policy` | `ProjectDetail` |

**MT prompt outline:** system: "You are a professional comic translator…keep it short enough to fit speech
bubbles…preserve tone, SFX style…apply the glossary strictly." User: JSON `{source_lang, target_lang, glossary[], bubbles:[{id, text}]}`.

## 5. Reuse
| Existing | New use |
|---|---|
| `pipeline/matching.py` (001, from `translation_matching.py`) | Legacy CSV import matching only |
| `pipeline/ocr.py` client setup and retry policy | Shared Gemini client factory in `pipeline/gemini.py` (extracted here) |
| `JobRunner` (002) | `translate` job kind |

## 6. Dependencies
None new.

## 7. Constitution gates
- [x] I: Coverage table in tasks.md
- [x] II: **Core of this spec**: ID-keyed CSV and render without OCR. Matching is limited to the legacy import path
- [x] III: `translate.py` is pure and takes the client as a parameter
- [x] IV: Gemini config comes from Settings
- [x] V: Schemas for preview/apply/stats; error codes `import_invalid`, `import_token_expired`, `mt_not_configured`
- [x] VI: MT is always mocked in tests
- [x] VII: In-memory token cache (single process)
- [x] VIII: CSV size limit (5 MB) and row limit
- [x] IX: The `blank` policy reproduces the legacy output; legacy CSVs are still importable
- [x] X: No new dependencies

## 8. Complexity / deviations
The import-token cache is in-memory, so it is lost on restart. This is acceptable: the user simply re-uploads for a new preview.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| The LLM returns invalid JSON or drops IDs | Schema-constrained output, a strict parser, and per-bubble retry (FR-003-09) |
| Translations too long for bubbles | Prompt asks for brevity; 005 auto-fit; the user can edit |
| Excel mangles UTF-8 | BOM on export; import accepts files with or without a BOM, plus cp1252/latin-1 fallback (reused from legacy) |

## 10. Verification
```bash
cd backend && pytest -q tests/pipeline/test_translate.py tests/api/test_translation.py tests/api/test_csv_io.py
```
Manual: create a project → `translate` job → export CSV → edit 2 rows in a spreadsheet → import → confirm 2 updates → render → bubbles without a translation keep the original text.
