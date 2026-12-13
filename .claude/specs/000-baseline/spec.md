# Spec 000: Baseline (As-Is Analysis)

| Field | Value |
|---|---|
| Status | Done (reference document) |
| Analyzed commit | `5989798` (main) |
| Created | 2026-12-13 |

This document records the legacy system exactly as it is, so that later specs can be measured against it.
**Every defect listed here MUST be resolved by an FR in a later spec** (see the traceability table in `../README.md`).

## 1. What the product does
Comic Lens AI is a pipeline for translating comic pages. Users upload pages, the system finds the speech bubbles
and reads their text, the user supplies translations, and the system erases the original text and draws the
translation in its place.

## 2. Current architecture
Deployment: a Hugging Face Space with `sdk: streamlit`, `sdk_version: 1.32.0`, Python 3.10, and `app_file: app.py`.

| File | LOC | Responsibility |
|---|---|---|
| `app.py` | 192 | Streamlit UI: two independent steps, font picker, temp-dir handling, ZIP I/O |
| `text_extraction.py` | 66 | Gemini OCR (`get_gemini_ocr`), OCR cleanup, per-image bubble text extraction |
| `image_processing.py` | 118 | keras-ocr-driven inpainting, text fitting, full page processing |
| `translation_matching.py` | 61 | Loads the CSV, embeds rows with sentence-transformers, cosine best match |
| `model/comic-text-segmenter.pt` | n/a | YOLO (ultralytics) bubble/text detector (Git LFS) |
| `fonts/*.ttf` | n/a | Tahoma (2 files), Times New Roman (4 styles) |

Dependencies (`requirements.txt`, unpinned except where noted): keras-ocr 0.9.3, tensorflow 2.15.1, matplotlib, opencv-python,
numpy, ultralytics, sentence-transformers, google-generativeai, streamlit.

## 3. Current user flow

```
STEP 1: Extract                                   STEP 2: Apply
───────────────                                   ─────────────
upload comic.zip                                  upload comic.zip (again) + translated.csv + pick font
   │                                                 │
extract to tmp                                    extract to tmp
   │                                                 │  for each image:
YOLO load (per request)                           │    YOLO load + keras-ocr pipeline load  (per image!)
   │  for each image:                             │    YOLO detect boxes
   │    YOLO detect boxes                         │    for each box: keras-ocr detect words → mask → cv2.inpaint
   │    for each box: Gemini OCR crop             │    for each box: Gemini OCR crop  (again!)
   │                                              │        → semantic match vs CSV rows (MiniLM cosine)
CSV: original,"" (flat list, no page/box id)      │        → if score > 55: draw translation, else leave blank
   │                                              │    save <name>_processed.<ext>
download CSV → user translates offline            ZIP of processed images → download
```

## 4. Algorithms worth preserving
- **Detection**: `YOLO(model).predict(img)[0].boxes.xyxy`, with boxes clamped to the image bounds (`text_extraction.py:57-63`).
- **OCR prompt**: "Extract text EXACTLY as seen in the image. Preserve spacing, punctuation and case. Do not translate
  or modify." (`text_extraction.py:32`), followed by control-char and whitespace cleanup (`refine_ocr_text`).
- **Cleaning**: within each bubble crop, keras-ocr word boxes are padded by 5 px, filled into a mask, dilated with a
  3×3 kernel, and filled with `cv2.inpaint(..., 15, INPAINT_TELEA)` (`image_processing.py:16-33`).
- **Text fitting**: font size steps down from 50 to 8, words are greedily wrapped to 95% of the box width,
  and the text block is vertically centered. Each line is horizontally centered and drawn in black (`image_processing.py:38-62, 100-109`).
- **Matching**: normalize text (lowercase, strip punctuation, collapse spaces), embed with
  `paraphrase-multilingual-MiniLM-L12-v2`, and pick the best cosine score ≥ threshold (`translation_matching.py`).

## 5. Defect register

| ID | Location | Defect | Impact |
|---|---|---|---|
| D-01 | `app.py:20-21` | `font_mapping` defines the key `"Tahoma Regular"` twice. `TAHOMAB0.TTF` (bold) can never be selected. | A font is silently unavailable |
| D-02 | `app.py:16`, `text_extraction.py:11`, `image_processing.py:12` | `st.secrets` is read at import time in every module | The pipeline cannot run outside Streamlit, cannot be tested, and is coupled to the UI |
| D-03 | `app.py:52`; `image_processing.py:65-66` | YOLO is loaded per request; YOLO **and** the keras-ocr pipeline are loaded **per image** | Very slow (several seconds of model load for each page) and wastes memory |
| D-04 | `image_processing.py:87` | Step 2 re-runs Gemini OCR on every bubble so it can find the translation again | 2× API cost and latency, and OCR drift causes wrong or no matches |
| D-05 | `image_processing.py:92` | A hard-coded `score > 55` overrides the `match_threshold` parameter (0.7 = 70) inconsistently | Confusing behavior; the threshold cannot be configured |
| D-06 | `translation_matching.py:60` | `find_best_match` writes `score` into the shared translation entry dict | Stale scores leak between calls |
| D-07 | `text_extraction.py:29` | Uses `gemini-1.5-flash-002` via the deprecated `google-generativeai` SDK | The model is retired, so OCR fails at runtime |
| D-08 | `app.py:49, 128` | `zipfile.extractall` without path validation or size limits | Zip-slip and zip-bomb exposure |
| D-09 | `image_processing.py:92-96` | A bubble with no match is still inpainted, and an empty string is drawn | Original text is erased and nothing replaces it |
| D-10 | `text_extraction.py:53`, `image_processing.py:69` | `cv2.imread` returns `None` for unreadable or unsupported files, which crashes `cvtColor`. Only jpg/jpeg/png are accepted (no webp) | One bad file aborts that page with an unhelpful error |
| D-11 | `app.py:64-71` | The CSV is a flat list of texts with no page or bubble reference. Duplicate lines are ambiguous | Translations cannot be mapped deterministically |
| D-12 | `image_processing.py:50-55, 61-62` | If the first word is wider than the box, an empty first line is emitted. The fallback returns unwrapped text at min size with the wrong line height | Overflowing or misaligned text |
| D-13 | `app.py:38-80` | Step 1 shows no spinner or progress. Errors on individual images abort the whole run | Users think the app has frozen |
| D-14 | `text_extraction.py:13`, `translation_matching.py:9` | `preprocess_text` is duplicated | Code duplication |
| D-15 | `translation_matching.py:4` | `sklearn` is imported but not declared (it arrives only transitively) | A fragile build |
| D-16 | `image_processing.py:107` | Text is always black; there is no stroke, color, alignment or per-bubble font | Poor results on dark or colored bubbles |

## 6. Other observations
- There is no persistence. Every step starts from scratch, and the user must upload the same ZIP twice.
- There are no tests, no CI, and no type hints. The dependencies are unpinned.
- `apply_median_filter` (`image_processing.py:35`) is defined but never used.
- `processing_log` is built in `process_image` but never shown to the user.
- Output images are named `<name>_processed<ext>`, and folder structure inside the ZIP is flattened.
- The YOLO model is named a "segmenter". It may expose `results.masks`, which could produce tighter clean-up masks
  than keras-ocr word boxes (to be evaluated in 001).
