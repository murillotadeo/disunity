# disunity — Agent Reference

> **Audience:** an AI coding agent grounding edits in a project that uses `disunity`.
> Every entry is sourced from the repo source at version 0.3.0. Anything not verifiable
> from source is marked **UNVERIFIED**.

## Version

- **Version:** `0.3.0` — `disunity.__version__` ([src/disunity/__init__.py:1](src/disunity/__init__.py:1)).
  `pyproject.toml` reads it dynamically (`version = { attr = "disunity.__version__" }`);
  `disunity.utils.__version__` re-exports it ([src/disunity/utils.py:3](src/disunity/utils.py:3)).
- **Python:** requires `>=3.10`.
- **Runtime deps** (real `[project].dependencies`): `quart>=0.20`, `aiohttp>=3.9`, `PyNaCl>=1.5`.
  `requests` is no longer used. Dev extra: `pip install -e .[dev]` (pytest, pytest-asyncio).
- `quart.flask_patch` is gone: in handlers/hooks use `from quart import request`.

## What disunity is

`disunity` is a Discord **interactions** framework built on a [Quart](https://quart.palletsprojects.com/)
(async Flask) web server. It does **not** use a gateway/websocket. Discord POSTs interaction
payloads to a single `/interactions` HTTP endpoint; the server verifies the Ed25519 signature,
routes the payload to a handler you registered, and returns a JSON response. Handlers are grouped
into **Packages** (classes) and declared with decorators (`@Package.command`, `@Package.component`,
`@Package.sub`, `@Package.autocomplete`). A `Context` object wraps each interaction and is how you
respond (`ctx.callback`, `ctx.followup`, `ctx.modal_response`).

## Doc map

| File | Covers |
|------|--------|
| [server.md](server.md) | `DisunityServer` — construction, `register_package`, `load_package` / `setup(app)` convention, `make_https_request`, the `global_*` hooks, the `/interactions` router, ack/defer behavior. |
| [packages.md](packages.md) | `Package` base class, `unpack()`, and the four decorators with **every** parameter (incl. positional booleans, `timeout`). |
| [commands.md](commands.md) | Declaring slash commands, reading options via `ctx.options`, autocomplete. |
| [subcommands.md](subcommands.md) | `SubOption`, `@Package.sub`, groups, and how subcommands route. |
| [components.md](components.md) | Buttons, select menus, action rows, modals, text inputs, styles. `custom_id` matching + timeout. **Components V2** (0.3.0): `TextDisplay`, `Section`, `Thumbnail`, `MediaGallery`, `File`, `Separator`, `Container`, user/role/mentionable/channel selects, `Label` for modals, `attachment://`. |
| [context.md](context.md) | `Context` / `Interaction` — `callback`, `followup`, `edit_original`, `modal_response`, all attributes, `modal_value` / `modal_select_values`, `check_user`; the `components_v2` rules of each send method. |
| [models.md](models.md) | `User`, `Member`, `Message` (`flags`, `is_components_v2`), `Attachment`, `Embed`. |
| [errors.md](errors.md) | Exception types and when they raise (incl. `ComponentsV2Error`). |
| [utils.md](utils.md) | `InteractionTypes`, `InteractionCallbackTypes`, `MessageFlags`, avatar helpers. |
| [gotchas.md](gotchas.md) | **Read this.** Non-obvious invariants: when ack is mandatory, `response_type` meanings, `custom_id` naming rules, timeout semantics, token lifetimes / Unknown Webhook (10015) retries, sync `before_serving` runs in a thread, async footguns, **Components V2 rules and what is still UNVERIFIED** (#13). |

## Public import surface

Top-level (`disunity/__init__.py`): `utils`, `Embed`, `SubOption`, `Message`, `Attachment`,
`Package`, `DisunityServer`, `__version__`. ([src/disunity/__init__.py:1](src/disunity/__init__.py:1))

`disunity.models` re-exports: `ActionRow`, `Button`, `ButtonStyles`, `MenuOption`, `Modal`,
`SelectMenu`, `SelectMenuOption`, `TextInputStyles`, `UserTextInput`, `Context`, `Member`,
`Message`, `User`, `Attachment`, plus the Components V2 classes `TextDisplay`, `Section`, `Thumbnail`,
`MediaGallery`, `MediaGalleryItem`, `File`, `Separator`, `SeparatorSpacing`, `Container`, `Label`,
`SelectDefaultValue`, `UserSelect`, `RoleSelect`, `MentionableSelect`, `ChannelSelect`, `ComponentTypes`. ([src/disunity/models/__init__.py:1](src/disunity/models/__init__.py:1))

Exceptions: `disunity.errors` (base class `DisunityError`); `ExpiredInteractionError` / `MissingTokenError` live in `disunity.models.message`; `EmptyEmbedError` in `disunity.embed`.

Note: `Context` is **not** exported from the top-level `disunity` package; import it from
`disunity.models` or `disunity.models.context`. It is rarely constructed by user code (the server
builds it) — you typically only need it as a type hint.

## Quick start

A minimal bot is two pieces: the server, and one or more packages loaded into it.

### `main.py`

```python
import pathlib
import disunity

# public_key, client_secret and client_id are REQUIRED.
server = disunity.DisunityServer(
    public_key="<APPLICATION_PUBLIC_KEY>",   # hex string from the Discord dev portal
    client_secret="<CLIENT_SECRET>",
    client_id=123456789012345678,            # int
    bot_token=None,                          # optional; only needed for non-interaction API calls
)

@server.before_serving
async def load_packages():
    for module in [f"{f.parent}.{f.stem}"
                   for f in pathlib.Path("packages").glob("*.py")]:
        server.load_package(module)          # imports the module and calls its setup(server)

if __name__ == "__main__":
    server.run()  # Quart dev server; for production serve `main:server` with an ASGI server (hypercorn/uvicorn)
```

### `packages/general.py`

```python
from disunity import package          # disunity.package module
from disunity.models import Context    # for type hints only

class General(package.Package):
    def __init__(self, app):
        self.app = app

    @package.Package.command("ping")     # requires_ack=False, requires_ephemeral=False
    async def ping(self, ctx: Context):
        return await ctx.callback("Pong!")

def setup(app):                          # REQUIRED entry point; called by load_package
    app.register_package(General(app))
```

Discord must be configured to POST to `https://<your-host>/interactions`. The server only listens
on that one route. See [server.md](server.md) for the request lifecycle.

## The single most important invariant

A handler responds in **exactly one** of two ways, decided by the decorator's `requires_ack`:

- **`requires_ack=False` (default):** the handler must **`return`** a response dict, almost always
  by `return await ctx.callback(...)` (or `return await ctx.modal_response(...)`, or a raw dict).
  The returned dict is what the server sends back to Discord. Do **not** call `ctx.followup`.
- **`requires_ack=True`:** the server **immediately** sends a "deferred" (thinking…) response and
  runs your handler as a background `asyncio` task (`requires_ephemeral=True` makes the deferral ephemeral). Inside the handler you must use
  **`await ctx.followup(...)`** to send the real message. The handler's return value is **discarded**.
  Calling `ctx.callback` here does nothing useful.

Getting this wrong is the most common failure. Full details in [gotchas.md](gotchas.md).
