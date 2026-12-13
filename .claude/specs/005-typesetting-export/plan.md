# Plan 005: Typesetting & Export

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
- **Font registry** (`services/fonts.py`): on startup, scan `settings.fonts_dir` (plus per-project font folders). Read
  name-table IDs 1/2 (family/subfamily) with `fontTools`. The font ID is a slug of `family-subfamily`, made unique if it collides.
  This replaces the hard-coded `font_mapping` dict (fixing D-01).
- **Style model**: a Pydantic `TextStyleIn` where every field is optional (`StylePatch`) for bubble overrides, and a complete
  `TextStyle` for the project default. `effective_style = default.model_copy(update=override.model_dump(exclude_none=True))`.
  This maps onto the 001 `pipeline.types.TextStyle` (fonts resolved to paths by the registry).
- **Typesetting** (`pipeline/typeset.py` from 001): extend it with stroke (`draw.text(..., stroke_width, stroke_fill)`),
  alignment, line spacing, uppercase, and fixed size. `fit_text` returns `overflow: bool`, which is persisted on `Bubble.overflow`.
- **Preview**: `POST /pages/{id}/render` runs the render unit inline in `asyncio.to_thread`. A per-page lock prevents a
  concurrent job from rendering the same page at the same time.
- **Export**: the `export` job kind. Step 1 renders the pages that need it (reusing the render unit). Step 2 packages the archive into
  `{DATA_DIR}/projects/{pid}/exports/{job_id}.{zip|cbz|pdf}`. ZIP and CBZ use `zipfile` (stored, not deflated, for images).
  PDF uses Pillow's multi-page `save(..., save_all=True)` so no new dependency is needed. `ComicInfo.xml` is generated with `xml.etree`.

## 2. File layout
```
backend/app/services/fonts.py           # FontRegistry (scan, get, resolve path, validate upload)
backend/app/services/export.py          # export job unit, packagers (zip, cbz, pdf), ComicInfo
backend/app/services/processing.py      # (modify) render uses effective style + overflow; per-page lock
backend/app/pipeline/typeset.py         # (modify) stroke, align, spacing, uppercase, fixed size, overflow
backend/app/schemas/style.py            # TextStyle, StylePatch
backend/app/schemas/export.py           # ExportOptions, ExportOut
backend/app/api/routes/fonts.py         # (replace the 002 temporary version) + POST project font upload
backend/app/api/routes/export.py        # start export (job), download
backend/app/api/routes/pages.py         # (modify) POST /pages/{id}/render
backend/tests/{pipeline/test_typeset_style.py, api/test_fonts.py, api/test_export.py}
```

## 3. Data model changes
- `Project.default_style_json` (a full TextStyle; the default equals the legacy look).
- `Bubble.style_json` (StylePatch, which already exists in 002) and `Bubble.overflow: bool = False`.
- `ProjectFont(id, project_id→, family, style, filename)`.
- `Job.kind` gains `export`. `Job.result_json` = `{download_path, size_bytes, format}`.

## 4. API contract
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/fonts?project_id=` | n/a | `FontOut[] {id, family, style, display_name, scope: global|project}` |
| POST | `/projects/{pid}/fonts` | multipart `file` | `FontOut` 201 / 422 `font_invalid` |
| GET/PUT | `/projects/{pid}/style` | `TextStyle` | `TextStyle` |
| PATCH | `/bubbles/{bid}` | `style: StylePatch \| null` (from 002) | `BubbleOut` (includes `overflow`, `effective_style`) |
| POST | `/pages/{page_id}/render` | n/a | `image/png` (and updates the stored render) |
| POST | `/projects/{pid}/jobs` | `{kind:"export", options: ExportOptions}` | `JobOut` 202 |
| GET | `/jobs/{jid}/download` | n/a | the file (`Content-Disposition` named `<project>.<ext>`) / 404 `export_not_ready` |

`ExportOptions = {format: zip|cbz|pdf, image_format: png|jpeg|webp = png, jpeg_quality: 1..100 = 90, include_csv: bool = false}`

## 5. Reuse
| Existing | New location |
|---|---|
| `app.py:19-26` `font_mapping` (buggy) | replaced by `FontRegistry` |
| `app.py:170-177` result ZIP writer | `services/export.py::package_zip` (keeps original names, no `_processed` suffix by default) |
| `image_processing.py:100-109` draw loop | `pipeline/typeset.py::typeset_page` (extended) |
| `services/csv_io.export` (003) | `include_csv` option |

## 6. Dependencies
| Package | Why |
|---|---|
| fonttools | Read font names reliably; validate uploads (it is already a transitive dependency of matplotlib) |

## 7. Constitution gates
- [x] I: Coverage table
- [x] II: Styles attach to bubble IDs
- [x] III: Typeset stays pure and receives resolved font paths
- [x] IV: n/a
- [x] V: Style and export schemas; codes `font_invalid`, `export_not_ready`, `render_busy`
- [x] VI: Pixel-level tests (stroke and color sampling), archive content tests
- [x] VII: Exports live in `DATA_DIR` and expire with the project TTL
- [x] VIII: Font uploads parsed by fontTools, with a size limit (10 MB); export paths built from IDs
- [x] IX: The default style matches the legacy output (NFR-005-03)
- [x] X: One small dependency; PDF through Pillow

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Pillow PDF output for large chapters is memory-heavy | Stream pages; convert to RGB; downscale only if > 40 MP (logged) |
| A preview render races with a running render job | Per-page lock; return 409 `render_busy` |

## 10. Verification
```bash
cd backend && pytest -q tests/pipeline/test_typeset_style.py tests/api/test_fonts.py tests/api/test_export.py
```
Manual: style a bubble white with a stroke on a dark panel → preview → export CBZ → open it in a comic reader (for example, YACReader).
