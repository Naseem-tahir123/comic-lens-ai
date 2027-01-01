# Comic Lens AI — Project Memory

Comic Lens AI detects speech bubbles in comic pages, OCRs them, translates them, and re-typesets the
translated text back onto cleaned pages. It is being rebuilt from a Streamlit Space into a
**FastAPI backend + React (Vite/TS) frontend**, deployed as a single Hugging Face **Docker** Space.

**Fidelity (Constitution XI):** never regenerate a page with an image model; keep the original width/height; edit
only inside text-safe regions (bubble text area, excluding outlines, tails, borders and logos); keep original pixels
outside those regions for lossless outputs. The supplied reference page has 3 captions + 1 tailed balloon + a logo;
local copies live in gitignored `samples/local/`, while CI uses a synthetic replica.

## This project uses Spec-Driven Development (SDD)

All specs live in `.claude/specs/`. **Read before writing any code:**

1. `.claude/specs/constitution.md`: the non-negotiable principles. Every plan must pass its gates.
2. `.claude/specs/README.md`: the spec index, status table, and ID conventions.
3. The spec folder for the feature you are working on (`spec.md` → `plan.md` → `tasks.md`).

### Rules
- **No code without an Approved spec.** If a change is not covered by an FR, update or create the spec first.
- `spec.md` is *what/why* (no implementation detail). `plan.md` is *how*. `tasks.md` is *ordered steps*.
- Every task references the FR IDs it satisfies. Every commit message references task IDs (e.g. `T-002-07`).
- When you finish a task, tick its checkbox in `tasks.md` and update the status table in `specs/README.md`.
- If implementation reveals that the spec is wrong, **stop, update the spec, and note it in the spec's Changelog**.
  Do not let the code silently diverge.
- Each feature defines its own done state in its "Verification" section. Run it before marking a spec Done.

### Slash commands (in `.claude/commands/`)
| Command | Purpose |
|---|---|
| `/sdd-specify <feature description>` | Create `specs/NNN-name/spec.md` from the template |
| `/sdd-plan <NNN>` | Produce `plan.md` from an Approved spec, checking constitution gates |
| `/sdd-tasks <NNN>` | Produce `tasks.md` from `plan.md` |
| `/sdd-implement <NNN> [T-ID]` | Execute the next (or given) unchecked task and verify it |

## Repo map

### Current (legacy, Streamlit; to be replaced)
- `app.py`: Streamlit UI (Step 1 extract → CSV, Step 2 apply CSV → ZIP)
- `image_processing.py`: inpainting, text fitting, page render
- `text_extraction.py`: Gemini OCR
- `translation_matching.py`: sentence-transformers fuzzy matching
- `model/comic-text-segmenter.pt`: YOLO bubble model (Git LFS)
- `fonts/`: TTF fonts used for typesetting

### Target (see specs 001–006)
```
backend/app/{main.py, core/, api/routes/, models/, schemas/, services/, pipeline/, workers/}
backend/tests/
frontend/src/{api, components, features, stores, routes}
Dockerfile, .github/workflows/ci.yml
fonts/, model/   (unchanged, repo root, plus the bundled OFL comic font in 005)
```

## Remotes & branches
- `origin`: GitHub (`Naseem-tahir123/comic-lens-ai`)
- `hf`: Hugging Face Space (`Naseem-Tahir/comic-lens-ai`). Pushing here deploys.
- **Each spec is implemented on its own branch, `spec/NNN-name`, cut from `development`.** The maintainer opens the PR
  into `development` and merges it by hand. Follow the skill `.claude/skills/spec-branch-workflow/SKILL.md`.
- Commit every verified change as `type(scope): summary (T-NNN-XX)`. There is **no `Co-Authored-By` trailer and no AI attribution**.
- Spec branches are pushed to `origin` only. Never open or merge PRs, and never commit directly to `development` or `main`.
- `main` is the live Space. `development` is merged into `main` (and pushed to `hf`) only when the rebuild is
  complete and the maintainer says so.

## Python tooling
**uv is the package manager.** Use `uv sync`, `uv add <pkg>` / `uv add --group dev <pkg>`, and `uv run <cmd>` from
`backend/`. Commit `backend/uv.lock`. Never use `pip install` or a `requirements.txt` for new code.

## Secrets
`GEMINI_API_KEY` is supplied via env (an HF Space secret, or a local `.env` that is never committed).
Never hard-code it and never read `st.secrets` in new code.
