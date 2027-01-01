# Spec 005: Typesetting & Export

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-12-13 |
| Depends on | 002 (003 for the untranslated policy) |
| Resolves defects | D-01, D-09, D-16 |

## 1. Summary
Give users control over how translated text looks, and how finished pages leave the app. Fonts come from a reliable
registry, including a bundled comic lettering font. The original lettering style is inferred and preserved by default;
styles can be set per project and overridden per bubble. Pages can be previewed one at a time and exported as ZIP,
CBZ or PDF without changing their dimensions (PNG lossless by default).

## 2. User stories
- **US-1**: As a translator, I want to choose a font, size, color and outline for each bubble, so that text reads well on dark or colored bubbles.
- **US-2**: As a translator, I want a project-wide default style, so that I don't style 200 bubbles one by one.
- **US-3**: As a translator, I want to see where text overflows its bubble, so that I can shorten it or resize the box.
- **US-4**: As a reader-publisher, I want to download a CBZ or PDF, so that I can read the result in a comic reader.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-005-01 | A font registry MUST discover every TTF/OTF in the fonts directory, read the family and style from the font file's metadata, and expose each font with a unique stable ID. All shipped fonts (including Tahoma Bold) MUST be selectable. | P1 |
| FR-005-02 | A text style MUST include: font, size mode (auto with min/max, or fixed), fill color, stroke color and width, alignment (left/center/right), line spacing, and an uppercase transform. A project holds a default style. A bubble MAY override any subset of fields. The effective style is the default merged with the override. | P1 |
| FR-005-03 | Users MUST be able to render a single page synchronously for preview (returning the rendered image) in addition to the batch `render` job. | P1 |
| FR-005-04 | Export MUST render any page whose rendered image is missing or stale before packaging it, applying the project's untranslated policy, so that the export never contains erased-but-empty bubbles under `keep_original`. | P1 |
| FR-005-05 | Export formats MUST include ZIP (images), CBZ (images plus `ComicInfo.xml` with title, page count and language) and PDF (one page per image, original aspect). Page order follows the project order. File names keep the original base name. | P1 |
| FR-005-06 | Export options MUST include the image format (PNG, JPEG with quality, WebP) and whether to include the translations CSV (spec 003 format) in ZIP and CBZ. | P2 |
| FR-005-07 | Export MUST run as a background job. When it completes, the archive is downloadable through a URL until the project expires. | P1 |
| FR-005-08 | When text cannot fit its bubble at the minimum size, rendering MUST still draw it (wrapped, at the minimum size) and MUST flag the bubble `overflow: true` so the UI can warn. | P2 |
| FR-005-09 | Users MAY upload a custom TTF/OTF font for a project. It is validated by parsing and stored with the project. | P3 |
| FR-005-10 | Rendering MUST infer and preserve the source lettering style by default (“match original style”): uppercase transform, alignment, ink colour, approximate cap height/font-size range, line spacing and weight/slant, stored as the bubble's source style. The inferred starting size MUST NOT grow above the source's apparent size unless the user overrides it; fitting may only shrink from there. | P1 |
| FR-005-11 | The app MUST ship at least one OFL-licensed comic lettering font (with its licence file) in the registry. When match-original style is on, comic text uses this font by default unless the user chooses another font. | P1 |
| FR-005-12 | Page export and the single-page PNG download MUST keep original page dimensions. PNG (lossless) is the default. JPEG/WebP are allowed only when explicitly selected, with a warning that lossy re-encoding changes pixels outside text regions. No export step may call an image-generation model. | P1 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-005-01 | A single-page preview render takes ≤ 3 s for a page with 30 bubbles when the clean image already exists. |
| NFR-005-02 | Export of 50 PNG pages completes in ≤ 2 min, excluding pages that still need rendering. |
| NFR-005-03 | The default style reproduces the legacy look (centered black text, auto-size 50→8, the legacy default font) when match-original inference is disabled. |
| NFR-005-04 | For PNG masters/export, decoded pixels outside the union of bubble text-safe boxes MUST equal the original; page dimensions MUST be unchanged. |

## 5. Acceptance criteria
- **AC-005-01** (FR-005-01, FR-005-11): **Given** the shipped `fonts/` folder, **When** `GET /api/fonts` is called, **Then** 7 fonts are returned with distinct IDs, including "Tahoma Bold" and the bundled comic lettering font.
- **AC-005-02** (FR-005-02): **Given** a project default of black Tahoma and a bubble override `{color:"#FFFFFF", stroke_width:2}`, **When** the page renders, **Then** that bubble is white with a stroke and the others are black.
- **AC-005-03** (FR-005-03): **Given** a cleaned page, **When** the preview endpoint is called, **Then** a PNG is returned within NFR-005-01, and the page's stored rendered image is updated and marked not stale.
- **AC-005-04** (FR-005-04, FR-005-07): **Given** 3 pages, one never rendered and one stale, **When** a ZIP export runs, **Then** the job renders 2 pages, packages 3, and the download contains 3 images in order.
- **AC-005-05** (FR-005-05): **Given** an export to CBZ, **When** it is opened as a ZIP, **Then** it contains the images plus a valid `ComicInfo.xml` with `<PageCount>3</PageCount>`. A PDF export has 3 pages.
- **AC-005-06** (FR-005-06): **Given** JPEG at quality 85 with "include CSV" on, **When** a ZIP export runs, **Then** the archive holds `.jpg` images and `translations.csv`.
- **AC-005-07** (FR-005-08): **Given** a long translation in a tiny bubble, **When** the page is rendered, **Then** the bubble has `overflow: true` and the text is drawn at the minimum size.
- **AC-005-08** (FR-005-09): **Given** a non-font file renamed to `.ttf`, **When** it is uploaded, **Then** the upload is rejected with `font_invalid`.
- **AC-005-09** (FR-005-10, FR-005-11): **Given** a sample-style uppercase caption in a small white box, **When** its source style is inferred and the English text is rendered, **Then** the style is uppercase, centred, black, comic-font, and the starting size is within ±2 px of the source apparent size instead of starting at 50.
- **AC-005-10** (FR-005-08, FR-005-10): **Given** an overflowing English translation in a tiny balloon, **When** rendered, **Then** `overflow` is true, the text is drawn at the minimum size, and no ink pixel lies outside the text-safe box.
- **AC-005-11** (FR-005-12, NFR-005-04): **Given** the supplied sample-like page, **When** a PNG export runs, **Then** every page has the original width and height and decoded pixels outside the four text-safe boxes — logo, borders, tail and artwork — are identical to the original.
- **AC-005-12** (FR-005-11): **Given** the bundled comic font and its licence file, **When** the font registry scans `fonts/`, **Then** the font appears once with a stable ID and is selected for match-original comic regions.

## 6. Out of scope
- Curved or rotated text, and SFX redrawing.
- Vertical CJK typesetting.
- Advanced inpainting (LaMa or other AI inpainting). A possible future spec.

## 7. Open questions
- [ ] Which font should be the legacy default: "Tahoma Regular" or the bold `TAHOMAB0`? The legacy dict's last key won, so `Tahoma Regular font.ttf` was the effective default. *Default: Tahoma Regular.*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2027-01-01 | Added style inference (FR-005-10), bundled comic font (FR-005-11), fidelity-preserving export (FR-005-12), NFR-005-04 and AC-005-09…12; font count updated to 7 |
