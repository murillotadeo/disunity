# `disunity.utils`

**Source:** [src/disunity/utils.py](src/disunity/utils.py). Exported as `disunity.utils`.

## `__version__`
Re-exported from `disunity.__version__` (`"0.3.0"`, [src/disunity/__init__.py:1](src/disunity/__init__.py:1)) at
[utils.py:3](src/disunity/utils.py:3). Both give the installed version.

## `CDN_URL`
`"https://cdn.discordapp.com"` ([utils.py:5](src/disunity/utils.py:5)).

## `CUSTOM_ID_SEPARATOR`, `CUSTOM_ID_MAX_LENGTH`
**Source:** [utils.py:8](src/disunity/utils.py:8), [utils.py:10](src/disunity/utils.py:10)
`"-"` and `100`: the separator between a component name and its arguments, and Discord's `custom_id`
length limit. `Package.component` rejects names containing the separator.

## `make_custom_id(name, *args) -> str`
**Source:** [utils.py:13](src/disunity/utils.py:13). Also exported as `disunity.make_custom_id`.
Builds a `custom_id` that routes to `@Package.component(name)`: every part is `str()`-converted and
joined with `CUSTOM_ID_SEPARATOR`. Raises `ValueError` if `name` is empty, any part contains the
separator (so negative numbers such as `-1` are rejected too), or the result is longer than 100
characters.

```python
make_custom_id("vote", 42, "yes")   # "vote-42-yes"
Button(make_custom_id("vote", poll_id, 1), "Yes")
```

## `parse_custom_id(custom_id) -> tuple[str, list[str]]`
**Source:** [utils.py:39](src/disunity/utils.py:39)
Returns `(name, args)`, the inverse of `make_custom_id`: `parse_custom_id("vote-42-yes") ==
("vote", ["42", "yes"])`. The server routes with this function, and `ctx.component_name` /
`ctx.custom_args` are computed with it, so they cannot diverge. Arguments are always strings.

## `InteractionTypes(IntEnum)`
**Source:** [utils.py:45](src/disunity/utils.py:45)
The incoming interaction `type` discriminator.

| Member | Value |
|--------|------:|
| `PING` | 1 |
| `APPLICATION_COMMAND` | 2 |
| `MESSAGE_COMPONENT` | 3 |
| `APPLICATION_COMMAND_AUTOCOMPLETE` | 4 |
| `MODAL_SUBMIT` | 5 |

## `InteractionCallbackTypes(IntEnum)`
**Source:** [utils.py:53](src/disunity/utils.py:53)
The `type` you send back in a response. See [context.md](context.md) for which to use with
`ctx.callback`.

| Member | Value | Notes |
|--------|------:|-------|
| `PONG` | 1 | Ping ack. |
| `CHANNEL_MESSAGE_WITH_SOURCE` | 4 | New message (callback default). |
| `DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE` | 5 | Command defer (auto-sent for acked commands). |
| `DEFERRED_UPDATE_MESSAGE` | 6 | Component defer (auto-sent for acked components). |
| `UPDATE_MESSAGE` | 7 | Edit the component's source message. |
| `APPLICATION_COMMAND_AUTOCOMPLETE_RESULT` | 8 | Autocomplete choices. |
| `MODAL` | 9 | Open a modal (via `ctx.modal_response`). |
| `PREMIUM_REQUIRED` | 10 | Premium upsell. **UNVERIFIED** here. |

## `ApplicationCommandOptionTypes(IntEnum)`
**Source:** [utils.py:64](src/disunity/utils.py:64)
`SUB_COMMAND=1`, `SUB_COMMAND_GROUP=2`, `STRING=3`, `INTEGER=4`, `BOOLEAN=5`, `USER=6`, `CHANNEL=7`,
`ROLE=8`, `MENTIONABLE=9`, `NUMBER=10`, `ATTACHMENT=11`.

## `ChannelTypes(IntEnum)`
**Source:** [utils.py:78](src/disunity/utils.py:78)
Discord channel `type` values (compare with `Channel.type`): `GUILD_TEXT=0`, `DM=1`, `GUILD_VOICE=2`,
`GROUP_DM=3`, `GUILD_CATEGORY=4`, `GUILD_ANNOUNCEMENT=5`, `ANNOUNCEMENT_THREAD=10`,
`PUBLIC_THREAD=11`, `PRIVATE_THREAD=12`, `GUILD_STAGE_VOICE=13`, `GUILD_DIRECTORY=14`,
`GUILD_FORUM=15`, `GUILD_MEDIA=16`.

## `MessageFlags(IntEnum)`
**Source:** [utils.py:94](src/disunity/utils.py:94)
Message flag bits: `SUPPRESS_EMBEDS = 4`, `EPHEMERAL = 64`, `IS_COMPONENTS_V2 = 1 << 15` (`32768`).
`IS_COMPONENTS_V2` is set by disunity when a message is a [Components V2](components.md#components-v2)
message (see `ctx.callback` / `followup` / `edit_original` in [context.md](context.md)) and read through
`Message.is_components_v2`. It can't be removed from a message once set. `SUPPRESS_EMBEDS` is preserved
when disunity edits a V2 message.

## `DefaultAvatars(Enum)`
**Source:** [utils.py:100](src/disunity/utils.py:100)
`blurple=0`, `grey=1`, `gray=1`, `green=2`, `orange=3`, `red=4`, `pink=5`. `__str__` returns the name.

## `default_avatar_index(uid, discriminator=0) -> int`
**Source:** [utils.py:113](src/disunity/utils.py:113)
Default avatar index: `(uid >> 22) % 6` for the new username system (discriminator `0`), else
`discriminator % 5` for legacy users.

## `return_avatar_as_cdn(avatar, uid, discriminator=0) -> str`
**Source:** [utils.py:125](src/disunity/utils.py:125)
- With an `avatar` hash: `https://cdn.discordapp.com/avatars/{uid}/{avatar}.{gif|png}?size=1024`
  (`gif` when the hash starts with `a_`).
- Without: `…/embed/avatars/{default_avatar_index(uid, discriminator)}.png`.

## `return_member_avatar_as_cdn(avatar, guild_id, uid) -> str`
**Source:** [utils.py:132](src/disunity/utils.py:132)
`https://cdn.discordapp.com/guilds/{guild_id}/users/{uid}/avatars/{avatar}.{gif|png}?size=1024`.
Used by `Member.server_avatar_url`; `return_avatar_as_cdn` by `User.avatar_url`.
