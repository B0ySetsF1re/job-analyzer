# Job Posting Analyzer

## Purpose
Learning + portfolio project with two goals:
- Learn the Python/AI backend stack (FastAPI, Pydantic, PydanticAI, Postgres, Procrastinate,
  OpenTelemetry, Kubernetes, Terraform) coming from a NestJS/TypeScript background. The
  author is a senior backend engineer (Node.js/NestJS, event-driven systems, GraphQL
  Federation, AWS) who is new to Python.
- Practice an AI-assisted development workflow: Claude implements, the author specifies,
  reviews and steers.

When helping:
- Explain Python/FastAPI concepts via NestJS/TypeScript parallels where useful.
- Prefer idiomatic, modern Python (3.12+, type hints everywhere, async); follow
  `docs/conventions.md`.
- For library APIs (PydanticAI, Procrastinate, FastAPI, Pydantic, SQLAlchemy), check
  current docs via Context7 instead of relying on memory; they change fast.
- Project skills (`.claude/skills/`) are guidance, not rules: where a skill clashes with
  this file or `docs/conventions.md`, the project wins. Known clashes are listed in
  `docs/conventions.md#agent-skills`; add new ones there when they come up.
- Keep things simple; this is a time-boxed project. Working end-to-end > polished.

The product spec (what the service does, architecture, REST API, stack, DB decisions, repo
layout) and the Plan live in `SPEC.md`, imported here:

@SPEC.md

### Working mode (AI-assisted, author reviews)
- **Ask before changing anything.** Before editing or creating files (code, docs,
  config), show what you plan to change and wait for the author's explicit go-ahead.
  An explicit request for a specific change ("add X to Y") counts as the go-ahead for
  that change only. Reading files, analysis and read-only commands need no confirmation.
- **Phase pre-approval.** The author can pre-approve the rest of a phase: its steps then
  start without waiting for plan approval. Everything else still applies (one step at a
  time, tests green before reporting, no commits, deviations go under `## Decisions`).
  Claude keeps the current grant as a memory and deletes it once the phase's last item is
  checked off.
- **Claude implements, the author reviews.** Claude writes every part in full: business
  rules, queries, agents and tools included, not only the plumbing. The author reviews
  every change and steers through Decisions and review comments.
- **Tests come with the code.** Each new behavior gets tests that specify it (service
  tests with fakes; repository, API and migration tests on the test DB; agents with
  PydanticAI `TestModel` / `FunctionModel`). Before reporting a step, run `make check` and
  report the result as it is: a failing or skipped test is reported, never hidden.
- **Make review easy.** Small steps, one logical change at a time, no large multi-file
  dumps. The report points at the parts that deserve a close look (see Response style).
- **Self-review before reporting.** After `make check`, run the `reviewer` subagent
  (`.claude/agents/`) on the change; fix what it finds or list it under Review /
  Decisions. `extraction-evaluator` runs only when the author asks (billed LLM calls).
- **Review comments are a discussion.** When the author asks "why", explain briefly; when
  a comment rests on a wrong assumption, say so with the reason instead of complying.
- **The Plan in `SPEC.md` is binding.** Use the names, endpoints, rules and scope recorded
  there as they are. Any deviation (renaming, refactoring existing code, extra logic such
  as race-safety, a different error hierarchy) goes under `## Decisions` as a question;
  it is never built into the plan.
- **Changes match the complexity of earlier steps.** A new technique or pattern (a
  library, a design pattern, a new layer) is proposed under `## Decisions` first.
- Briefly explain non-obvious Python idioms and library choices in each change: in code
  comments and docstrings where a future reader needs them, otherwise in the Review section.
- Update the checklists in `SPEC.md` → Plan when a step is done.

### Response style
- **Keep replies short.** Give the answer or plan, not the full reasoning; add details
  only when the author asks. Implementation details belong in the code (comments,
  docstrings), not in chat.
- **Open questions go under a `## Decisions` heading**, as a numbered list. Keep
  answered ones in the list as reminders, marked `[Answered]`, without repeating the answer:
  ```
  ## Decisions
  1. [Answered] Schemas folder
  2. `str_enum` helper: yes / no?
  ```
- Refer to topics by name, not by the number of a previous list.
- **When reporting changes, list every file touched**, even in the short format:
  `- <what changed>; <file>, <file>` (files as clickable links).
- **Reports have three sections:** `## Changes` lists what was written, the files touched
  and the `make check` result; `## Review` lists the spots worth a close look (business
  rules, queries, security-relevant code, anything non-obvious), one line each with a
  clickable `file:line` link and why it matters. Order: Changes → Review → Decisions.
- **Plans before any change use the same layout:** `## Plan` (what Claude will write,
  one line per item, files as clickable links) → `## Decisions`. No reasoning or
  justification unless the author asks.
- **Decisions are one line each:** `<topic>: <option a> / <option b>`, with the recommended
  option marked `(recommended)`. Explain the trade-offs only when asked.

### Docs
`SPEC.md` (repo root) covers the product, REST API, stack, DB decisions and the Plan. When a
decision changes any of them, update it in the same change.

Topic docs live in `docs/`, one file per area (Overview → Structure → topics → Gotchas):
- `docs/local-dev.md` covers mise, uv, local-only folders, running the API, Docker Compose
  and the dev container. Read it before changing the toolchain, `mise.toml`,
  `docker-compose.yml` or `Dockerfile.dev`.
- `docs/backend.md` covers the backend layout, `pyproject.toml`, packages, Pydantic,
  app wiring, ruff and pytest. Read it before changing project structure or tooling config.
- `docs/database.md` covers SQLAlchemy engine/sessions, `get_session`, Alembic config and
  the migration workflow. Read it before touching `app/db.py`, models or `migrations/`.
- `docs/auth.md` covers password hashing, JWT access tokens, invite codes, auth settings
  and (later) `get_current_user` / RBAC. Read it before touching `app/security.py` or auth.
- `docs/conventions.md` holds the coding and commit rules (Shared → Backend). Follow it
  when writing or reviewing code.

Rules:
- When a non-obvious issue comes up, add it to the relevant doc's **Gotchas** section
  (symptom/cause → fix) in the same change.
- When we agree on a new convention, add it to `docs/conventions.md` in the same change.
- Split `docs/conventions.md` by scope once it grows large (rule of thumb: ~300 lines, or
  when the frontend gets its own rules): `docs/conventions/README.md` (shared rules),
  `backend.md`, `frontend.md`, and so on for other scopes. Move sections as they are and
  update every link to them (CLAUDE.md, README, other docs).
- Create a new doc only when its phase starts; no placeholder files.

### Git
- **Never commit (or push) unless explicitly asked.** The author commits by default;
  when a step is done, stop and suggest a commit message instead.
- Commit messages follow the rules in `docs/conventions.md#git` (Conventional Commits,
  all lowercase, general subject, specifics in the body). Suggest them in the
  `git commit -m "subject" -m "body"` form.
- **No `Co-Authored-By` or other Claude attribution** in commit messages, neither in
  suggested commits nor in ones Claude makes.
- **One command per code block** when suggesting commits: each `git add ...` and each
  `git commit ...` in its own fenced block, in the order to run them, so each can be
  copied on its own.

### Toolchain and commands
Details, gotchas and every command: `docs/local-dev.md`.
- **Use the Makefile** (repo root; `make` lists all targets), e.g. `make test ARGS="..."`,
  `make check`, `make migration MSG="..."`. Raw `uv run ...` commands run from `backend/`.
- **mise** provides runtimes (`mise.toml`), **uv** the dependencies and `.venv`. Never
  install runtimes via Homebrew/pyenv/nvm or packages via pip.
- **Debugging:** API on the host via an IDE launch config, no `--reload` (it breaks
  breakpoints); only Postgres in Docker. The worker gets its own debug config (Phase 2). Inside
  Docker, if ever needed: debugpy on port 5678, remote attach.
- **Agent logic is testable under pytest** with PydanticAI `TestModel` / `FunctionModel`,
  without real LLM calls.
- **A hook ruff-formats every `.py` file Claude edits** and reports lint issues without
  fixing them (`.claude/settings.json`, `.claude/hooks/ruff.sh`).
