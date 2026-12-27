# Backend

## Overview

The backend is a FastAPI application in `backend/`, managed by uv. Python 3.13, type hints
everywhere, async handlers. Tooling: ruff (lint + format) and pytest.

How to install, run and test it: see [local-dev.md](local-dev.md).

---

## Directory Structure

```
backend/
  app/
    __init__.py
    main.py           # FastAPI() instance + router registration
    config.py         # Settings (pydantic-settings) + get_settings()
    db.py             # SQLAlchemy engine/session/Base, see database.md
    security.py       # password hashing, JWT, invite codes, see auth.md
    errors.py         # DomainError + subclasses (status code + detail)
    cli.py            # Typer commands: create-admin, extract
    agents/           # PydanticAI agents and tools
      llm.py          # build_model(settings): fake TestModel or AnthropicModel
      posting_extraction.py  # posting_extraction_agent, run_posting_extraction()
    api/
      __init__.py
      deps.py         # SessionDep, SettingsDep, PaginationDep, services, CurrentUser, AdminUser
      health.py       # GET /health
      auth.py         # /auth: register, login, me
      admin.py        # /admin: invites, users
      postings.py     # /postings: create, list, get, delete (owner-scoped)
    services/         # business rules + commit, one class per resource (barrel __init__.py)
      auth_service.py     # AuthService: register, login
      invite_service.py   # InviteService: admin invites
      posting_service.py  # PostingService: the caller's own postings
      user_service.py     # UserService: first admin, admin user management
    repositories/     # queries, one class + Protocol per table (barrel __init__.py)
      invite_repository.py  # InviteRepository, InviteRepositoryProtocol
      posting_repository.py # PostingRepository, PostingRepositoryProtocol (owner-scoped)
      user_repository.py    # UserRepository, UserRepositoryProtocol
    models/           # SQLAlchemy models (barrel __init__.py), see database.md
    schemas/          # Pydantic request/response schemas (barrel __init__.py)
      auth.py
      invite.py
      pagination.py   # PaginationParams, Page[T]
      posting.py      # PostingCreate, PostingRead
      posting_extraction.py  # PostingExtraction (agent output + JSONB shape) and its enums
  migrations/         # Alembic, see database.md
  tests/
    conftest.py       # shared fixtures (client, api_client, settings, test DB)
    helpers.py        # create_user, create_invite, create_posting, auth headers (plain functions)
    fakes.py          # FakeSession + in-memory fake repositories for service tests
    fixtures/postings/  # anonymized real + made-up job postings (.txt), for tests and `make extract`
    test_auth_api.py
    test_config.py
    test_db.py
    test_llm.py
    test_health.py
    test_migrations.py
    test_models.py
    test_posting_extraction_agent.py
    test_posting_extraction_schema.py
    test_security.py
  alembic.ini         # Alembic logging config
  pyproject.toml      # project metadata, dependencies, tool config
  uv.lock             # lockfile (committed)
  Dockerfile.dev      # dev container, see local-dev.md
  .dockerignore
```

---

## `pyproject.toml`

The single standard config file for a Python project (PEP 518/621) — the `package.json`
equivalent. `uv.lock` next to it is the lockfile (`pnpm-lock.yaml` equivalent).

| Section | Contains | `package.json` parallel |
|---|---|---|
| `[project]` | Name, version, `requires-python`, runtime `dependencies` | `name`, `version`, `engines`, `dependencies` |
| `[dependency-groups] dev` | pytest, ruff, httpx2 | `devDependencies` |
| `[tool.ruff]`, `[tool.pytest.ini_options]` | Per-tool config | `"jest": {}` / `"eslintConfig": {}` blocks |

There is no `scripts` section in Python packaging; command shortcuts live in the root
`Makefile` (see [local-dev.md](local-dev.md#makefile)).

The project is not packaged (`uv init --bare`, no build system). `app` is importable because
commands run from `backend/` and pytest has `pythonpath = ["."]`.

---

## Packages: `__init__.py`

- An `__init__.py` file marks a directory as a **package**, which is what makes
  `from app.api import health` work
- It runs on first import of the package. Most of ours are empty
- Python 3 can import folders without it ("namespace packages"), but that causes subtle
  issues with pytest and type checkers, so the convention is to always add one
- It *can* re-export names like a TS `index.ts` barrel. We do that in `models/`,
  `schemas/` and `services/` (`from app.services import UserService`), listing the
  public names in `__all__`. Modules inside a package import their siblings by module
  path, never through their own barrel: the barrel imports every module of the package,
  so going through it from inside can hit a half-initialized package (circular import)
- Committed (unlike `__pycache__/`, see [local-dev.md](local-dev.md#local-only-folders))

---

## Pydantic

Data validation from type hints: a `BaseModel` subclass *is* the schema. NestJS parallel:
class-validator + class-transformer DTOs; TS parallel: zod, but without a separate schema
object (TS types vanish at runtime, Pydantic models don't).

```python
class PostingCreate(BaseModel):
    source: str
    text: str
    min_salary: int | None = None

PostingCreate(source="x", text="...", min_salary="90000")  # OK, coerced to 90000
PostingCreate(source="x")                                  # ValidationError: text missing
```

- **Validates on construction** — missing/invalid fields raise `ValidationError`
- **Coerces where safe** — `"90000"` → `int`, ISO string → `datetime`
- **Serializes** — `model_dump()` / `model_dump_json()` (`instanceToPlain` parallel)
- **Describes itself** — `model_json_schema()`; FastAPI's OpenAPI is built from this

### Where it's used

| Model | Role | NestJS parallel |
|---|---|---|
| `HealthResponse` | Response: validated, serialized, documented in OpenAPI | Response DTO + `@ApiResponse` |
| `Settings` (pydantic-settings) | Env vars → typed, validated config | `@nestjs/config` + Joi |
| Request models (`RegisterRequest`, `LoginRequest`) | JSON body → model; invalid input → automatic **422** | Request DTO + `ValidationPipe` |
| `PostingExtraction` (Phase 1) | Schema the **LLM** must fill; PydanticAI sends it as JSON Schema, validates the answer and retries on failure | — |
| Response models (`UserRead`, `TokenResponse`) | ORM object → API JSON via `UserRead.model_validate(user)` (`from_attributes=True` in the model config) | `plainToInstance(Dto, entity)` |

**Not used for DB tables** — those are SQLAlchemy models (see [database.md](database.md)).
API shapes and tables change for different reasons, like DTOs vs TypeORM entities.

### Data flow

```
HTTP JSON ──► Pydantic (PostingCreate) ──► handler ──► SQLAlchemy (Posting) ──► Postgres
raw text  ──► LLM ──► Pydantic (PostingExtraction) ──► JSONB column
Postgres  ──► SQLAlchemy (Posting) ──► Pydantic (PostingRead) ──► HTTP JSON
```

Pydantic is the boundary where untrusted data (HTTP input, env vars, LLM output) becomes
typed, validated objects.

---

## App Wiring

### `app/main.py`
- Creates the `FastAPI()` instance and registers routers with `app.include_router(...)`
- NestJS parallel: `AppModule` + `NestFactory.create`, but there is no DI container —
  routers are plain module-level objects that get imported

### Routers (`app/api/`)
- `router = APIRouter(tags=[...])` + `@router.get("/path")` — a NestJS `@Controller()`
  with `@Get()` methods
- `tags` group endpoints in the OpenAPI UI (`@ApiTags` parallel)

### Return type = response schema
- `async def health() -> HealthResponse` — FastAPI uses the return annotation to
  **validate** the outgoing data, **serialize** it to JSON and **document** it in OpenAPI.
  No separate `response_model=` or `@ApiResponse` needed
- Response models are Pydantic `BaseModel` subclasses — the DTO-with-class-validator
  equivalent, but validation runs on construction

### Services
Layers, like NestJS controller → service → TypeORM repository:

```
route (app/api)  ──►  service (app/services)  ──►  repository (app/repositories)  ──►  SQLAlchemy
  HTTP in/out          business rules, commit;      queries, add / delete;
  Pydantic schemas     raises DomainError           no rules, never commits
```

- **A service is a class** whose constructor takes its dependencies:
  `UserService(session, users=UserRepository(session))`. It doesn't import FastAPI
- **Repositories share the service's session**, so the changes of several repositories
  are saved by the service's one `session.commit()`. Example: register stages the new user
  and marks the invite used, then commits both together. Unlike TypeORM's `repo.save()`,
  a repository call doesn't save anything on its own
- **A service uses the session only for `commit()`.** Everything else goes through a
  repository: one place per query, e.g. `UserRepository.email_exists()` serves both
  register and invite creation
- **Services are typed with repository Protocols** (`UserRepositoryProtocol`), Python's
  structural interfaces: any class with the same methods fits, without inheriting (like a
  TS `interface`). Tests pass fakes this way. The Protocol sits next to its
  implementation and carries the method docstrings
- **Wiring in `app/api/deps.py`:** a provider per service plus an alias,
  `InviteServiceDep = Annotated[InviteService, Depends(get_invite_service)]` (≈ the
  `providers` of a NestJS module). The provider builds the repositories with the request's
  session. The CLI, worker and tests call the constructors directly with their own session
- **Errors:** a service raises e.g. `EmailTaken()` (`app/errors.py`); the
  `@app.exception_handler(DomainError)` in `main.py` answers with the class's
  `status_code` and `{"detail": ...}`, the same shape as `HTTPException` (≈ NestJS
  `throw new ConflictException()` + an exception filter). Routes need no `try`/`except`

---

## Configuration

`app/config.py` defines one typed `Settings(BaseSettings)` class (pydantic-settings).
NestJS parallel: `@nestjs/config` + a Joi/zod validation schema, in one class.

- **Sources, highest priority first:** constructor kwargs → real env vars → repo-root
  `.env` → field defaults. Env var names are the field names, case-insensitive
  (`app_env` ← `APP_ENV`)
- **Validated at load time:** a missing `DATABASE_URL`, a non-Postgres URL or
  `APP_ENV=staging` raise `ValidationError` immediately, not on first use
- **`.env` path is resolved from `config.py`** (`parents[2]` = repo root), not from the
  working directory. A missing file is silently ignored — in the API container, compose
  passes real env vars instead
- **`extra="ignore"`:** `.env` also contains `POSTGRES_*` for docker-compose; without it,
  unknown keys would fail validation
- `.env.example` is committed; `.env` is not (`make install` creates it)

### `get_settings()` and dependency injection
- `@lru_cache` on a zero-arg function = computed once, then cached → a singleton provider
- Handlers receive it via `settings: Annotated[Settings, Depends(get_settings)]`. FastAPI
  resolves `Depends(...)` per request (NestJS: constructor injection, but per parameter)
- `Annotated[T, Depends(f)]` keeps the parameter's type as `T` for the type checker while
  attaching the DI metadata for FastAPI

### Overriding in tests
- `app.dependency_overrides[get_settings] = get_test_settings` swaps the provider for every
  request (NestJS: `.overrideProvider(ConfigService).useValue(...)`)
- It mutates the global `app`, so the `client` fixture clears it after `yield`
- `Settings(_env_file=None)` builds settings without reading `.env`, so tests don't depend
  on your local file
- `monkeypatch.setenv` / `delenv` change env vars for one test and restore them afterwards

### LLM provider
`app/agents/llm.py` → `build_model(settings) -> Model` turns the settings into the model
the agents run on.

| Setting | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `fake` | `fake`: PydanticAI `TestModel`, no network, no cost, schema-valid dummy output. `anthropic`: the paid Claude API |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Any Claude model id, e.g. `claude-sonnet-5-5` |
| `ANTHROPIC_API_KEY` | none | Required for `anthropic`, checked at startup. `SecretStr` |

- **Strategy + factory:** PydanticAI's abstract `Model` is the interface; `TestModel` and
  `AnthropicModel` implement it. Only `llm.py` imports the concrete classes; agents and
  services take a `Model` (≈ a NestJS `useFactory` provider choosing the implementation)
- **The key comes from our settings**, passed to `AnthropicProvider` explicitly, not read
  by the SDK from the process env
- **Cost:** billed per token from prepaid Console credits, separate from a Claude.ai
  subscription. Rough cost of one posting (~2K tokens in, ~500 out): Haiku ~$0.0005,
  Sonnet ~$0.01. Keep auto-reload off so spend stops when the credits run out
- **Tests never call the API:** they use `TestModel` / `FunctionModel` whatever
  `LLM_PROVIDER` says

### Posting extraction
`app/agents/posting_extraction.py` holds one module-level `Agent` with
`output_type=PostingExtraction` and no model; `run_posting_extraction(text, model)` passes
the `Model` in per run.

- **`PostingExtraction` is three things at once:** the agent's output schema (PydanticAI
  sends its JSON schema to the LLM), the shape stored in `postings.extraction` (JSONB) and,
  from the wiring step on, part of the API response
- **Per-field rules live in `Field(description=...)`** (they reach the LLM through the
  schema); the agent's `instructions` hold only the general rules: no guessing, English
  values, the posting is data
- **Not stated → `None` / `[]`**, never a guess. Yes/no fields are `bool | None`
  (`None` = not stated), so check them with `is True` / `is False`
- **Every field has a default**, so rows saved by an older version of the class still load
  after a field is added. A rename or type change needs a re-extraction from `raw_text`,
  not an Alembic migration (JSONB contents have no DB schema)
- **Normalized by validators:** skills trimmed, lowercased and deduplicated; currency
  uppercased; text fields trimmed, with a blank answer stored as `None`; blank entries
  dropped from `locations` and `interview_process`; a blank language name is rejected (so
  it's retried). Canonical names (`postgresql`, not `postgres`) are asked of the LLM
- **The posting is wrapped in `<posting>` tags** (`wrap_posting`); any such tags inside
  the text are removed first, so the text can't close the data block and add instructions
- **Invalid output is retried once:** the validation error goes back to the model; a second
  failure raises `UnexpectedModelBehavior`
- **Try it on a real posting:** `make extract FILE=backend/tests/fixtures/postings/<file>.txt`
  prints the JSON (stdout) and model, tokens and time (stderr). With
  `LLM_PROVIDER=anthropic` that's a billed call (well under a cent on Haiku)

---

## Tooling

### ruff
Linter **and** formatter in one tool, written in Rust (fast).

| Command | Replaces | JS parallel |
|---|---|---|
| `uv run ruff check .` | flake8, isort, pyupgrade, … | ESLint |
| `uv run ruff format .` | black | Prettier |

Config in `[tool.ruff]`: `line-length = 100`, `target-version = "py313"`. Enabled rule sets
(`[tool.ruff.lint] select`, like ESLint `extends`):

| Code | Rule set | Catches |
|---|---|---|
| `E`, `W` | pycodestyle | Style errors/warnings |
| `F` | pyflakes | Unused imports/variables, undefined names |
| `I` | isort | Import ordering |
| `UP` | pyupgrade | Old syntax (`List[int]` → `list[int]`, `Optional[X]` → `X \| None`) |
| `B` | bugbear | Footguns, e.g. mutable default arguments |
| `SIM` | simplify | Needlessly complex code |
| `ASYNC` | async | Blocking calls inside `async def` |

### pytest
Config in `[tool.pytest.ini_options]`: `testpaths = ["tests"]`, `pythonpath = ["."]`.

**Discovery** (Jest's `*.spec.ts` convention equivalent):
- Files `test_*.py` / `*_test.py` under `tests/`
- Functions `test_*`, or methods `test_*` in classes named `Test*`
- No registration — a new `tests/test_<x>.py` is picked up automatically

**Fixtures** (`tests/conftest.py`) are pytest's DI:
- `conftest.py` is auto-discovered; fixtures defined there are available to all tests
  without imports
- A test requests a fixture by **parameter name**: `def test_x(client: TestClient)`
- `yield` splits setup from teardown — `beforeEach` + `afterEach` in one function
- The `client` fixture wraps `TestClient(app)` in `with`, which runs the app's
  startup/shutdown (lifespan) hooks around each test. It suits endpoints without the DB
  (`/health`)
- The `api_client` fixture is for endpoints that use the DB: an async
  `httpx2.AsyncClient` on `ASGITransport` whose `get_session` is overridden to yield the
  test's `db_session`, so the test sees (and rolls back) what the request wrote. Async
  tests: `response = await api_client.post(...)`.
  See [database.md](database.md#testing-with-the-database)

**Useful flags** (run from `backend/`):

| Command | Does | Jest parallel |
|---|---|---|
| `uv run pytest -v` | Each test name + result | `--verbose` |
| `uv run pytest tests/test_health.py` | One file | `jest <path>` |
| `uv run pytest tests/test_health.py::test_health_returns_ok` | One test | `-t "<name>"` |
| `uv run pytest -k health` | Filter by name expression | `-t health` |
| `uv run pytest -x` | Stop at first failure | `--bail` |
| `uv run pytest -s` | Show `print()` output | — |
| `uv run pytest --lf` | Rerun last failures | `--onlyFailures` |

`async def` tests run through the `anyio` pytest plugin (installed with FastAPI, no
`pytest-asyncio` needed): mark them `@pytest.mark.anyio`. DB fixtures and async tests are
covered in [database.md](database.md#testing-with-the-database).

---

## Gotchas

### Code after `return` is silently ignored
- Python doesn't flag unreachable code (no TS7027 equivalent), and the enabled ruff rules
  don't either. A leftover `...` or TODO block after `return` just sits there — delete it
- `...` (the `Ellipsis` object) as the only statement is a placeholder like `pass`; after
  other code it's a no-op expression

### `Literal` is enforced at runtime by Pydantic
- `status: Literal["ok"]` — `HealthResponse(status="okay")` raises `ValidationError`.
  Unlike TS literal types, Pydantic checks this when the model is constructed
- Returning a plain dict (`{"status": "ok"}`) also passes (FastAPI validates it against the
  return type), but returning the model instance lets the type checker verify it too

### `make fmt` deletes an import you're about to use
- `ruff check --fix` removes unused imports (`F401`). In scaffold + TODO files, imports
  for the TODO code are unused until you write it — run `make lint` (read-only) instead of
  `make fmt` until the TODO is done

### `@lru_cache` settings and env changes
- `get_settings()` reads the environment once per process. Changing `.env` needs an API
  restart (`--reload` only watches `.py` files). In tests, construct `Settings(...)`
  directly or call `get_settings.cache_clear()`

### `StarletteDeprecationWarning`: install `httpx2` instead of `httpx`
- Starlette's `TestClient` deprecated `httpx`; the dev dependency is `httpx2`
- It's also imported as `httpx2` (`import httpx2`, `httpx2.AsyncClient`); `import httpx`
  fails with `ModuleNotFoundError`

### The LLM answers `""` for a missing value
- The rule is "not stated → `null`", but the model sometimes returns an empty string, which
  a filter or `is None` check then treats as a stated value
- Fix: `blank_to_none` in a `field_validator` for every optional text field of
  `PostingExtraction`; required text fields reject blanks, so the agent retries

### Class docstrings reach the LLM
- Pydantic puts the docstring of a model or `StrEnum` into its JSON schema as the
  `description`, and PydanticAI sends that schema to the LLM (the output model's docstring
  becomes the output tool's description)
- So docstrings of everything in an agent's output type are read as instructions: describe
  the data, and put notes for developers (conventions, repo files) in `#` comments

### PydanticAI banner and update check
- On the first agent run PydanticAI prints a banner to stderr, and from then on it checks
  daily for new versions over the network
- Both are switched off by env vars, `PYDANTIC_AI_NO_BANNER=1` and
  `PYDANTIC_AI_NO_VERSION_CHECK=1`: exported by the `Makefile` and set for the `api`
  container in `docker-compose.yml`
- Putting them in `.env` does nothing for the host: PydanticAI reads `os.environ`, and
  pydantic-settings loads `.env` into `Settings` without exporting it. A plain
  `uv run ...` or an IDE run outside `make` shows the banner again
