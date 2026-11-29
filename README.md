# disunity

Python framework for Discord interactions using a web server (Quart). Version 0.3.0, Python >= 3.10.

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

# Components V2

Discord's Components V2 lets a message be built from layout components (text, sections, images, files, separators, containers) instead of `content` and `embeds`. Passing a layout component to `components` enables it automatically (the `IS_COMPONENTS_V2` flag is set for you); such a message can't have `content` or `embeds`:

```python
from disunity.models import (
    ActionRow, Button, ButtonStyles, Container, Section, Separator, TextDisplay, Thumbnail,
)

@package.Package.command("poll")
async def poll(self, ctx):
    return await ctx.callback(components=[
        Container([
            Section(["## Favourite color?", "Vote below."],
                    Thumbnail("https://example.com/palette.png", description="Color palette")),
            Separator(),
            TextDisplay("Votes close in 10 minutes."),
            ActionRow([
                Button("vote-blue", "Blue", ButtonStyles.PRIMARY),
                Button("vote-red", "Red", ButtonStyles.DANGER),
            ]),
        ], accent_color=0x5865F2),
    ])
```

See [docs/components.md](docs/components.md) and [docs/gotchas.md](docs/gotchas.md) (#13, including what was verified on Discord and what is still unverified).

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

## 0.3.0

Unreleased. Nothing breaking: legacy messages, components and modals produce exactly the same payloads as in 0.2.0. Components V2 was tested live on Discord (2026-11-29) except for what `docs/gotchas.md` #13 lists as unverified.

### Added
- Components V2 layout components (`disunity.models`): `TextDisplay`, `Section`, `Thumbnail`, `MediaGallery` / `MediaGalleryItem`, `File`, `Separator` / `SeparatorSpacing`, `Container`, all with an optional `id`. Media accepts a URL or an `Attachment` (sent as `attachment://<filename>`); `File` only supports `attachment://`.
- Native selects `UserSelect`, `RoleSelect`, `MentionableSelect`, `ChannelSelect` (with `channel_types`) and `SelectDefaultValue`; `ComponentTypes` constants.
- `Label` (modals only) wrapping a `UserTextInput`, `SelectMenu` or any of the new selects; `Modal` now accepts `Label` and `TextDisplay`.
- `components_v2` parameter on `ctx.callback`, `ctx.followup`, `ctx.edit_original`, `Message.edit_as_webhook` and `Message.edit_as_bot`. The V2 flag is set automatically when a layout component is passed, and kept on messages that already have it.
- `Message.flags` and `Message.is_components_v2`.
- `ctx.modal_select_values(custom_id)` to read selects submitted inside a modal `Label`.
- `utils.MessageFlags.SUPPRESS_EMBEDS` (4) and `IS_COMPONENTS_V2` (`1 << 15`).
- `errors.ComponentsV2Error` (a `DisunityError` and a `ValueError`) for invalid layouts and for mixing V2 with `content` / `embeds`.
- Optional new arguments on existing classes: `SelectMenuOption` / `MenuOption` `default`; `SelectMenu` `min_values`, `max_values`, `required`; `UserTextInput` `label` may be `None` when wrapped in a `Label`.

### Changed
- A message may hold at most 40 components in total, nested ones included (raises `ComponentsV2Error`; media gallery items don't count), and a `Container` takes 1 to 40 children.
- `ctx.edit_original` clears `content` and `embeds` (sends null / `[]`) while it doesn't know the original is V2, so it can turn a legacy original into a V2 message; it now starts from the V2 flag of the component's own message.
- V2 messages can't have `content` or `embeds`, can't be deferred with type 5 (defer, then `edit_original`), and `ctx.callback` can't upload files (use `followup` / `edit_original` for `attachment://` references).
- `Modal` with a `Label` or `TextDisplay` validates 1 to 5 components, a title of at most 45 characters and 4000 characters of text in total; modals with only `UserTextInput`s are validated as before.
- Docs: Components V2 section in `docs/components.md`, `docs/gotchas.md` #13, and updated `context`, `models`, `errors`, `utils`, `index`.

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
