# Server & app lifecycle — `DisunityServer`

Defined in [src/disunity/server.py](src/disunity/server.py). `DisunityServer` subclasses
`quart.Quart`, so every Quart method/decorator (`before_serving`, `after_serving`, `run`, `route`,
the ASGI app itself, etc.) is available on the instance.

---

## `DisunityServer(public_key, client_secret, client_id, bot_token=None)`

**Source:** [src/disunity/server.py:60](src/disunity/server.py:60)

Constructs the interactions web server, registers the `POST /interactions` route and an
`after_serving` hook that closes the shared HTTP session.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `public_key` | `str` | — (required) | Application public key (hex) from the Discord developer portal. Used to build a `nacl.signing.VerifyKey` for request-signature verification. |
| `client_secret` | `str` | — (required) | Client secret; used to mint OAuth2 `client_credentials` bearer tokens for outgoing API calls when no `bot_token` is set. |
| `client_id` | `int` | — (required) | Application ID; used in webhook URLs and as the OAuth2 client id. |
| `bot_token` | `str \| None` | `None` | Bot token. If provided, outgoing Discord requests authenticate as `Bot <token>` instead of bearer credentials. Required only for non-interaction API usage (e.g. `Message.edit_as_bot`). |

Sets `self.config["CLIENT_PUBLIC_KEY" | "CLIENT_SECRET" | "CLIENT_ID" | "BOT_TOKEN"]`.

Class attributes you can override (subclass or assign on the instance):

| Attribute | Default | Meaning |
|-----------|---------|---------|
| `max_rate_limit_retries` | `3` | Retries of a request that got HTTP 429. |
| `max_rate_limit_wait` | `30.0` | Longest `retry_after` (s) that is waited out instead of raising. |
| `http_timeout` | `60.0` | Total timeout (s) of one outgoing request. |
| `late_response_warning` | `2.5` | Warn when the initial response is ready this many seconds after Discord created the interaction ([server.py:403](src/disunity/server.py:403)). |

```python
server = disunity.DisunityServer(
    public_key="abc123...",
    client_secret="shhh",
    client_id=123456789012345678,
)
```

---

## Package loading

### `load_package(package_path)`

**Source:** [src/disunity/server.py:98](src/disunity/server.py:98)

`importlib.import_module(package_path)`, then fetches the module-level `setup` attribute and calls
`setup(self)`. The module **must** define a top-level `setup(app)` function or this raises
`AttributeError`.

```python
server.load_package("packages.general")  # imports packages/general.py, calls its setup(server)
```

### `register_package(package_class)`

**Source:** [src/disunity/server.py:103](src/disunity/server.py:103)

Registers an **instantiated** package. Stores it keyed by the instance's class name, calls
`package_class.unpack()` and adds each handler to the cache.

```python
def setup(app):
    app.register_package(General(app))   # pass an instance
```

> The dict key is the class name, so two packages with the same class name overwrite each other in
> `get_package`. Handler routing is unaffected (it goes through the cache by command/component name).
> Registering the same command/component/autocomplete name twice **logs a warning**; the last one wins.

### `setup(app)` convention

`load_package` requires each package module to expose `def setup(app): ...`; the conventional body
is `app.register_package(YourPackage(app))`.

> **Do not create aiohttp sessions or touch the event loop in a sync `setup`** when `load_package` is
> called from a sync `before_serving` — see [gotchas.md](gotchas.md) #11.

### `get_package(package_name)` / `get_package_names()`

**Source:** [src/disunity/server.py:92](src/disunity/server.py:92), [src/disunity/server.py:95](src/disunity/server.py:95)

- `get_package(package_name: str)` → the stored package instance or `None` (key = class name).
- `get_package_names()` → `list[str]` of registered class names.

---

## `cache` property

**Source:** [src/disunity/server.py:88](src/disunity/server.py:88)

Read-only access to the internal `ApplicationCache` ([src/disunity/cache.py:14](src/disunity/cache.py:14)),
holding `commands`, `components`, `autocompletes`. Rarely touched directly.

- `commands` is keyed by command **name**; the value is a `Command` or a `CacheableSubCommand`
  (all sub commands/groups of that name).
- `components` is keyed by component **name** (the part of `custom_id` before the first `-`).
- `autocompletes` is keyed by command name.

---

## Outgoing HTTP

### `make_https_request(method, url, headers=None, payload=None, files=None)`

**Source:** [src/disunity/server.py:199](src/disunity/server.py:199)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `method` | `str` | — | `GET` / `PUT` / `PATCH` / `DELETE` / `POST`. |
| `url` | `str` | — | If it does **not** start with `https://` / `http://`, it is prefixed with `https://discord.com/api/v10/`. Pass Discord paths relative, e.g. `"webhooks/{id}/{token}"`. |
| `headers` | `dict \| None` | `None` | If `None` and the URL is the Discord API: `Authorization: Bot <token>` when a `bot_token` is set, else bearer client credentials via `await self.auth()`. If `None` and the URL is **any other host**, **no** auth headers are sent ([server.py:276](src/disunity/server.py:276)). |
| `payload` | `dict \| list \| None` | `None` | JSON body. With `files`, sent as a `payload_json` multipart field. |
| `files` | `list[dict] \| None` | `None` | List of `{"id", "filename", "content"}`; sent as multipart `files[<id>]`. |

The `override_checks` parameter **no longer exists**.

**Behavior:**
- Uses one **shared** `aiohttp.ClientSession` (created lazily on the running loop, timeout
  `http_timeout`), closed by the `after_serving` hook `close_http_session()`
  ([server.py:154](src/disunity/server.py:154), [server.py:163](src/disunity/server.py:163)).
- **429 handling:** retried up to `max_rate_limit_retries` times, sleeping `retry_after` (JSON body or
  `Retry-After` header) when it is `<= max_rate_limit_wait`; otherwise raises.
- Non-2xx → `errors.HTTPRequestError` (has `.status`, `.code`, `.data`).
- Empty body (e.g. 204) → returns `None`. A 2xx body that isn't JSON → `errors.ResponseDecodeError`.
- Otherwise returns the decoded JSON.

Used internally by `Context.followup` and the `Message.edit_*` / `delete_*` methods.

### `await server.auth() -> dict`

**Source:** [src/disunity/server.py:189](src/disunity/server.py:189)

**Async.** Returns `{"Authorization": "Bearer <client credentials token>"}`, refreshing the token
(under a lock) once half of its `expires_in` has elapsed.

---

## Global hooks (override in a subclass)

### `global_check(context) -> bool | dict`
**Source:** [src/disunity/server.py:120](src/disunity/server.py:120)
Runs **before** every command, component and modal-submit handler (not autocomplete).
- `True` (strictly, `check != True`) → proceed. **(Default.)**
- A `dict` containing a `"type"` key → returned to Discord as the response; handler skipped.
- Anything else → handler skipped and the interaction is acknowledged *silently* where possible:
  components (and modal submits from a message) get `{"type": 6}`; **commands** get a bare PONG
  (`{"type": 1}`), which Discord shows as "interaction failed" ([server.py:435](src/disunity/server.py:435)).

### `global_before_interaction(context)`
**Source:** [src/disunity/server.py:135](src/disunity/server.py:135)
`async`, called after a passing `global_check`, before the handler (also before the component-timeout
check). Default no-op.

### `global_after_interaction(context)`
**Source:** [src/disunity/server.py:143](src/disunity/server.py:143)
`async`, runs **in the background** after the handler, **also when the handler raised**, and also for
timed-out components. Never called for autocomplete. For acked handlers it runs right after the
handler inside the same background task ([server.py:452](src/disunity/server.py:452)); for non-ack
handlers it is spawned after the handler returns.

### `error_handler(exc)`
**Source:** [src/disunity/server.py:110](src/disunity/server.py:110)
Default `raise exc`. Called with every exception from a handler **and** from `global_after_interaction`
([server.py:445](src/disunity/server.py:445), [server.py:458](src/disunity/server.py:458)), **always
inside the `except` block**, so `traceback.format_exc()` works. Override to log/report instead of raising.
For a non-ack handler: the default raising `error_handler` propagates (HTTP 500); if yours swallows
the error, the handler result is `None` and a non-dict warning is logged (Discord sees an invalid response).

---

## The `/interactions` router

**Source:** `interactions()` [src/disunity/server.py:301](src/disunity/server.py:301),
`dispatch()` [src/disunity/server.py:311](src/disunity/server.py:311)

1. `verify(request)` ([server.py:285](src/disunity/server.py:285)) — checks `X-Signature-Ed25519` /
   `X-Signature-Timestamp`; aborts `401` on missing/invalid signature. Invalid JSON → `400`.
2. `dispatch(received)` branches on `received["type"]` (`utils.InteractionTypes`):
   - **`PING` (1):** `{"type": 1}`.
   - **`APPLICATION_COMMAND` (2):** `_resolve_command` ([server.py:366](src/disunity/server.py:366))
     finds the command / sub command / group sub command. See [subcommands.md](subcommands.md).
   - **`MESSAGE_COMPONENT` (3)** and **`MODAL_SUBMIT` (5):** component looked up by
     `custom_id.split("-")[0]`; `ComponentNotFound` if none.
   - **`APPLICATION_COMMAND_AUTOCOMPLETE` (4):** handler looked up by command name, result wrapped as
     `{"type": 8, "data": {"choices": choices[:25]}}` (non-list → `[]`); no global hooks.
   - anything else → `400`.
3. Builds `Context`, runs `global_check`, `global_before_interaction`.
4. If the handler is a `Component` and `is_expired(ctx)` → response
   `{"type": 4, "data": {"content": "This component has timed out.", "flags": 64}}`
   (`TIMED_OUT_RESPONSE`, [server.py:29](src/disunity/server.py:29)); the handler does **not** run;
   `global_after_interaction` still runs.
5. Ack-or-respond (below).

### Ack / defer mechanics

```text
if handler.ack:        # requires_ack=True (commands, sub commands, components, modal submits)
    ctx.acked = True; ctx.deferred_at = now
    run handler (+ global_after_interaction) as a background task; return the deferred response
else:
    response = await handler(ctx); spawn global_after_interaction; return response
```

Deferred response ([server.py:419](src/disunity/server.py:419)):
- Message component, or modal submit **that came from a message** (`received["message"]` present):
  `{"type": 6}` (`DEFERRED_UPDATE_MESSAGE`).
- Otherwise (commands, modal submit from a slash command): `{"type": 5}`
  (`DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE`).
- With `requires_ephemeral=True`, `"data": {"flags": 64}` is added — `{"type": 5, "data": {"flags": 64}}`
  for commands. (For type 6 Discord ignores the flag; followups decide their own visibility.)

After deferring, respond with `ctx.followup(...)`; the handler's return value is ignored. Background
tasks are kept referenced and unhandled exceptions are logged ([server.py:464](src/disunity/server.py:464)).
Non-ack handlers that return a non-dict log a warning.

### Late response warning

`_warn_if_late` ([server.py:405](src/disunity/server.py:405)) logs a warning if the initial response
(or deferral) is ready more than `late_response_warning` (2.5s) after the interaction's creation time
(derived from its snowflake), including `ctx.timing_summary()`.

---

## Running

`DisunityServer` is an ASGI app (Quart). `server.run()` starts Quart's dev server. For production,
serve the app object with an ASGI server, e.g. `hypercorn main:server` or `uvicorn main:server`.
Use an **async** `@server.before_serving` hook to load packages (see [gotchas.md](gotchas.md) #11).
