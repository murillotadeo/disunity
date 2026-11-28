# `disunity.utils`

**Source:** [src/disunity/utils.py](src/disunity/utils.py). Exported as `disunity.utils`.

## `__version__`
Re-exported from `disunity.__version__` (`"0.2.0"`, [src/disunity/__init__.py:1](src/disunity/__init__.py:1)) at
[utils.py:3](src/disunity/utils.py:3). Both give the installed version.

## `CDN_URL`
`"https://cdn.discordapp.com"` ([utils.py:5](src/disunity/utils.py:5)).

## `InteractionTypes(IntEnum)`
**Source:** [utils.py:8](src/disunity/utils.py:8)
The incoming interaction `type` discriminator.

| Member | Value |
|--------|------:|
| `PING` | 1 |
| `APPLICATION_COMMAND` | 2 |
| `MESSAGE_COMPONENT` | 3 |
| `APPLICATION_COMMAND_AUTOCOMPLETE` | 4 |
| `MODAL_SUBMIT` | 5 |

## `InteractionCallbackTypes(IntEnum)`
**Source:** [utils.py:16](src/disunity/utils.py:16)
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
**Source:** [utils.py:27](src/disunity/utils.py:27)
`SUB_COMMAND=1`, `SUB_COMMAND_GROUP=2`, `STRING=3`, `INTEGER=4`, `BOOLEAN=5`, `USER=6`, `CHANNEL=7`,
`ROLE=8`, `MENTIONABLE=9`, `NUMBER=10`, `ATTACHMENT=11`.

## `MessageFlags(IntEnum)`
**Source:** [utils.py:41](src/disunity/utils.py:41)
`EPHEMERAL = 64`.

## `DefaultAvatars(Enum)`
**Source:** [utils.py:45](src/disunity/utils.py:45)
`blurple=0`, `grey=1`, `gray=1`, `green=2`, `orange=3`, `red=4`, `pink=5`. `__str__` returns the name.

## `default_avatar_index(uid, discriminator=0) -> int`
**Source:** [utils.py:58](src/disunity/utils.py:58)
Default avatar index: `(uid >> 22) % 6` for the new username system (discriminator `0`), else
`discriminator % 5` for legacy users.

## `return_avatar_as_cdn(avatar, uid, discriminator=0) -> str`
**Source:** [utils.py:70](src/disunity/utils.py:70)
- With an `avatar` hash: `https://cdn.discordapp.com/avatars/{uid}/{avatar}.{gif|png}?size=1024`
  (`gif` when the hash starts with `a_`).
- Without: `…/embed/avatars/{default_avatar_index(uid, discriminator)}.png`.

## `return_member_avatar_as_cdn(avatar, guild_id, uid) -> str`
**Source:** [utils.py:77](src/disunity/utils.py:77)
`https://cdn.discordapp.com/guilds/{guild_id}/users/{uid}/avatars/{avatar}.{gif|png}?size=1024`.
Used by `Member.server_avatar_url`; `return_avatar_as_cdn` by `User.avatar_url`.
