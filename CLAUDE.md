# Job Posting Analyzer

## Purpose
Learning + portfolio project. Goal: get hands-on with the Python/AI backend stack
(FastAPI, Pydantic, PydanticAI, Postgres, Procrastinate, OpenTelemetry, Kubernetes, Terraform)
coming from a NestJS/TypeScript background. The author is a senior backend engineer
(Node.js/NestJS, event-driven systems, GraphQL Federation, AWS) who is new to Python.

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

### Working mode (learning project)
- **Ask before changing anything.** Before editing or creating files (code, docs,
  config), show what you plan to change and wait for the author's explicit go-ahead.
  An explicit request for a specific change ("add X to Y") counts as the go-ahead for
  that change only. Reading files, analysis and read-only commands need no confirmation.
- The author reviews every change thoroughly and finishes key parts by hand
  (service methods: business rules; repository methods: DB queries; agents, tools) to
  learn the stack.
  Claude writes the rest in full: schemas, models, error classes, thin routes, `deps.py`
  wiring, shared plumbing (pagination, helpers) and mechanical refactors. For the
  author's parts, use **scaffold + TODO** mode:
  - Write the skeleton: imports, function signatures, types, decorators,
    Pydantic models, dependency wiring, docstrings.
  - Leave the core logic as numbered `# TODO n:` comments with explicit hints:
    which method/API to use, a short code fragment, and the NestJS/TS parallel
    where helpful. Body ends with `...`.
  - Add a failing pytest test that specifies the expected behavior. The task is
    "make the test green".
  - When they are stuck, escalate hints step by step: leading question →
    concrete hint → full solution with explanation. Don't jump to the solution
    unless asked.
  - After they finish, review: correctness, idiomatic Python, edge cases.
  - When the author says they'll run the tests themselves, only read the code (lint is
    fine); don't run the tests.
- Boilerplate (Dockerfiles, configs, Terraform, Helm, migrations setup) can be
  generated fully.
- Work in small, reviewable steps. One logical change at a time, no large multi-file dumps.
- **The Plan in `SPEC.md` is binding.** Use the names, endpoints, rules and scope recorded
  there as they are. Any deviation (renaming, refactoring existing code, extra logic such
  as race-safety, a different error hierarchy) goes under `## Decisions` as a question;
  it is never built into the plan.
- **Scaffolds match the complexity of earlier steps.** If a TODO needs a new technique or
  pattern, propose it under `## Decisions` first.
- Briefly explain non-obvious Python idioms and library choices in each change.
- Update the checklists in `SPEC.md` → Plan when a step is done.

### Response style
- **Keep replies short.** Give the answer or plan, not the full reasoning; add details
  only when the author asks. Implementation details belong in the TODO hints, not in chat.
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
- **Changes and TODOs are separate sections:** `## Changes` lists what was written and
  the files touched; `## TODOs` lists the author's TODOs (file, numbers, one line each)
  and how to test them. Order: Changes → TODOs → Decisions.
- **Plans before any change use the same layout:** `## Plan` (what Claude will write,
  one line per item, files as clickable links) → `## TODOs` (the author's parts, one line
  each) → `## Decisions`. No reasoning or justification unless the author asks.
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

### Toolchain (mise + uv)
- **mise** manages runtime versions (Python 3.13, Node.js, uv, later terraform/kubectl/helm)
  via `mise.toml` at the repo root. Don't install runtimes via Homebrew/pyenv/nvm.
  The global mise config pins Python 3.11 — the project-level `mise.toml` overrides it.
- **uv** manages Python dependencies and the `.venv` (`uv add`, `uv sync`, `uv run`).
  uv must use the mise-provided interpreter, not download its own.
- Docker: the `default` context is Podman; `docker context use desktop-linux` switches
  to Docker Desktop if Compose misbehaves.

### Debugging setup
- Run the API locally via `uv run` with an IDE launch config (no `--reload` while
  debugging, it breaks breakpoints); keep only Postgres in Docker by default.
- Worker runs as a separate process with its own debug config.
- Agent logic should be testable under pytest with PydanticAI `TestModel` / `FunctionModel`,
  so the full flow can be stepped through without real LLM calls.
- If debugging inside Docker is needed: debugpy on port 5678, remote attach.

### Commands
Prefer the Makefile (repo root; `make` lists all targets):
- `make install` — `mise install` + `uv sync` + create `.env` from `.env.example`
- `make dev` — API on the host with hot reload
- `make test` — pytest (`ARGS="..."` for extra pytest args)
- `make lint` / `make fmt` / `make check` (lint + test)
- `make db` — Postgres only; `make up` / `make down` — full stack with API container
- `make migrate` — apply migrations; `make migration MSG="..."` — autogenerate one
- `make create-admin EMAIL=...` — create (or promote) an admin, password prompted

Underlying commands, run from `backend/`:
- `uv run pytest` — tests
- `uv run ruff check . && uv run ruff format --check .` — lint
- `uv run uvicorn app.main:app --reload` — API on :8000 (OpenAPI UI at `/docs`)

Run from repo root:
- `docker compose up -d` — Postgres only (default dev setup)
- `docker compose --profile api up --build` — Postgres + API container with hot reload
