# Server & app lifecycle — `DisunityServer`

Defined in [src/disunity/server.py](src/disunity/server.py). `DisunityServer` subclasses
`quart.Quart`, so every Quart method/decorator (`before_serving`, `after_serving`, `run`, `route`,
the ASGI app itself, etc.) is available on the instance.

---

## `DisunityServer(public_key, client_secret, client_id, bot_token=None)`

**Source:** [src/disunity/server.py:63](src/disunity/server.py:63)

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
| `error_message` | `"Something went wrong. Please try again later."` | Ephemeral message sent to the user when a handler raised and `error_handler` swallowed the exception; `None` disables it. See `error_handler` ([server.py:59](src/disunity/server.py:59)). |
| `late_response_warning` | `2.5` | Warn when the initial response is ready this many seconds after Discord created the interaction ([server.py:408](src/disunity/server.py:408)). |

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

**Source:** [src/disunity/server.py:101](src/disunity/server.py:101)

`importlib.import_module(package_path)`, then fetches the module-level `setup` attribute and calls
`setup(self)`. The module **must** define a top-level `setup(app)` function or this raises
`AttributeError`.

```python
server.load_package("packages.general")  # imports packages/general.py, calls its setup(server)
```

### `register_package(package_class)`

**Source:** [src/disunity/server.py:106](src/disunity/server.py:106)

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

**Source:** [src/disunity/server.py:95](src/disunity/server.py:95), [src/disunity/server.py:98](src/disunity/server.py:98)

- `get_package(package_name: str)` → the stored package instance or `None` (key = class name).
- `get_package_names()` → `list[str]` of registered class names.

---

## `cache` property

**Source:** [src/disunity/server.py:91](src/disunity/server.py:91)

Read-only access to the internal `ApplicationCache` ([src/disunity/cache.py:14](src/disunity/cache.py:14)),
holding `commands`, `components`, `autocompletes`. Rarely touched directly.

- `commands` is keyed by command **name**; the value is a `Command` or a `CacheableSubCommand`
  (all sub commands/groups of that name).
- `components` is keyed by component **name** (the part of `custom_id` before the first `-`, see `utils.parse_custom_id`).
- `autocompletes` is keyed by command name.

---

## Outgoing HTTP

### `make_https_request(method, url, headers=None, payload=None, files=None)`

**Source:** [src/disunity/server.py:202](src/disunity/server.py:202)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `method` | `str` | — | `GET` / `PUT` / `PATCH` / `DELETE` / `POST`. |
| `url` | `str` | — | If it does **not** start with `https://` / `http://`, it is prefixed with `https://discord.com/api/v10/`. Pass Discord paths relative, e.g. `"webhooks/{id}/{token}"`. |
| `headers` | `dict \| None` | `None` | If `None` and the URL is the Discord API: `Authorization: Bot <token>` when a `bot_token` is set, else bearer client credentials via `await self.auth()`. If `None` and the URL is **any other host**, **no** auth headers are sent ([server.py:279](src/disunity/server.py:279)). |
| `payload` | `dict \| list \| None` | `None` | JSON body. With `files`, sent as a `payload_json` multipart field. |
| `files` | `list[dict] \| None` | `None` | List of `{"id", "filename", "content"}`; sent as multipart `files[<id>]`. |

The `override_checks` parameter **no longer exists**.

**Behavior:**
- Uses one **shared** `aiohttp.ClientSession` (created lazily on the running loop, timeout
  `http_timeout`), closed by the `after_serving` hook `close_http_session()`
  ([server.py:157](src/disunity/server.py:157), [server.py:166](src/disunity/server.py:166)).
- **429 handling:** retried up to `max_rate_limit_retries` times, sleeping `retry_after` (JSON body or
  `Retry-After` header) when it is `<= max_rate_limit_wait`; otherwise raises.
- Non-2xx → `errors.HTTPRequestError` (has `.status`, `.code`, `.data`).
- Empty body (e.g. 204) → returns `None`. A 2xx body that isn't JSON → `errors.ResponseDecodeError`.
- Otherwise returns the decoded JSON.

Used internally by `Context.followup` and the `Message.edit_*` / `delete_*` methods.

### `await server.auth() -> dict`

**Source:** [src/disunity/server.py:192](src/disunity/server.py:192)

**Async.** Returns `{"Authorization": "Bearer <client credentials token>"}`, refreshing the token
(under a lock) once half of its `expires_in` has elapsed.

---

## Global hooks (override in a subclass)

### `global_check(context) -> bool | dict`
**Source:** [src/disunity/server.py:123](src/disunity/server.py:123)
Runs **before** every command, component and modal-submit handler (not autocomplete).
- `True` (strictly, `check != True`) → proceed. **(Default.)**
- A `dict` containing a `"type"` key → returned to Discord as the response; handler skipped.
- Anything else → handler skipped and the interaction is acknowledged *silently* where possible:
  components (and modal submits from a message) get `{"type": 6}`; **commands** get a bare PONG
  (`{"type": 1}`), which Discord shows as "interaction failed" ([server.py:440](src/disunity/server.py:440)).

### `global_before_interaction(context)`
**Source:** [src/disunity/server.py:138](src/disunity/server.py:138)
`async`, called after a passing `global_check`, before the handler (also before the component-timeout
check). Default no-op.

### `global_after_interaction(context)`
**Source:** [src/disunity/server.py:146](src/disunity/server.py:146)
`async`, runs **in the background** after the handler, **also when the handler raised**, and also for
timed-out components. Never called for autocomplete. For acked handlers it runs right after the
handler inside the same background task ([server.py:470](src/disunity/server.py:470)); for non-ack
handlers it is spawned after the handler returns.

### `error_handler(exc)`
**Source:** [src/disunity/server.py:113](src/disunity/server.py:113)
Default `raise exc`. Called with every exception from a handler **and** from `global_after_interaction`
([server.py:450](src/disunity/server.py:450), [server.py:483](src/disunity/server.py:483)), **always
inside the `except` block**, so `traceback.format_exc()` works. Override to log/report instead of raising.
For a non-ack handler: the default raising `error_handler` propagates (HTTP 500) and nothing else
happens. If yours swallows the error, the user gets the **fallback message** (below) instead of
"interaction failed".

### `error_message` (fallback when a handler crashed)
**Source:** [src/disunity/server.py:59](src/disunity/server.py:59), `_invoke` [server.py:450](src/disunity/server.py:450),
`_error_response` [server.py:462](src/disunity/server.py:462), `_run_deferred` [server.py:470](src/disunity/server.py:470)

`_invoke` returns `(result, raised)`: `raised` is `True` when the handler raised and `error_handler`
did **not** re-raise. Then, if `error_message` is not `None`:
- **Non-ack commands / components / modal submits:** the response is
  `{"type": 4, "data": {"content": error_message, "flags": 64}}` (ephemeral).
- **Acked handlers:** `await ctx.followup(error_message, ephemeral=True)` is sent after the handler. It is skipped when the exception means the token is dead (`ExpiredInteractionError`, or `HTTPRequestError` with code 10015/50027), since that followup would fail too.
  If that followup itself fails it is logged with `log.exception` ("Could not send the error message
  ...") and `error_handler` is **not** called again. `global_after_interaction` still runs afterwards.
- **Autocomplete:** unchanged (empty choices).

With `error_message = None`, or when `error_handler` re-raises (the default), there is no fallback and
behavior is as before. The "returned ... instead of an interaction response" warning is only logged for
a handler that returned a non-dict **without** raising.

---

## The `/interactions` router

**Source:** `interactions()` [src/disunity/server.py:304](src/disunity/server.py:304),
`dispatch()` [src/disunity/server.py:314](src/disunity/server.py:314)

1. `verify(request)` ([server.py:288](src/disunity/server.py:288)) — checks `X-Signature-Ed25519` /
   `X-Signature-Timestamp`; aborts `401` on missing/invalid signature. Invalid JSON → `400`.
2. `dispatch(received)` branches on `received["type"]` (`utils.InteractionTypes`):
   - **`PING` (1):** `{"type": 1}`.
   - **`APPLICATION_COMMAND` (2):** `_resolve_command` ([server.py:371](src/disunity/server.py:371))
     finds the command / sub command / group sub command. See [subcommands.md](subcommands.md).
   - **`MESSAGE_COMPONENT` (3)** and **`MODAL_SUBMIT` (5):** component looked up by
     `utils.parse_custom_id(custom_id)[0]` (the part before the first `-`); `ComponentNotFound` if none.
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

Deferred response ([server.py:424](src/disunity/server.py:424)):
- Message component, or modal submit **that came from a message** (`received["message"]` present):
  `{"type": 6}` (`DEFERRED_UPDATE_MESSAGE`).
- Otherwise (commands, modal submit from a slash command): `{"type": 5}`
  (`DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE`).
- With `requires_ephemeral=True`, `"data": {"flags": 64}` is added — `{"type": 5, "data": {"flags": 64}}`
  for commands. (For type 6 Discord ignores the flag; followups decide their own visibility.)

After deferring, respond with `ctx.followup(...)`; the handler's return value is ignored. Background
tasks are kept referenced and unhandled exceptions are logged ([server.py:489](src/disunity/server.py:489)).
Non-ack handlers that return a non-dict (without raising) log a warning.

### Late response warning

`_warn_if_late` ([server.py:410](src/disunity/server.py:410)) logs a warning if the initial response
(or deferral) is ready more than `late_response_warning` (2.5s) after the interaction's creation time
(derived from its snowflake), including `ctx.timing_summary()`.

---

## Running

`DisunityServer` is an ASGI app (Quart). `server.run()` starts Quart's dev server. For production,
serve the app object with an ASGI server, e.g. `hypercorn main:server` or `uvicorn main:server`.
Use an **async** `@server.before_serving` hook to load packages (see [gotchas.md](gotchas.md) #11).
