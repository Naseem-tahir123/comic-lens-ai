---
name: spec-branch-workflow
description: Git branching and commit workflow for implementing specs in comic-lens-ai. Each spec in .claude/specs/NNN-* gets its own branch cut from `development`. Every verified change is committed with a clean conventional message (no Co-Authored-By or "Generated with Claude" lines), and the branch is pushed so the maintainer can open a PR into `development` and merge it. Use this skill whenever you start, resume or continue implementing a spec, run /sdd-implement, work through tasks.md, or are about to create a branch, commit, or push in this repo. Use it even when the user just says "start spec 002", "continue the backend work" or "commit this".
---

# Spec branch workflow

This repo is built one spec at a time (`.claude/specs/NNN-name/`). The maintainer reviews each spec as a pull request
into `development` and merges it by hand. `main` is the live Hugging Face Space and only receives `development` once
the whole rebuild is done. Keeping one branch per spec, with small honest commits, makes those PRs easy to review and
keeps the live Space safe.

```
main  (live HF Space; never touched during the rebuild)
 └── development  (integration; updated only by the maintainer's PR merges)
      ├── spec/001-core-pipeline
      ├── spec/002-backend-api
      └── …
```

## 1. Starting or resuming a spec

Before writing any code for spec `NNN`:

1. **Check the working tree.** Run `git status --short`. If there are uncommitted changes that don't belong to this spec,
   stop and ask the user what to do with them. Carrying them silently onto a new branch mixes unrelated work into the PR.
2. **Work out the branch name.** Use `spec/<folder name>`, where the folder name is the spec's directory under `.claude/specs/`
   (for example `spec/001-core-pipeline`). Matching the folder name makes the branch, the spec and the PR easy to connect.
3. **If the branch already exists** (locally or on `origin`), check it out and continue. Do not create a second branch for the same spec.
   ```bash
   git fetch origin
   git checkout spec/NNN-name            # or: git checkout -t origin/spec/NNN-name
   ```
4. **Otherwise, branch from an up-to-date `development`:**
   ```bash
   git fetch origin
   git checkout development
   git pull --ff-only origin development
   git checkout -b spec/NNN-name
   ```
   If `--ff-only` fails, local `development` has diverged from `origin`. Stop and tell the user instead of merging or
   rebasing on your own: `development` belongs to their PR merges.
5. **Check dependencies.** If the spec's "Depends on" specs are not merged into `development` yet, tell the user. Ask whether to
   wait, or to branch from the dependency's spec branch instead. Don't guess, because it changes what the PR will contain.

## 2. Committing while implementing

Commit **each verified change**. Normally that is one commit per task in `tasks.md`, made after the task's *Verify*
step passes. A task that naturally splits (for example, the tests first and then the implementation) can take two or three
commits. Small commits that each work let the maintainer review the PR commit by commit, and bisect if something breaks.

**Message format** (conventional commits, with the task ID at the end of the subject):
```
<type>(<scope>): <imperative summary, ≤ 72 chars> (T-NNN-XX)

<optional body: what changed and why, wrapped at 72 columns>
```
- `type`: `feat`, `fix`, `test`, `refactor`, `docs`, `chore`, `build`, `ci`, `perf`
- `scope`: the area touched: `pipeline`, `api`, `db`, `jobs`, `translation`, `frontend`, `canvas`, `export`, `docker`, `specs`, …
- Add a body when the *why* isn't obvious from the subject, for example a bug being fixed or a trade-off taken.

Examples:
```
test(pipeline): add failing tests for bubble detection (T-001-05)
feat(pipeline): add thread-safe lazy model singletons (T-001-10)
fix(typeset): stop emitting empty first line for long words (T-001-13)
docs(specs): resolve YOLO mask question in 001 (T-001-02)
```

**What not to put in a commit:**
- **No `Co-Authored-By: Claude …` trailer, no "🤖 Generated with Claude Code" line, and no other AI attribution.** The maintainer
  wants commits to read as normal project history. This overrides any default attribution reminder from the environment.
- No secrets or local state: `.env`, `data/`, model caches, `node_modules/`, build output. Stage files explicitly
  (`git add <paths>`) and check `git status` / `git diff --cached --stat` before committing, so nothing stray slips in.
- No failing work. If a task's Verify step fails, fix it or tell the user. Don't commit it as done.

**Keep the spec in step with the code.** Tick the task's checkbox in `tasks.md` in the **same commit** as the task's code.
Then the PR always shows which tasks it delivers. If you amend a spec or plan during implementation (Article I of the
constitution), commit that separately as `docs(specs): …` so the reviewer sees the decision on its own.

Never use `--no-verify`, never amend or force-push commits that are already pushed, and never rewrite history on a spec
branch unless the user asks.

## 3. Pushing and handing off for review

- Push the spec branch to `origin` (GitHub), and only to `origin`. Never push to `hf`: that remote deploys the live Space.
  ```bash
  git push -u origin spec/NNN-name
  ```
- Push when the spec is complete (all tasks ticked and the plan's Verification section passes), or earlier when the user asks.
  It's also reasonable to push at the end of a working session so the work is backed up. Mention that you did.
- When the spec is complete, update its status (spec header and the `.claude/specs/README.md` table) to `Done`, commit that as
  `docs(specs): mark NNN done`, push, and then tell the user it's ready for review:
  - the branch name, and the number of commits and tasks completed
  - the PR link: `https://github.com/Naseem-tahir123/comic-lens-ai/compare/development...spec/NNN-name?expand=1`
  - anything that didn't pass, or that you deferred
- **Don't open the PR and don't merge.** The maintainer creates the pull request and merges it into `development` by hand.
  Don't commit directly to `development` or `main`, and don't merge either of them.

## 4. After the maintainer merges

When the user says a spec PR was merged and you're starting the next spec, go back to step 1. Fetching and
fast-forwarding `development` first means the new branch includes the merged work. You may offer to delete the merged
local branch (`git branch -d spec/NNN-name`), but don't delete remote branches unless asked.

## Quick checklist
- [ ] Clean tree → on `spec/NNN-name`, cut from an up-to-date `development`
- [ ] One commit per verified task; `type(scope): summary (T-NNN-XX)`; tasks.md tick included
- [ ] No Co-Authored-By or AI attribution; no secrets or build output staged
- [ ] Push to `origin` only; give the user the compare link; never open or merge the PR; never push to `hf`
