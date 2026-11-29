# `Context` (and `Interaction`)

`Context` is the object passed to every handler. It subclasses `Interaction`. You normally do not
construct it — the server builds `Context(self, received)` per interaction.

- `Context`: [src/disunity/models/context.py:79](src/disunity/models/context.py:79)
- `Interaction` (base): [src/disunity/models/interaction.py:47](src/disunity/models/interaction.py:47)

Import for type hints: `from disunity.models import Context` (not exported at top level).

---

## Responding — pick exactly one path

| Situation | How to respond |
|-----------|----------------|
| Handler decorated `requires_ack=False` (default) | **`return await ctx.callback(...)`** (or `return await ctx.modal_response(...)`, or return a raw dict). |
| Handler decorated `requires_ack=True` | Server already deferred. Use **`await ctx.followup(...)`** (or **`await ctx.edit_original(...)`** to fill in the deferred response). Return value is ignored. |

---

## `await ctx.callback(...)`

**Source:** [src/disunity/models/context.py:113](src/disunity/models/context.py:113)

```python
async def callback(self, content=None, embeds=None, components=None,
                   ephemeral=False,
                   response_type=InteractionCallbackTypes.CHANNEL_MESSAGE_WITH_SOURCE,
                   allowed_mentions=None, components_v2=False) -> dict
```

Builds (and returns) the **first** interaction-response dict. Does **not** perform any HTTP request —
it just returns the dict your handler should `return`. Also sets `self.acked = True`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `content` | `str \| None` | `None` | Message text. `None` → empty string `""`. Non-str is `str()`-coerced. |
| `embeds` | `Embed \| list[Embed]` | `None` | One embed or a list; a single `Embed` is wrapped in a list. Each is serialized via `.as_dict()`. Non-`Embed` items are filtered out. |
| `components` | `ActionRow \| list[ActionRow]` | `None` | One `ActionRow` or a list; serialized via `.to_dict()`. **Must be `ActionRow`s** — raw `Button`/`SelectMenu` are filtered out. A `Modal` cannot be sent here (use `modal_response`). With Components V2 it may also hold layout components, see below. |
| `ephemeral` | `bool` | `False` | If `True`, sets `data.flags = 64` (only the invoker sees it). |
| `response_type` | `int` | `4` (`CHANNEL_MESSAGE_WITH_SOURCE`) | The interaction callback type. See table below. |
| `allowed_mentions` | `dict \| None` | `None` | Discord allowed-mentions object, put in `data.allowed_mentions` when given. |
| `components_v2` | `bool` | `False` | Send a [Components V2](components.md#components-v2) message even when `components` only holds `ActionRow`s. Not needed when a layout component is passed. |

**Returns:** `dict` of shape `{"type": response_type, "data": {"content", "embeds", "components"[, "flags"][, "allowed_mentions"]}}`
(V2: `{"components", "flags"[, "allowed_mentions"]}`, see below).

### Components V2 in `callback`

The message is a V2 message when `components_v2=True`, when `components` contains a layout component
(`TextDisplay`, `Section`, `MediaGallery`, `File`, `Separator`, `Container`), or when
`response_type=7` (`UPDATE_MESSAGE`) is used on a component whose message already has the V2 flag
(`ctx.raw["message"]["flags"]`, because the flag can't be removed). Then:

- `data` is `{"components": [...], "flags": 32768}` (`flags` is `32768 | 64` with `ephemeral=True`), plus
  `allowed_mentions` when given. **No `content` or `embeds` key is sent.**
- `content` that is not `None`, or `embeds` that are neither `None` nor empty, **raise
  `ComponentsV2Error`** (`embeds=[]` is accepted and not sent). This also applies to `UPDATE_MESSAGE` on a V2
  message.
- Only `ActionRow` and the layout components are accepted at the top level (anything else raises), at most
  40 components in total, nested ones included (rows, their buttons/selects, sections with text displays and
  accessory, container children; `MediaGalleryItem`s don't count). The `TextDisplay` text may total at most 4000 characters.
- `response_type=5` (`DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE`) **raises**: a deferred message can't be V2.
  Defer, then create the message with `edit_original(components=[...])` (or `followup`).
- A callback **cannot upload files**: components referencing `attachment://` raise for
  `CHANNEL_MESSAGE_WITH_SOURCE`; use `followup` / `edit_original` instead. `UPDATE_MESSAGE` is exempt
  (it may reference attachments the message already has; verified on Discord).
- `UPDATE_MESSAGE` that converts a **legacy** message to V2 also sends `"content": None` and `"embeds": []`.
  Verified on Discord (2026-11-29).
- `UPDATE_MESSAGE` on a V2 message with `components=None` sends `"components": []`, which removes all
  components from the message (a V2 message has nothing else to show).
- V2 `CHANNEL_MESSAGE_WITH_SOURCE` and `UPDATE_MESSAGE` callbacks mark the original response as V2, so a
  later `edit_original` stays V2.

Legacy calls (no V2 involved) build exactly the same body as before. See [gotchas.md](gotchas.md) #13.

### `response_type` values (`utils.InteractionCallbackTypes`, [src/disunity/utils.py:53](src/disunity/utils.py:53))

| Value | Name | Use with `callback` |
|------:|------|---------------------|
| `1` | `PONG` | Internal (ping). Not for handlers. |
| `4` | `CHANNEL_MESSAGE_WITH_SOURCE` | **Default.** Send a new message in response. |
| `5` | `DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE` | "Thinking…" defer for a command. The server emits this automatically when `requires_ack=True`; you don't pass it manually. |
| `6` | `DEFERRED_UPDATE_MESSAGE` | Component-only "defer & keep message". Emitted automatically for acked components (and modal submits from a message), and for `global_check` returning a non-`True` non-dict. Acknowledges a component without changing the message yet. |
| `7` | `UPDATE_MESSAGE` | **Component-only.** Edit the message the component is attached to (replace its content/embeds/components) instead of sending a new one. Pass `response_type=7` from a non-acked component handler. |
| `8` | `APPLICATION_COMMAND_AUTOCOMPLETE_RESULT` | Autocomplete results. Emitted by the router; not via `callback`. |
| `9` | `MODAL` | Open a modal. Use `ctx.modal_response(modal)` instead of crafting this. |
| `10` | `PREMIUM_REQUIRED` | Prompt the user to buy a premium SKU. **UNVERIFIED** in practice here. |

```python
# new public message with a button
row = ActionRow([Button("vote-1", "Vote", ButtonStyles.SUCCESS)])
return await ctx.callback("Cast your vote", components=row)

# component handler editing its own message
return await ctx.callback("Updated!", response_type=7)

# Components V2 message (no content/embeds; flag is set automatically)
return await ctx.callback(components=[TextDisplay("# Hello"), Separator(), ActionRow([...])])
```

---

## `await ctx.followup(...)`

**Source:** [src/disunity/models/context.py:214](src/disunity/models/context.py:214)

```python
async def followup(self, content=None, embeds=None, components=None,
                   attachments=None, ephemeral=False, allowed_mentions=None,
                   components_v2=False) -> Message
```

Sends a webhook follow-up to an **already-acked** interaction (i.e. after a deferred response, or
after `callback` set `acked`). Performs an actual HTTP `POST` to
`webhooks/{client_id}/{interaction_token}` and returns a `Message`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `content` | `str \| None` | `None` | Text (`None` → `""`). |
| `embeds` | `Embed \| list[Embed]` | `None` | As in `callback`. |
| `components` | `ActionRow \| list[ActionRow]` | `None` | As in `callback`. |
| `attachments` | `Attachment \| list[Attachment]` | `None` | Files to upload; sent as multipart, indexed by position. See [models.md](models.md) `Attachment`. |
| `ephemeral` | `bool` | `False` | `flags = 64` on the follow-up. |
| `allowed_mentions` | `dict \| None` | `None` | Discord allowed-mentions object. |
| `components_v2` | `bool` | `False` | Send a Components V2 message even with only `ActionRow`s. Automatic when a layout component is passed. |

**Components V2:** the body is `{"components", "attachments", "flags": 32768 (| 64 if ephemeral)}` plus
`allowed_mentions`, with **no `content`/`embeds`** (passing them raises `ComponentsV2Error`). The top-level
rules are the same as for `callback`. Every `attachment://<name>` referenced by a component must match the
`filename` of an `Attachment` in `attachments`, else `ComponentsV2Error` lists the missing names. Followups
need no `?with_components=true` query parameter (webhooks owned by the application can always send
components). Legacy followups are unchanged.

**Raises:** `errors.InvalidMethodUse` if `self.acked` is `False` ("Cannot followup an interaction that
hasn't been acked"). **Returns:** `Message` ([src/disunity/models/message.py:22](src/disunity/models/message.py:22))
wrapping the created message, carrying the interaction token for later edit/delete.

```python
@package.Package.command("report", True)        # acked
async def report(self, ctx):
    msg = await ctx.followup("Generating…")       # returns a Message
    # ... later you can msg.edit_as_webhook(...)
```

**Unknown Webhook (10015) retry.** Right after a deferral, Discord sometimes hasn't processed the
deferred response when the first followup arrives and answers 10015. `followup` retries 10015 up to
3 times (sleeping 0.5s, 1s, 2s — `UNKNOWN_WEBHOOK_RETRY_DELAYS`) as long as it is within 10s of the
deferral (`UNKNOWN_WEBHOOK_RETRY_WINDOW`, `ctx.deferred_at`); see `_webhook_request`
([context.py:454](src/disunity/models/context.py:454)). It logs a warning with `ctx.timing_summary()`
on success-after-retry and on final failure, then re-raises `HTTPRequestError`.

> Interaction tokens expire ~15 minutes after the interaction. `followup` after that raises
> `HTTPRequestError`. The original interaction must be answered (ack or callback) within **3 seconds**
> or Discord invalidates it. See [gotchas.md](gotchas.md).

---

## `await ctx.edit_original(...)`, `get_original()`, `delete_original()`

**Source:** [src/disunity/models/context.py:297](src/disunity/models/context.py:297),
[:380](src/disunity/models/context.py:380), [:385](src/disunity/models/context.py:385)

```python
async def edit_original(self, content=None, embeds=None, components=None,
                        attachments=None, allowed_mentions=None,
                        components_v2=False) -> Message
async def get_original(self) -> Message
async def delete_original(self) -> None
```

Act on the **original** interaction response (the deferred "thinking" message, or the message sent
with `callback`) through `webhooks/{client_id}/{interaction_token}/messages/@original`
(`PATCH` / `GET` / `DELETE`). All three go through `_webhook_request`, so the Unknown Webhook (10015)
retry described under `followup` applies. The returned `Message` carries the interaction token.

`edit_original` sends **only the fields you pass** (a field that is `None` is left untouched on
Discord's side). Unlike `followup` there is no `ephemeral` parameter (the visibility of the original
cannot be changed).

| Param | Type | Body field |
|-------|------|------------|
| `content` | `str \| None` | `content` (`str()`-coerced) |
| `embeds` | `Embed \| list[Embed]` | `embeds` — list of `as_dict()`. `[]` removes all embeds. |
| `components` | `ActionRow \| list[ActionRow]` | `components` — list of `to_dict()`. **`[]` removes all components.** Layout components allowed, see above. |
| `attachments` | `Attachment \| list[Attachment]` | `attachments` metadata (`id`, `filename`, `description` when set) and the files are uploaded as multipart exactly like `followup`. `[]` removes all attachments. |
| `allowed_mentions` | `dict \| None` | `allowed_mentions` as given. |
| `components_v2` | `bool` | Force a Components V2 edit (see below). |

**Components V2.** The edit is a V2 edit when `components` contains a layout component, when
`components_v2=True`, or when the original response is already V2 (tracked on the context: it starts as the
flag of the component's own message (`ctx.raw["message"]["flags"]`, for component interactions and modal
submits from a message), is set by a V2 `callback` of type 4 or 7, a V2 `edit_original` or a returned flag,
and a legacy type 4 `callback` resets it; the flag can't be removed on Discord). In a V2 edit:

- `content` that is not `None`, or `embeds` that are neither `None` nor `[]`, raise `ComponentsV2Error`
  (`embeds=[]` is accepted and not sent). So after a V2 `callback`, `edit_original("text")` raises.
- `"flags": 32768` is always sent, `components` only when given (`components=[]` clears them).
- While `ctx` does not know the original is V2 (`_original_is_v2` is `False`), `"content": None` and
  `"embeds": []` are sent as well. Discord rejects the flag on a legacy original that still has content
  (400, code `50035`, `MESSAGE_CANNOT_USE_LEGACY_FIELDS_WITH_COMPONENTS_V2`); the clearing is accepted on
  an empty deferred response and on an already-V2 message (all verified 2026-11-29).
- When `attachments` is given it is the full final list, and every `attachment://` reference must match one
  of them. When `attachments` is `None`, references are **not** validated (the retained attachments are
  unknown).
- This is how you create a V2 message after a deferral: `await ctx.edit_original(components=[...])`.
  No `?with_components=true` is needed (application-owned webhooks can always send components).

Legacy edits are unchanged.

**Raises:** `errors.InvalidMethodUse` if `self.acked` is `False` (`edit_original` only; `get_original` /
`delete_original` don't check). `HTTPRequestError` on Discord errors (e.g. 404 when there is no
original response yet).

```python
@package.Package.command("report", True)
async def report(self, ctx):
    await ctx.edit_original("Generating…")        # fills the deferred response
    ...
    await ctx.edit_original("Done", components=[])  # drop the buttons
```

---

## `await ctx.modal_response(modal)`

**Source:** [src/disunity/models/context.py:513](src/disunity/models/context.py:513)

Returns `{"type": 9, "data": modal.to_dict()}` to open a modal. The interaction must **not** already
be acknowledged (you cannot open a modal after `callback`/defer). `modal` is a
`disunity.models.Modal` ([src/disunity/models/components.py:266](src/disunity/models/components.py:266)).

```python
from disunity.models import Modal, UserTextInput

@package.Package.command("feedback")
async def feedback(self, ctx):
    modal = Modal("Feedback", "fb-modal", [UserTextInput("text", "Your thoughts")])
    return await ctx.modal_response(modal)
```

Modal submissions arrive as a separate interaction routed to a `@Package.component` whose name
matches the modal's `custom_id` prefix. Submitted values: `ctx.modal_value(custom_id)` /
`ctx.modal_select_values(custom_id)` / `ctx.modal_values`. Modals can contain `Label` and `TextDisplay`
components, see [components.md](components.md#label).

---

## `Context` attributes

Set in `Context.__init__` ([context.py:80](src/disunity/models/context.py:80)) and the `Interaction`
base ([interaction.py:48](src/disunity/models/interaction.py:48)):

| Attribute | Type | Meaning |
|-----------|------|---------|
| `app` (property; `_app`) | `DisunityServer` | The server. |
| `acked` | `bool` | Whether a response has been sent. Set by `callback`, `modal_response`, the ack path. |
| `deferred_at` | `float \| None` | Unix time the deferred response was handed to Discord (ack path only). |
| `options` | `dict` | `{option_name: value}` of the leaf options. **Works for autocomplete too.** |
| `focused_option` | `str \| None` | Name of the option being typed (autocomplete). |
| `sub_command` / `sub_command_group` | `str \| None` | Chosen sub command / group name. |
| `raw` | `dict` | The full received payload. |
| `received_at` | `float` | Local unix time the payload was parsed. |
| `id` | `int` | Interaction id. |
| `created_at` | `float` (property) | Unix time Discord created the interaction (from the snowflake). |
| `application_id`, `guild_id`, `channel_id` | `int \| None` | Ids (`guild_id` is `None` in DMs). |
| `app_permissions` | `int` | Bot's permissions bitfield in the channel. |
| `locale`, `guild_locale` | `str \| None` | Invoker / guild locale. |
| `token` | `str` | Interaction token (for follow-ups). |
| `interaction_type` | `int` | `utils.InteractionTypes` value. |
| `data` | `dict` | `received["data"]` (`{}` if missing). |
| `resolved` | `dict \| None` | Resolved entities for option ids. |
| `component_type` | `int \| None` | For components: 2=button, 3=select, etc. |
| `custom_id` | `str \| None` | Component/modal custom id. |
| `component_name` | `str \| None` | The part of `custom_id` before the first `-` (the routing name); `None` without a custom_id. |
| `custom_args` | `list[str]` | The remaining `-`-separated parts of `custom_id` (`[]` when none or no custom_id). See `utils.make_custom_id`. |
| `values` | `list` | Selected values for select menus (strings). |
| `command_name` | `str \| None` | `data["name"]`; the **base** name for sub commands. |
| `target_id` | `int \| None` | Id of the targeted user/message for user / message context-menu commands, else `None`. |
| `member` | `Member \| None` | Guild member (None in DMs). |
| `invoked_by` | `User \| None` | Command/modal: the acting user. Component: the user who triggered the interaction that created the message (see below). |
| `used_by` | `User \| None` | Components only: the user who clicked. |
| `modal_values` | `list[dict] \| None` | Modal submits: every input component, **flattened** (see below). |
| `_original_is_v2` | `bool` | Internal: whether the original response is a Components V2 message (decides if `edit_original` is a V2 edit and whether it clears `content` / `embeds`). Starts as the V2 flag of `ctx.raw["message"]`. |

Helper: `timing_summary() -> str` ([context.py:488](src/disunity/models/context.py:488)) gives
human-readable latency (received/deferred/now relative to creation).

### Resolved option helpers

**Source:** [src/disunity/models/context.py:415](src/disunity/models/context.py:415)

Options of type user/channel/role/mentionable/attachment arrive as an id in `ctx.options`; the objects
live in `ctx.resolved`. These helpers look them up (ids are normalized with `str()`, since the
`resolved` maps are keyed by string) and return `None` when the option is missing or can't be
resolved. They only read the payload, no HTTP.

| Method | Returns | Notes |
|--------|---------|-------|
| `get_user(option_name)` | `User \| None` | `None` for a mentionable option that is a role. |
| `get_member(option_name)` | `Member \| None` | `resolved.members[id]` has no `"user"`, so the resolved user is merged in; `member.guild_id` is `ctx.guild_id`. `None` if there is no member or no user for the id (e.g. in DMs). |
| `get_role(option_name)` | `Role \| None` | See [models.md](models.md). Also works for a mentionable that is a role. |
| `get_channel(option_name)` | `Channel \| None` | Partial channel from the resolved data. |
| `get_attachment(option_name)` | `ResolvedAttachment \| None` | The file the user uploaded (`url`, `filename`, ...). |
| `get_target_user()` | `User \| None` | User context-menu command: `resolved.users[target_id]`. |
| `get_target_member()` | `Member \| None` | User context-menu command, merged like `get_member`. |
| `get_target_message()` | `Message \| None` | Message context-menu command: `resolved.messages[target_id]`, carrying the interaction token. |

```python
user = ctx.get_user("who")            # slash command with a USER option
if user is None:
    return await ctx.callback("Pick a user.", ephemeral=True)
```

### Modal values

`modal_values` is a flat list of the input component dicts (each has `custom_id`, `value`, ...).
Flattening ([interaction.py:18](src/disunity/models/interaction.py:18)) handles legacy action rows
(type 1, `components`) **and** Label components (type 18, single `component`).
`ctx.modal_value(custom_id, default=None)` ([interaction.py:106](src/disunity/models/interaction.py:106))
returns one text input's `value`. `ctx.modal_select_values(custom_id) -> list[str]`
([interaction.py:113](src/disunity/models/interaction.py:113)) returns the `values` list of a submitted
select (user/role/mentionable/channel/string select inside a `Label`), or `[]` when the custom_id is
missing. A text input has no `values`, so `modal_select_values` gives `[]` for it, and `modal_value`
gives the default for a select.

### `invoked_by` vs `used_by` (components)

For a **command/modal**, `invoked_by` is the acting user and `used_by` is `None`.
For a **message component**, `invoked_by` is the user in `message.interaction_metadata.user`
(fallback `message.interaction.user`; `None` if neither exists) — the person who summoned the
message — and `used_by` is the user who clicked.

### `check_user() -> bool`

**Source:** [src/disunity/models/interaction.py:120](src/disunity/models/interaction.py:120)

Component-only. `True` if `invoked_by.id == used_by.id`. Raises `InvalidMethodUse` on a non-component
interaction. Returns **`False`** (no exception) when there is no author to compare with (message not
created by an interaction).

```python
@package.Package.component("confirm")
async def confirm(self, ctx):
    if not ctx.check_user():
        return await ctx.callback("This isn't your button.", ephemeral=True)
    return await ctx.callback("Done", response_type=7)
```
