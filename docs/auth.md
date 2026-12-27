# Auth

## Overview

Multi-user with invite-only registration and role-based access (`user`, `admin`).

- **Authentication:** `POST /auth/login` returns a JWT access token; clients send it as
  `Authorization: Bearer <jwt>`. No refresh tokens or cookies yet (see the Plan in SPEC.md)
- **Registration:** needs an invite code issued by an admin, single-use, bound to one email
- **Authorization:** roles (RBAC) decide which endpoints a user may call; ownership
  (`user_id` on every query) decides which rows. Another user's row → `404`

| Here | NestJS parallel |
|---|---|
| `app/security.py` (hashing, JWT) | `bcrypt` + `JwtService` |
| `get_current_user` dependency | Passport JWT strategy + `AuthGuard('jwt')` |
| `require_role(...)` dependency factory | `@Roles()` + `RolesGuard` |
| `app/cli.py` (Typer) | `nest-commander` |

---

## Structure

```
backend/
  app/
    security.py         # password hashing, JWT access tokens, invite codes (pure functions)
    config.py           # jwt_secret, jwt_expires_minutes
    errors.py           # InvalidInvite (400), InvalidCredentials (401), NotFound (404),
                        # Conflict / EmailTaken (409)
    cli.py              # Typer: create-admin (first admin, recovery)
    api/
      deps.py           # get_current_user, CurrentUser, require_role, AdminUser
      auth.py           # /auth router (thin): register, login, me
      admin.py          # /admin router: invites, users; admin role on the whole router
    services/
      auth_service.py   # AuthService: register (atomic invite redeem), login
      invite_service.py # InviteService: list, create, revoke
      user_service.py   # UserService: create_or_promote_admin, list, update, delete
    repositories/
      user_repository.py    # get, get_by_email, email_exists, list_page, add, delete
      invite_repository.py  # get, get_redeemable, mark_used (conditional UPDATE), list_page, ...
    schemas/
      auth.py           # RegisterRequest, LoginRequest, TokenResponse, Email, Password
      user.py           # UserRead, UserUpdate
      invite.py         # InviteCreate, InviteRead (derived status), InviteCreated (+ code)
    models/
      user.py           # User, UserRole (table `users`)
      invite.py         # Invite (table `invites`)
  tests/
    test_security.py        # unit tests, no DB
    test_auth_api.py        # HTTP tests through api_client
    test_rbac.py            # require_role unit tests: allowed role, 403, several roles
    test_admin_invites_api.py, test_admin_users_api.py  # /admin endpoints
    test_user_service.py    # UserService rules with fakes
    test_cli.py             # create-admin input validation
```

---

## Endpoints

| Endpoint | Success | Failures |
|---|---|---|
| `POST /auth/register` | `201` + `UserRead` | `400` any invite problem (one message), `409` email taken, `422` invalid body |
| `POST /auth/login` | `200` + `{access_token, token_type}` | `401` unknown email / wrong password / inactive (one message) |
| `GET /auth/me` | `200` + `UserRead` | `401` (+ `WWW-Authenticate: Bearer`) |

- **Generic errors on purpose:** a single message per endpoint doesn't tell a guesser which
  check failed (which emails exist, whether a code was ever valid)
- **Equal timing:** login verifies against `dummy_password_hash()` when the email is
  unknown, so "unknown email" isn't measurably faster than "wrong password"
- **Atomic redeem:** `UPDATE invites ... WHERE id = :id AND used_at IS NULL RETURNING id`.
  Two concurrent registrations can both pass the checks; only one gets a row back
- **Emails are lowercased** by the `Email` type in `app/schemas/auth.py`

## `get_current_user` / `CurrentUser`

```python
@router.get("/me")
async def me(user: CurrentUser) -> UserRead: ...
```

`CurrentUser = Annotated[User, Depends(get_current_user)]`: reads the Bearer header
(`HTTPBearer`), decodes the token, loads the user, and raises the same 401 for a missing,
invalid or expired token and for a deleted or inactive user. NestJS parallel:
`@UseGuards(AuthGuard('jwt'))` + a `@CurrentUser()` param decorator.

## RBAC: `require_role` / `AdminUser`

Two roles, `user` (every new account) and `admin`, stored in `users.role`
(VARCHAR + CHECK, `UserRole` StrEnum). `require_role(*roles)` is a dependency factory: it
returns a dependency that runs `get_current_user` first, then checks the role.

```python
# Whole router (app/api/admin.py): every route below needs the admin role
router = APIRouter(prefix="/admin", dependencies=[Depends(require_role(UserRole.ADMIN))])

# One handler that also needs the admin object (cached per request, checked once)
async def create_invite(body: InviteCreate, admin: AdminUser) -> InviteCreated: ...
```

- **401 vs 403:** `401` = no or bad token, or a deleted / inactive user ("who are you?");
  `403` = valid user, role not allowed ("I know you, but no"). Both are generic messages
- **The role is read from the database on every request,** not from a token claim: the
  token only carries `sub`. Promoting, demoting or deactivating a user takes effect on
  their next request, with no token revocation needed. The cost is the user lookup that
  `get_current_user` does anyway
- **Ownership is separate from roles:** an admin has no special access to other users'
  postings or profiles; `/admin` only manages accounts and invites (see Ownership)
- **A new role** is a new `UserRole` member plus a migration that recreates the CHECK
  constraint; autogenerate doesn't see it (see [database.md](database.md#adding-a-status-value-autogenerate-sees-nothing))

### Admin endpoints

All need the admin role: `401` without a valid token, `403` for a non-admin. Lists are
paginated (`?limit=&offset=`, `Page[T]`), newest first.

| Endpoint | Success | Failures |
|---|---|---|
| `GET /admin/invites` | `200` + `Page[InviteRead]` | `422` bad pagination |
| `POST /admin/invites` | `201` + `InviteCreated` (plain `code`, shown once) | `409` email already registered, `422` `expires_in_days` outside 1–30 |
| `DELETE /admin/invites/{id}` | `204` | `404` unknown, `409` already used |
| `GET /admin/users` | `200` + `Page[UserRead]` | `422` bad pagination |
| `PATCH /admin/users/{id}` | `200` + `UserRead` | `404` unknown, `409` demoting or deactivating yourself |
| `DELETE /admin/users/{id}` | `204` | `404` unknown, `409` deleting yourself |

- **Invite status is derived** (`pending` / `used` / `expired`) by `InviteRead.status`, a
  `@computed_field`; used wins over expired. Older pending invites for the same email are
  kept: each code works until it's used or expires. Expired invites can be revoked, used
  ones can't (they record who joined)
- **`PATCH` is partial:** a field that's missing or `null` stays as it is (`UserUpdate`)
- **An admin can't demote, deactivate or delete themselves,** so the last admin can't lock
  everyone out by accident. Two admins demoting each other at the same moment can still
  both succeed (no locking); `make create-admin` recovers from that
- **Deleting a user:** their postings go with them (`ON DELETE CASCADE`); invites they
  created or used stay, with `created_by` / `used_by` set to NULL

### First admin: `make create-admin`

```bash
make create-admin EMAIL=you@example.com   # prompts for the password twice
```

- There is no HTTP way to become an admin without one: the first admin is created from
  the shell, so only someone with access to the database can do it
- Same validation as registration (`Email`, `Password` types via `TypeAdapter`)
- **An existing user is promoted:** role `admin`, reactivated, password replaced. That's
  also the recovery path for a locked-out or deactivated admin
- The password is prompted, not passed as an argument, so it stays out of shell history

## Ownership

User-owned tables have `user_id` (FK → `users`, `ON DELETE CASCADE`, indexed). Every
repository query on them filters by the caller's id, and the service turns "no row" into
`NotFound`:

```python
select(Posting).where(Posting.id == posting_id, Posting.user_id == user_id)
```

- **Another user's row answers `404`, not `403`:** the same response as an unknown id, so
  ids can't be probed
- **Not `session.get(Model, id)`:** it looks up by primary key only and would return
  another user's row
- Applies to `postings` now, `profiles` with the `/profile` step, and the `ask` agent's
  tools later (the user travels in the agent's deps)

## CPU-heavy calls in async handlers

argon2 is slow on purpose (tens of ms of CPU). Called directly in an `async def` handler,
it blocks the event loop, and every other request waits. Run it in a worker thread:

```python
password_hash = await run_in_threadpool(hash_password, body.password)
```

Node's `bcrypt` does the same internally (libuv thread pool).

---

## Passwords

- **argon2** via `pwdlib` (`PasswordHash.recommended()`), the modern successor to bcrypt:
  slow and memory-hard on purpose, so leaked hashes are expensive to brute-force
- The hash string carries its own salt and parameters (`$argon2id$v=19$m=...`), so it's
  one column (`users.password_hash`) and the same password hashes differently each time

## Access tokens (JWT)

- **HS256**, signed with `JWT_SECRET` (one shared secret; RS256 would only help if other
  services had to verify tokens without being able to sign them)
- Claims: `sub` = user id (string), `aud` = `"access"`, `exp` = now + `JWT_EXPIRES_MINUTES`
  (default 1 day)
- `decode_access_token` pins the algorithm list and checks signature, `exp` and `aud`.
  Every failure is a `jwt.InvalidTokenError` (subclasses: `ExpiredSignatureError`,
  `InvalidSignatureError`, `InvalidAudienceError`, ...)
- **Why `aud`:** any later token signed with the same secret for another purpose gets a
  different audience, so it can't be used to log in

## Invite codes

- `secrets.token_urlsafe(32)`: ~43 random URL-safe chars. `secrets`, never `random`
  (predictable, not for security)
- Stored as **SHA-256** (`invites.code_hash`), not argon2: the code is random and long, so
  it can't be guessed, and a deterministic hash allows `WHERE code_hash = ...` lookups
- The plain code is returned once, when the admin creates the invite

## Settings

| Env var | Default | Notes |
|---|---|---|
| `JWT_SECRET` | — (required) | Min 32 chars, `SecretStr`. Generate: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_EXPIRES_MINUTES` | `1440` | Access token lifetime |

`SecretStr` prints as `**********` (logs, reprs, tracebacks); read it with
`.get_secret_value()`.

---

## Gotchas

### `ValidationError: jwt_secret Field required` on `make test` / `make dev`
- **Cause:** `JWT_SECRET` is missing from your `.env` (`make install` only creates `.env`
  when it doesn't exist, so an older `.env` lacks new variables)
- **Fix:** add `JWT_SECRET=...` (see Settings). The `api` container gets it via
  `docker-compose.yml`, which reads the same `.env`

### `TypeError: Object of type UUID is not JSON serializable` when creating a token
- The payload is serialized with `json`, which doesn't know `uuid.UUID`. PyJWT also
  requires `sub` to be a string (non-strings fail on decode with `InvalidSubjectError`)
- **Fix:** `str(user_id)` when encoding, `uuid.UUID(payload["sub"])` when decoding
