# Errors

Most exceptions live in [src/disunity/errors.py](src/disunity/errors.py). A few model-specific ones
live alongside the models. All disunity exceptions derive from `disunity.errors.DisunityError`
(except `EmptyEmbedError`, a plain `Exception` in `embed.py`).

## `disunity.errors`

### `DisunityError(Exception)`
**Source:** [src/disunity/errors.py:1](src/disunity/errors.py:1)
Base class of every exception raised by disunity. Catch it to catch them all.

### `HTTPRequestError(status_code, error_message)`
**Source:** [src/disunity/errors.py:27](src/disunity/errors.py:27)
Raised by `DisunityServer.make_https_request` on a non-`2xx` response (after 429 retries).
Attributes:
- `.status` (`int`) — HTTP status.
- `.data` — decoded JSON body (`dict`), or the raw text if it wasn't JSON, or `None`.
- `.code` (`int | None`) — Discord JSON error code when `data` is a dict with `"code"`
  (e.g. `10015` Unknown Webhook, `50027` Invalid Webhook Token).

`str(exc)` format is unchanged and stable: `f"HTTP request returned with status {status}: {data}"`
(so matching on e.g. `"'code': 10015"` still works; prefer `exc.code`). This is what you catch around
`followup` / `Message.edit_*`.

### `ResponseDecodeError(HTTPRequestError)`
**Source:** [src/disunity/errors.py:54](src/disunity/errors.py:54)
A **successful** (2xx) response whose body is not valid JSON. `.status` is set, `.data` is the body
text, `.code` is `None`.

### `InvalidMethodUse(reason)`
**Source:** [src/disunity/errors.py:5](src/disunity/errors.py:5)
Raised when an API is used incorrectly:
- `ctx.followup(...)` before the interaction is acked ([context.py:157](src/disunity/models/context.py:157)).
- `ctx.check_user()` on a non-component interaction ([interaction.py:117](src/disunity/models/interaction.py:117)).
- Router: a sub command arrives for a base registered as a plain command, not via `@Package.sub`
  ([server.py:381](src/disunity/server.py:381)).

### `CommandNotFound(command)`
**Source:** [src/disunity/errors.py:10](src/disunity/errors.py:10)
No registered handler for the command (or `"base group sub"` for sub commands).

### `ComponentNotFound(component)`
**Source:** [src/disunity/errors.py:15](src/disunity/errors.py:15)
A component/modal `custom_id` prefix matches no registered `@Package.component`.

### `AutocompleteNotFound(command_name)`
**Source:** [src/disunity/errors.py:20](src/disunity/errors.py:20)
No registered `@Package.autocomplete` for the command.

## Model-local exceptions

### `MissingTokenError(func_name)`
**Source:** [src/disunity/models/message.py:9](src/disunity/models/message.py:9)
Raised by `Message.edit_as_bot` / `Message.delete_as_bot` when the server has no `bot_token`.

### `ExpiredInteractionError()`
**Source:** [src/disunity/models/message.py:14](src/disunity/models/message.py:14)
Raised by `Message.edit_as_webhook` when Discord returns error code `10015` (unknown webhook) or
`50027` (invalid webhook token) — i.e. the interaction token expired.

### `EmptyEmbedError(message)`
**Source:** [src/disunity/embed.py:4](src/disunity/embed.py:4)
Raised by `Embed.add_field` when `name` or `value` is `None` or an empty string.

## How handler exceptions are routed

`DisunityServer._invoke` ([server.py:445](src/disunity/server.py:445)) wraps every handler call
(commands, sub commands, components, autocomplete) in `try/except Exception` and calls
`server.error_handler(exc)` **inside the `except` block** (so `traceback.format_exc()` works).
`global_after_interaction` failures are routed the same way ([server.py:458](src/disunity/server.py:458)).
`global_after_interaction` also runs when the handler raised. The **default** `error_handler`
re-raises ([server.py:110](src/disunity/server.py:110)). Override it in a subclass to report instead:

```python
class MyServer(disunity.DisunityServer):
    def error_handler(self, exc):
        logging.exception("handler failed", exc_info=exc)
        # swallow instead of raising
```

> Acked handlers run in background tasks (`_spawn`, [server.py:464](src/disunity/server.py:464)):
> exceptions there never reach the HTTP response (the deferral was already sent). Task exceptions that
> escape (e.g. the default raising `error_handler`) are logged ("Unhandled exception in background
> interaction task") rather than silently lost; still prefer a non-raising `error_handler` for acked
> handlers.
