# Errors

Most exceptions live in [src/disunity/errors.py](src/disunity/errors.py). A few model-specific ones
live alongside the models. All disunity exceptions derive from `disunity.errors.DisunityError`
(except `EmptyEmbedError`, a plain `Exception` in `embed.py`).

## `disunity.errors`

### `DisunityError(Exception)`
**Source:** [src/disunity/errors.py:1](src/disunity/errors.py:1)
Base class of every exception raised by disunity. Catch it to catch them all.

### `HTTPRequestError(status_code, error_message)`
**Source:** [src/disunity/errors.py:31](src/disunity/errors.py:31)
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
**Source:** [src/disunity/errors.py:58](src/disunity/errors.py:58)
A **successful** (2xx) response whose body is not valid JSON. `.status` is set, `.data` is the body
text, `.code` is `None`.

### `InvalidMethodUse(reason)`
**Source:** [src/disunity/errors.py:5](src/disunity/errors.py:5)
Raised when an API is used incorrectly:
- `ctx.followup(...)` before the interaction is acked ([context.py:260](src/disunity/models/context.py:260)).
- `ctx.check_user()` on a non-component interaction ([interaction.py:130](src/disunity/models/interaction.py:130)).
- Router: a sub command arrives for a base registered as a plain command, not via `@Package.sub`
  ([server.py:386](src/disunity/server.py:386)).

### `ComponentsV2Error(DisunityError, ValueError)`
**Source:** [src/disunity/errors.py:10](src/disunity/errors.py:10)
Invalid [Components V2](components.md#components-v2) layout, or an invalid mix of V2 and legacy message
fields. Also a `ValueError`, so `except ValueError` catches it. The message names the class and the rule
(e.g. "Section accepts 1 to 3 TextDisplay components, got 4"). Raised by:
- the constructors of the new component classes (limits, wrong child types, bad `accent_color`, ...), by
  the new `min_values`/`max_values` checks of `SelectMenu`, by `Label`, and by `Modal` for a
  `UserTextInput` without a label or (with a `Label`/`TextDisplay`) a bad component count, title or text total;
- `ctx.callback` / `ctx.followup` / `ctx.edit_original` / `Message.edit_as_webhook` / `edit_as_bot` when a V2
  message has `content` or `embeds`, a disallowed top-level component, more than 40 components in total (nested ones included), a `Container` without children or with more than 40,
  over 4000 characters of `TextDisplay` text, or an `attachment://` reference that can't be satisfied
  (`callback` can't upload at all; `followup` and `edit_original` with `attachments` need a matching
  `Attachment`);
- `ctx.callback(response_type=5, ...)` with V2 components;
- `Thumbnail`, `Label`, `MediaGalleryItem` or `SelectDefaultValue` passed as a top-level message
  component (even in legacy mode).

### `CommandNotFound(command)`
**Source:** [src/disunity/errors.py:14](src/disunity/errors.py:14)
No registered handler for the command (or `"base group sub"` for sub commands).

### `ComponentNotFound(component)`
**Source:** [src/disunity/errors.py:19](src/disunity/errors.py:19)
A component/modal `custom_id` prefix matches no registered `@Package.component`.

### `AutocompleteNotFound(command_name)`
**Source:** [src/disunity/errors.py:24](src/disunity/errors.py:24)
No registered `@Package.autocomplete` for the command.

## Model-local exceptions

### `MissingTokenError(func_name)`
**Source:** [src/disunity/models/message.py:18](src/disunity/models/message.py:18)
Raised by `Message.edit_as_bot` / `Message.delete_as_bot` when the server has no `bot_token`.

### `ExpiredInteractionError()`
**Source:** [src/disunity/models/message.py:23](src/disunity/models/message.py:23)
Raised by `Message.edit_as_webhook` when Discord returns error code `10015` (unknown webhook) or
`50027` (invalid webhook token) — i.e. the interaction token expired.

### `EmptyEmbedError(message)`
**Source:** [src/disunity/embed.py:4](src/disunity/embed.py:4)
Raised by `Embed.add_field` when `name` or `value` is `None` or an empty string.

## How handler exceptions are routed

`DisunityServer._invoke` ([server.py:450](src/disunity/server.py:450)) wraps every handler call
(commands, sub commands, components, autocomplete) in `try/except Exception` and calls
`server.error_handler(exc)` **inside the `except` block** (so `traceback.format_exc()` works).
`global_after_interaction` failures are routed the same way ([server.py:483](src/disunity/server.py:483)).
`global_after_interaction` also runs when the handler raised. The **default** `error_handler`
re-raises ([server.py:113](src/disunity/server.py:113)). Override it in a subclass to report instead:

```python
class MyServer(disunity.DisunityServer):
    def error_handler(self, exc):
        logging.exception("handler failed", exc_info=exc)
        # swallow instead of raising
```

If `error_handler` swallows the exception, the user gets `server.error_message` (ephemeral response, or
a followup for acked handlers; `None` disables it). A failing fallback followup is logged and does not
call `error_handler` again. See [server.md](server.md).

> Acked handlers run in background tasks (`_spawn`, [server.py:489](src/disunity/server.py:489)):
> exceptions there never reach the HTTP response (the deferral was already sent). Task exceptions that
> escape (e.g. the default raising `error_handler`) are logged ("Unhandled exception in background
> interaction task") rather than silently lost; still prefer a non-raising `error_handler` for acked
> handlers.
