# `Context` (and `Interaction`)

`Context` is the object passed to every handler. It subclasses `Interaction`. You normally do not
construct it — the server builds `Context(self, received)` per interaction.

- `Context`: [src/disunity/models/context.py:53](src/disunity/models/context.py:53)
- `Interaction` (base): [src/disunity/models/interaction.py:47](src/disunity/models/interaction.py:47)

Import for type hints: `from disunity.models import Context` (not exported at top level).

---

## Responding — pick exactly one path

| Situation | How to respond |
|-----------|----------------|
| Handler decorated `requires_ack=False` (default) | **`return await ctx.callback(...)`** (or `return await ctx.modal_response(...)`, or return a raw dict). |
| Handler decorated `requires_ack=True` | Server already deferred. Use **`await ctx.followup(...)`**. Return value is ignored. |

---

## `await ctx.callback(...)`

**Source:** [src/disunity/models/context.py:78](src/disunity/models/context.py:78)

```python
async def callback(self, content=None, embeds=None, components=None,
                   ephemeral=False,
                   response_type=InteractionCallbackTypes.CHANNEL_MESSAGE_WITH_SOURCE,
                   allowed_mentions=None) -> dict
```

Builds (and returns) the **first** interaction-response dict. Does **not** perform any HTTP request —
it just returns the dict your handler should `return`. Also sets `self.acked = True`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `content` | `str \| None` | `None` | Message text. `None` → empty string `""`. Non-str is `str()`-coerced. |
| `embeds` | `Embed \| list[Embed]` | `None` | One embed or a list; a single `Embed` is wrapped in a list. Each is serialized via `.as_dict()`. Non-`Embed` items are filtered out. |
| `components` | `ActionRow \| list[ActionRow]` | `None` | One `ActionRow` or a list; serialized via `.to_dict()`. **Must be `ActionRow`s** — raw `Button`/`SelectMenu` are filtered out. A `Modal` cannot be sent here (use `modal_response`). |
| `ephemeral` | `bool` | `False` | If `True`, sets `data.flags = 64` (only the invoker sees it). |
| `response_type` | `int` | `4` (`CHANNEL_MESSAGE_WITH_SOURCE`) | The interaction callback type. See table below. |
| `allowed_mentions` | `dict \| None` | `None` | Discord allowed-mentions object, put in `data.allowed_mentions` when given. |

**Returns:** `dict` of shape `{"type": response_type, "data": {"content", "embeds", "components"[, "flags"][, "allowed_mentions"]}}`.

### `response_type` values (`utils.InteractionCallbackTypes`, [src/disunity/utils.py:16](src/disunity/utils.py:16))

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
```

---

## `await ctx.followup(...)`

**Source:** [src/disunity/models/context.py:124](src/disunity/models/context.py:124)

```python
async def followup(self, content=None, embeds=None, components=None,
                   attachments=None, ephemeral=False, allowed_mentions=None) -> Message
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

**Raises:** `errors.InvalidMethodUse` if `self.acked` is `False` ("Cannot followup an interaction that
hasn't been acked"). **Returns:** `Message` ([src/disunity/models/message.py:21](src/disunity/models/message.py:21))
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
([context.py:197](src/disunity/models/context.py:197)). It logs a warning with `ctx.timing_summary()`
on success-after-retry and on final failure, then re-raises `HTTPRequestError`.

> Interaction tokens expire ~15 minutes after the interaction. `followup` after that raises
> `HTTPRequestError`. The original interaction must be answered (ack or callback) within **3 seconds**
> or Discord invalidates it. See [gotchas.md](gotchas.md).

---

## `await ctx.modal_response(modal)`

**Source:** [src/disunity/models/context.py:256](src/disunity/models/context.py:256)

Returns `{"type": 9, "data": modal.to_dict()}` to open a modal. The interaction must **not** already
be acknowledged (you cannot open a modal after `callback`/defer). `modal` is a
`disunity.models.Modal` ([src/disunity/models/components.py:228](src/disunity/models/components.py:228)).

```python
from disunity.models import Modal, UserTextInput

@package.Package.command("feedback")
async def feedback(self, ctx):
    modal = Modal("Feedback", "fb-modal", [UserTextInput("text", "Your thoughts")])
    return await ctx.modal_response(modal)
```

Modal submissions arrive as a separate interaction routed to a `@Package.component` whose name
matches the modal's `custom_id` prefix. Submitted values: `ctx.modal_value(custom_id)` / `ctx.modal_values`.

---

## `Context` attributes

Set in `Context.__init__` ([context.py:54](src/disunity/models/context.py:54)) and the `Interaction`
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
| `values` | `list` | Selected values for select menus (strings). |
| `command_name` | `str \| None` | `data["name"]`; the **base** name for sub commands. |
| `member` | `Member \| None` | Guild member (None in DMs). |
| `invoked_by` | `User \| None` | Command/modal: the acting user. Component: the user who triggered the interaction that created the message (see below). |
| `used_by` | `User \| None` | Components only: the user who clicked. |
| `modal_values` | `list[dict] \| None` | Modal submits: every input component, **flattened** (see below). |

Helper: `timing_summary() -> str` ([context.py:231](src/disunity/models/context.py:231)) gives
human-readable latency (received/deferred/now relative to creation).

### Modal values

`modal_values` is a flat list of the input component dicts (each has `custom_id`, `value`, ...).
Flattening ([interaction.py:18](src/disunity/models/interaction.py:18)) handles legacy action rows
(type 1, `components`) **and** Label components (type 18, single `component`).
`ctx.modal_value(custom_id, default=None)` ([interaction.py:101](src/disunity/models/interaction.py:101))
returns one input's `value`.

### `invoked_by` vs `used_by` (components)

For a **command/modal**, `invoked_by` is the acting user and `used_by` is `None`.
For a **message component**, `invoked_by` is the user in `message.interaction_metadata.user`
(fallback `message.interaction.user`; `None` if neither exists) — the person who summoned the
message — and `used_by` is the user who clicked.

### `check_user() -> bool`

**Source:** [src/disunity/models/interaction.py:108](src/disunity/models/interaction.py:108)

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
