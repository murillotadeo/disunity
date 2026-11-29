# Data models — `User`, `Member`, `Message`, `Attachment`, `Role`, `Channel`, `ResolvedAttachment`, `Embed`

These wrap Discord payload data and/or build outgoing JSON. `User`, `Member`, `Message`,
`Attachment` are re-exported from `disunity.models`; `Embed`, `Message`, `Attachment` are also at the
top level (`disunity.Embed`, `disunity.Message`, `disunity.Attachment`).

---

## `User(received)`
**Source:** [src/disunity/models/user.py:4](src/disunity/models/user.py:4)

Constructed by the framework from a Discord user object. Missing keys are tolerated. Attributes:

| Attribute | Type | Meaning |
|-----------|------|---------|
| `raw` | `dict` | Original payload. |
| `id` | `int` | User id. |
| `name` | `str` | `username` (`""` if absent). |
| `global_name` | `str \| None` | Global display name. |
| `discriminator` | `int` | Legacy discriminator (`0` on the new username system). |
| `avatar_decoration` | `str` | `avatar_decoration` or `""`. |
| `public_flags` | `int` | Public flags bitfield (default `0`). |
| `bot` | `bool` | Whether the user is a bot. |

Properties:
- `avatar_url` → CDN avatar URL; without an avatar, the default avatar (`(id >> 22) % 6` for new
  usernames, `discriminator % 5` for legacy) via `utils.return_avatar_as_cdn`.
- `display_name` → `global_name or name`.
- `username` → `name` for new-system users; `name#0001` (zero-padded) for legacy discriminators.
  (No more trailing `#0`.)
- `mention` → `f"<@{id}>"`.

---

## `Member(received, guild_id=None)`
**Source:** [src/disunity/models/member.py:5](src/disunity/models/member.py:5)

Guild member wrapper (the server passes the interaction's `guild_id`). Attributes: `raw`, `guild_id`,
`deaf`, `pending`, `joined_at` (raw str), `mute`, `nick`, `permissions` (int), `roles` (`list[int]`),
`user` (`User | None`), `flags`. All keys are optional.

- `server_avatar_url` → guild-specific avatar URL
  (`cdn.../guilds/{guild_id}/users/{user_id}/avatars/{hash}.png|gif`), or `None` when the member has no
  guild avatar (or `guild_id`/`user` is unknown).
- `display_avatar_url` → guild avatar if set, else the user's avatar URL.

---

## `Attachment(filename, content, description=None)`
**Source:** [src/disunity/models/attachment.py:1](src/disunity/models/attachment.py:1)

Outgoing file for `ctx.followup(attachments=...)` / `ctx.edit_original(attachments=...)`. Pass it (or its
`filename`) to `Thumbnail`, `MediaGallery`, `File` to display it in a Components V2 message: it becomes
`attachment://<filename>`, see [components.md](components.md#media-urls-and-attachment).

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `filename` | `str` | — | File name (content type guessed from this). |
| `content` | `bytes` | — | Raw file bytes. |
| `description` | `str` | `None` | Alt text / description. |

Properties (`filename`, `content`, `description`) are read/write. `as_dict()` →
`{"filename", "content"[, "description"]}`.

> In `followup`, attachments are sent as multipart `files[<index>]` with the JSON `attachments`
> array referencing the same indices ([src/disunity/models/context.py:68](src/disunity/models/context.py:68)).

```python
from disunity import Attachment
att = Attachment("report.txt", b"hello world", description="A report")
await ctx.followup("Here you go", attachments=att)   # acked handler
```

---

## `Message(raw_message, server, token=None)`
**Source:** [src/disunity/models/message.py:30](src/disunity/models/message.py:30)

Returned by `ctx.followup(...)`. Wraps a created/fetched message and offers edit/delete helpers.
You normally receive one rather than construct it.

Attributes: `server`, `raw`, `id` (int), `author` (`User | None`), `channel_id`,
`components` (list), `embeds` (list), `attachments` (on a V2 message normally `[]`: Discord leaves out files
that are only referenced by components, so use the components to see them), `content` (str), `flags` (int, `0` when absent; refreshed by
`remake`), `interaction_token` (str | None — the token used for webhook edits).

Property `is_components_v2` → `True` when the `IS_COMPONENTS_V2` flag (`1 << 15`) is set in `flags`
([message.py:48](src/disunity/models/message.py:48)).

**Components V2 edits.** Both edit methods take a trailing `components_v2: bool = False`. An edit is a
V2 edit when the message `is_components_v2`, when `components` contains a layout component
(`TextDisplay`, `Section`, ..., see [components.md](components.md#components-v2)), or when
`components_v2=True`. In a V2 edit:

- `content` that is not `None`, or `embeds` that are neither `None` nor `[]`, raise `ComponentsV2Error`.
- The body has `"flags": (message.flags & SUPPRESS_EMBEDS) | IS_COMPONENTS_V2`, so the flag is always
  re-sent and `SUPPRESS_EMBEDS` is preserved; `components` is sent only when given.
- If the message is **not** yet V2 (legacy -> V2 conversion) the body also has `"content": None` and
  `"embeds": []`. Verified on Discord (2026-11-29) with `edit_as_webhook` on a legacy followup;
  `edit_as_bot` was not tested live.
- An edit with nothing passed and `components_v2=False` still sends no request and returns `self`.

Edits of legacy messages without layout components are unchanged.

### `await message.edit_as_webhook(content=None, embeds=None, components=None, components_v2=False) -> Message`
**Source:** [src/disunity/models/message.py:110](src/disunity/models/message.py:110)
PATCHes via the interaction webhook (`webhooks/{client_id}/{interaction_token}/messages/{id}`). **Only
the fields you pass are sent** (`None` = leave unchanged; if nothing is passed, no request is made).
A single `Embed`/`ActionRow` is wrapped in a list. On Discord error code `10015`/`50027` raises
`ExpiredInteractionError`; **any other** `HTTPRequestError` is re-raised (previously silently ignored).
Updates the object (`remake`) and returns `self`.

### `await message.edit_as_bot(content=None, embeds=None, components=None, components_v2=False) -> Message`
**Source:** [src/disunity/models/message.py:136](src/disunity/models/message.py:136)
PATCHes via the bot API (`channels/{channel_id}/messages/{id}`); sends only provided fields.
**Raises `MissingTokenError`** without a `bot_token`. Returns `self`.

### `await message.delete_as_webhook()`
**Source:** [src/disunity/models/message.py:160](src/disunity/models/message.py:160)

### `await message.delete_as_bot()`
**Source:** [src/disunity/models/message.py:166](src/disunity/models/message.py:166)
**Raises `MissingTokenError`** without a bot token.

`MissingTokenError` / `ExpiredInteractionError` are defined in
[src/disunity/models/message.py:18](src/disunity/models/message.py:18) and subclass `DisunityError`.

---

## `Role(raw)`
**Source:** [src/disunity/models/role.py:3](src/disunity/models/role.py:3)

A role from `ctx.resolved["roles"]` (returned by `ctx.get_role`). Only `id` is required; every other
key falls back to a default. Re-exported from `disunity.models` (not the top-level package).

Attributes: `raw`, `id: int`, `name: str` (`""`), `color: int` (0), `hoist: bool`, `position: int` (0),
`permissions: int` (`int()` of the string, 0), `managed: bool`, `mentionable: bool`, `icon: str | None`,
`unicode_emoji: str | None`, `flags: int` (0). Property `mention` → `<@&id>`.

## `Channel(raw)`
**Source:** [src/disunity/models/channel.py:3](src/disunity/models/channel.py:3)

A **partial** channel from `ctx.resolved["channels"]` (returned by `ctx.get_channel`). Only `id` is
required. Attributes: `raw`, `id: int`, `type: int` (0; compare with `utils.ChannelTypes`),
`name: str | None`, `parent_id: int | None`, `permissions: int` (the invoker's permissions in the
channel, 0 if absent), `nsfw: bool`, `thread_metadata: dict | None`. Property `mention` → `<#id>`.

## `ResolvedAttachment(raw)`
**Source:** [src/disunity/models/resolved_attachment.py:3](src/disunity/models/resolved_attachment.py:3)

A file **uploaded by a user** in an attachment option (returned by `ctx.get_attachment`). Not to be
confused with `Attachment`, which is a file *you* upload with a response. Only `id` is required.
Attributes: `raw`, `id: int`, `filename: str`, `size: int` (0), `url: str`, `proxy_url: str`,
`content_type`, `description`, `title`, `height`, `width` (all `None` when absent), `ephemeral: bool`.

---

## `Embed(title=None, description=None, color=None)`
**Source:** [src/disunity/embed.py:9](src/disunity/embed.py:9)

Builder for rich embeds. The internal JSON always starts as `{"type": "rich", "color": color}`.
Exported as `disunity.Embed`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `title` | `str \| None` | `None` | Title (str-coerced via setter). |
| `description` | `str \| None` | `None` | Description (str-coerced). |
| `color` | `int \| None` | `None` | Integer color (e.g. `0x5865F2`). |

Read/write properties: `title`, `description`, `color`. Read-only: `fields`, `footer`, `image`,
`thumbnail`, `author` (return the stored dicts/list or `None`).

Builder methods (each returns `self` for chaining):

| Method | Source | Effect |
|--------|--------|--------|
| `add_field(name, value, inline=False)` | embed.py:60 | Appends a field. `name`/`value` are `str()`-coerced; **raises `EmptyEmbedError`** if either is `None` or an empty string (`0`/`False` are accepted). |
| `set_footer(text=None, icon_url=None)` | embed.py:79 | Sets footer text/icon. |
| `set_image(image_url)` | embed.py:95 | Sets the main image url. |
| `set_thumbnail(thumbnail_url)` | embed.py:106 | Sets the thumbnail url. |
| `set_author(name, url=None, icon_url=None)` | embed.py:117 | Sets the author block (repeat calls update the name and keep other author keys). |

`as_dict()` ([src/disunity/embed.py:133](src/disunity/embed.py:133)) returns the JSON. `callback`,
`followup`, and `Message.edit_*` call this for you when you pass `Embed` objects.

> `EmptyEmbedError` is defined in `embed.py`, not `errors.py` (and is a plain `Exception`).

```python
from disunity import Embed
emb = (Embed("Status", "All systems go", color=0x57F287)
       .add_field("Region", "us-east", inline=True)
       .set_footer("updated just now"))
return await ctx.callback(embeds=emb)
```
