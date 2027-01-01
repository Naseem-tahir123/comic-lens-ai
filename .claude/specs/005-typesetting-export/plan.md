# Plan 005: Typesetting & Export

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
- **Font registry** (`services/fonts.py`): on startup, scan `settings.fonts_dir` (plus per-project font folders). Read
  name-table IDs 1/2 (family/subfamily) with `fontTools`. The font ID is a slug of `family-subfamily`, made unique if it collides.
  This replaces the hard-coded `font_mapping` dict (fixing D-01). Ship `fonts/ComicNeue-Bold.ttf` (SIL OFL 1.1) with
  `fonts/LICENSE-ComicNeue.txt`, so the registry discovers 7 fonts including Tahoma Bold and the comic font.
- **Source-style inference** (`pipeline/style.py`, pure): analyse the original region's text pixels and OCR text to
  derive `SourceStyle` — uppercase flag, alignment, ink colour, approximate cap height → starting font size, line
  spacing, weight/slant class. Map comic regions to the bundled comic font unless the user selects another. Cap the
  auto-fit maximum at the inferred source size (shrink only by default). Persist as `Bubble.source_style_json` (002) when
  OCR/cleaning runs.
- **Style precedence**: `project default` → `source style` (only when effective `match_original` is true) → bubble
  override. `match_original` defaults to true for detected text and false for manual bubbles with no source style.
  When disabled, the legacy default style applies (NFR-005-03).
- **Style model**: a Pydantic `TextStyleIn` where every field is optional (`StylePatch`) for bubble overrides, and a complete
  `TextStyle` for the project default. `effective_style = default.model_copy(update=override.model_dump(exclude_none=True))`.
  This maps onto the 001 `pipeline.types.TextStyle` (fonts resolved to paths by the registry) and adds `uppercase` and
  `match_original`.
- **Typesetting** (`pipeline/typeset.py` from 001): extend it with stroke (`draw.text(..., stroke_width, stroke_fill)`),
  alignment, line spacing, uppercase, and fixed size. Rendering uses `render_page()` and the bubble's `text_safe_box`
  from 001; draw on an overlay clipped/limited to that box so ink never crosses outlines, borders or tails. `fit_text`
  returns `overflow: bool`, persisted on `Bubble.overflow`; overflow does not disable clipping.
- **Preview**: `POST /pages/{id}/render` runs the render unit inline in `asyncio.to_thread`. A per-page lock prevents a
  concurrent job from rendering the same page at the same time. The response stays PNG at the original dimensions.
- **Export**: the `export` job kind. Step 1 renders the pages that need it (reusing the render unit). Step 2 packages the archive into
  `{DATA_DIR}/projects/{pid}/exports/{job_id}.{zip|cbz|pdf}`. ZIP and CBZ use `zipfile` (stored, not deflated, for images).
  PDF uses Pillow's multi-page `save(..., save_all=True)` so no new dependency is needed. `ComicInfo.xml` is generated with `xml.etree`.
  PNG is the default for every format. Before packaging, assert each page image has the original dimensions and the
  renderer reported no out-of-safe-box edits. When JPEG/WebP is selected, the job result includes a lossy warning because
  re-encoding changes pixels across the whole page; single-page downloads use the PNG `rendered` variant.

## 2. File layout
```
backend/app/services/fonts.py           # FontRegistry (scan, get, resolve path, validate upload; bundled comic font)
backend/app/services/export.py          # export job unit, packagers (zip, cbz, pdf), ComicInfo, dimension guards
backend/app/services/processing.py      # (modify) render uses source/effective style + overflow; per-page lock
backend/app/pipeline/style.py           # pure source-style inference
backend/app/pipeline/typeset.py         # (modify) stroke, align, spacing, uppercase, fixed size, overflow, safe-box clipping
backend/app/schemas/style.py            # TextStyle, StylePatch, SourceStyle
backend/app/schemas/export.py           # ExportOptions, ExportOut (includes lossy warning)
backend/app/api/routes/fonts.py         # (replace the 002 temporary version) + POST project font upload
backend/app/api/routes/export.py        # start export (job), download
backend/app/api/routes/pages.py         # (modify) POST /pages/{id}/render
fonts/ComicNeue-Bold.ttf, fonts/LICENSE-ComicNeue.txt   # bundled OFL comic lettering font
backend/tests/{pipeline/test_style_infer.py, pipeline/test_typeset_style.py, api/test_fonts.py, api/test_export.py}
```

For the bootstrapping phase the new font can be added with its licence text; no network download at runtime.

## 3. Data model changes
- `Project.default_style_json` (a full TextStyle; the default equals the legacy look and includes `match_original`).
- `Bubble.style_json` (StylePatch, which already exists in 002), `Bubble.source_style_json` (SourceStyle inferred from the
  original lettering), `Bubble.overflow: bool = False`.
- `ProjectFont(id, project_id→, family, style, filename)`.
- `Job.kind` gains `export`. `Job.result_json` = `{download_path, size_bytes, format, warnings[]}`; `warnings[]` carries
  the lossy re-encoding notice for JPEG/WebP.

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
When `image_format != png`, `ExportOut.warnings` contains a lossy notice. `POST /pages/{page_id}/render` always returns PNG.

**Inference outline:** sample pixels inside `text_safe_box`, exclude background fill, estimate ink colour and cap height
from the text mask; uppercase = OCR text has cased letters and the lettering is almost all upper; alignment from line
ink extents; line spacing from baseline/glyph-band distance; weight/slant from stroke thickness and shear if measurable
with a conservative default. The resulting `SourceStyle` never sets a size larger than the measured line box.

## 5. Reuse
| Existing | New location |
|---|---|
| `app.py:19-26` `font_mapping` (buggy) | replaced by `FontRegistry` |
| `app.py:170-177` result ZIP writer | `services/export.py::package_zip` (keeps original names, no `_processed` suffix by default) |
| `image_processing.py:100-109` draw loop | `pipeline/typeset.py::typeset_page` (extended) |
| `services/csv_io.export` (003) | `include_csv` option |
| 001 `TextRegion.text_box`, `render_page`, `assert_same_canvas` | Source-style sampling area, clipped drawing and export dimension guard |
| 002 `Bubble.source_style_json`, `kind` | Persisted inference result; `kind=speech/caption` selects the comic font default |

## 6. Dependencies
| Package | Why |
|---|---|
| fonttools | Read font names reliably; validate uploads (it is already a transitive dependency of matplotlib) |
| none (asset) | Comic Neue Bold TTF + OFL licence text are committed under `fonts/`; no runtime download |

## 7. Constitution gates
- [x] I: Coverage table
- [x] II: Styles attach to bubble IDs
- [x] III: Typeset stays pure and receives resolved font paths
- [x] IV: n/a
- [x] V: Style and export schemas; codes `font_invalid`, `export_not_ready`, `render_busy`
- [x] VI: Pixel-level tests (stroke and color sampling), archive content tests
- [x] VII: Exports live in `DATA_DIR` and expire with the project TTL
- [x] VIII: Font uploads parsed by fontTools, with a size limit (10 MB); export paths built from IDs
- [x] IX: The default style matches the legacy output when inference is disabled (NFR-005-03)
- [x] X: One small dependency; PDF through Pillow; bundled font is an asset, not a package
- [x] XI: Style inference works on the safe box; clipped drawing and dimension guards enforce the original canvas; PNG is the lossless default and no image-generation model is called

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Pillow PDF output for large chapters is memory-heavy | Stream pages; convert to RGB; downscale only if > 40 MP (logged) |
| A preview render races with a running render job | Per-page lock; return 409 `render_busy` |
| Style inference guesses a font size that is too large | Cap the starting size at the measured source line height; never grow by default; ±2 px tolerance in AC-005-09 |
| A bundled font is missing its licence | Commit the OFL text beside the TTF and assert its presence in the font test |
| Lossy export quietly changes the rest of the page | PNG is the default; JPEG/WebP requires explicit selection and returns a warning in `ExportOut` |

## 10. Verification
```bash
cd backend && pytest -q tests/pipeline/test_style_infer.py tests/pipeline/test_typeset_style.py tests/api/test_fonts.py tests/api/test_export.py
```
Manual: style a bubble white with a stroke on a dark panel → preview → export CBZ → open it in a comic reader (for example, YACReader).
Sample: infer the caption style (uppercase, centred, black, comic font, size near source), render English, export PNG at
the original dimensions, and diff decoded pixels outside the four text-safe boxes (must be zero).
