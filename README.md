# disunity

Python framework for Discord interactions using a web server (Quart). Version 0.2.0, Python >= 3.10.

# Installation

`pip install disunity`

Dependencies (`quart`, `aiohttp`, `PyNaCl`) are installed automatically.

# Introduction to Disunity

The constructor needs the application's public key, client secret, client id and (optionally) a bot token:

```python
import disunity

server = disunity.DisunityServer(
    public_key="<APPLICATION_PUBLIC_KEY>",
    client_secret="<CLIENT_SECRET>",
    client_id=123456789012345678,
    bot_token=None,  # only needed for non-interaction API calls
)

if __name__ == "__main__":
    server.run()  # development server
```

Using packages (use an `async` hook: sync `before_serving` hooks run in a worker thread):

```python
import pathlib
import disunity

server = disunity.DisunityServer(public_key="...", client_secret="...", client_id=123456789012345678)

@server.before_serving
async def load_packages():
    for f in pathlib.Path("packages").glob("*.py"):
        server.load_package(f"{f.parent}.{f.stem}")
```

# Running in production

`DisunityServer` is an ASGI app. Serve it with an ASGI server, for example:

```
hypercorn main:server
uvicorn main:server
```

# Setting up a package

```python
from disunity import package

class FirstPackage(package.Package):
    def __init__(self, app):
        self.app = app

    @package.Package.command("ping")
    async def ping(self, ctx):
        return await ctx.callback("Pong!")

def setup(app):
    app.register_package(FirstPackage(app))
```

# Documentation

Agent-oriented reference docs live in [docs/](docs/index.md).

# Tests

```
pip install -e .[dev]
pytest
```

# Disclaimer

This will require that you already have hosting service for the server to run on as well as a domain to host the server on.

# Side note

The server will receive interactions at the `/interactions` endpoint of your server, e.g. `https://example.com/interactions`. Once you run the server, put that URL into the "Interactions Endpoint URL" of your app in the Discord developer portal.

# Releasing

1. Bump `__version__` in `src/disunity/__init__.py` and update the changelog below.
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.

Pushing a `v*` tag runs `.github/workflows/publish.yml`, which checks that the tag matches `__version__`, runs the tests, builds the package and publishes it to PyPI using trusted publishing (no token).

One-time setup:
- On PyPI, add a trusted publisher for this project: GitHub owner `murillotadeo`, repository `disunity`, workflow `publish.yml`, environment `pypi`.
- In the GitHub repository settings, create an environment named `pypi`.

# Changelog

## 0.2.0

### Fixed
- `requires_ephemeral=True` on acked commands and sub commands no longer crashes (response `{"type": 5, "data": {"flags": 64}}`).
- Several `@Package.sub` decorators for the same base command and group no longer overwrite each other.
- Component `timeout` is now enforced for `requires_ack=True` components and modal submits; timed-out interactions get an ephemeral "This component has timed out." and the handler does not run. The timeout is measured from the component message's creation time.
- Modal submits honor `requires_ack` (type 6 when the modal came from a message, else type 5).
- `UserTextInput` `placeholder`, `min_length` and `value` can be combined.
- Link buttons no longer send `custom_id`; select option values are sent as `str`; empty descriptions/placeholders are omitted.
- `Message.edit_as_webhook` / `edit_as_bot` send only the provided fields; `edit_as_webhook` raises `ExpiredInteractionError` on 10015/50027 and re-raises other `HTTPRequestError`s instead of ignoring them.
- `Member.server_avatar_url` uses the guild avatar URL.
- `User.mention` is `<@id>`, `User.username` drops `#0`, default avatar uses the correct formula for new usernames.
- `check_user()` returns `False` when there is no author; `invoked_by` on components comes from `message.interaction_metadata` (fallback `message.interaction`).
- `global_after_interaction` also runs when the handler raised; `error_handler` is always called inside the `except` block and also receives errors from `global_after_interaction`.
- Background tasks are referenced and their exceptions logged.

### Added
- `ctx.options` works for autocomplete; `ctx.focused_option`, `ctx.sub_command`, `ctx.sub_command_group`, `ctx.guild_id`, `ctx.created_at`, `ctx.app`.
- `ctx.modal_value(custom_id)`; `modal_values` is flattened (Label type 18 and action rows).
- `allowed_mentions` parameter on `ctx.callback` / `ctx.followup`; `User.display_name`.
- Autocomplete choices are truncated to 25.
- Errors: base class `DisunityError`, `HTTPRequestError.status/.code/.data`, `ResponseDecodeError`.
- `make_https_request`: shared aiohttp session (closed `after_serving`), 429 retry honoring `retry_after` (`max_rate_limit_retries`, `max_rate_limit_wait`), async `auth()`.
- `ctx.followup` retries Unknown Webhook (10015) up to 3 times shortly after deferring and logs timing; the server warns when the initial response is late (`late_response_warning`).
- `ValueError` for component names containing `-`; warnings for duplicate registrations.
- `ctx.edit_original(...)` (only the given fields are sent, `components=[]` clears), `ctx.get_original()`, `ctx.delete_original()`; they share the Unknown Webhook retry with `followup`.
- Resolved option helpers: `ctx.get_user/get_member/get_role/get_channel/get_attachment(option_name)`, `ctx.target_id` and `ctx.get_target_user/get_target_member/get_target_message()` for context menu commands.
- Models `Role`, `Channel`, `ResolvedAttachment` (in `disunity.models`) and `utils.ChannelTypes`.
- `DisunityServer.error_message`: when a handler raises and `error_handler` swallows the exception, the user gets an ephemeral "Something went wrong" message (response or followup); set it to `None` to disable.
- `make_custom_id(name, *args)` / `utils.parse_custom_id`, `utils.CUSTOM_ID_SEPARATOR` / `CUSTOM_ID_MAX_LENGTH`, and `ctx.component_name` / `ctx.custom_args`; routing uses `parse_custom_id`.

### Changed
- Runtime dependencies are real `[project].dependencies`: `quart>=0.20`, `aiohttp>=3.9`, `PyNaCl>=1.5`. Python >= 3.10.
- Version lives in `disunity.__version__` (`utils.__version__` re-exports it).
- `quart.flask_patch` is gone: use `from quart import request`.
- No auth headers are sent to non-Discord hosts when `headers=None`.
- `global_check` returning a non-`True`, non-dict value acks components silently (type 6); commands still get PONG.

### Removed
- `requests` dependency.
- `override_checks` parameter of `make_https_request`.
