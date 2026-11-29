# Components — buttons, selects, action rows, modals

All component model classes live in
[src/disunity/models/components.py](src/disunity/models/components.py) and are re-exported from
`disunity.models`. Each has a `to_dict()` that produces the Discord JSON. You put components into an
`ActionRow`, then pass rows to `ctx.callback(components=...)` / `ctx.followup(components=...)`.
Version 0.3.0 adds [Components V2](#components-v2) (layout components, user/role/mentionable/channel
selects, `Label` for modals); everything described before that part is unchanged.

Handling component clicks is done with `@Package.component("name", ...)` (see
[packages.md](packages.md)); routing is by `custom_id` prefix (see "custom_id rules" there).

---

## `ButtonStyles`
**Source:** [src/disunity/models/components.py:9](src/disunity/models/components.py:9)

Integer constants: `PRIMARY=1`, `SECONDARY=2`, `SUCCESS=3`, `DANGER=4`, `LINK=5`.

## `TextInputStyles`
**Source:** [src/disunity/models/components.py:17](src/disunity/models/components.py:17)

`SHORT=1`, `PARAGRAPH=2`.

---

## `ActionRow(components)`
**Source:** [src/disunity/models/components.py:22](src/disunity/models/components.py:22)

| Param | Type | Meaning |
|-------|------|---------|
| `components` | `list[Button \| SelectMenu \| UserTextInput]` | Children. Discord limits: ≤5 buttons per row, or exactly 1 select menu per row. `UserTextInput` only valid inside a `Modal`. |

Eagerly calls `to_dict()` on each child at construction. `to_dict()` → `{"type": 1, "components": [...]}`.
No validation of the 5-button / 1-select limits is performed by disunity.

```python
from disunity.models import ActionRow, Button, ButtonStyles
row = ActionRow([
    Button("approve-42", "Approve", ButtonStyles.SUCCESS),
    Button("deny-42", "Deny", ButtonStyles.DANGER),
])
```

---

## Building and reading custom ids

Use `disunity.make_custom_id(name, *args)` (`utils.make_custom_id`) instead of formatting ids by hand:
`make_custom_id("vote", poll_id, 1)` → `"vote-12-1"`. It `str()`s every part and raises `ValueError`
for an empty name, a part containing `-` (including negative numbers) or a result over 100 characters.
In the handler, `ctx.component_name` is the routing name and `ctx.custom_args` the remaining parts as
strings (`["12", "1"]`); `ctx.custom_id` is still the raw string. See [utils.md](utils.md).

---

## `Button(custom_id, label, style=ButtonStyles.PRIMARY, emoji=None, url=None, disabled=False)`
**Source:** [src/disunity/models/components.py:43](src/disunity/models/components.py:43)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str \| None` | — (positional) | Routing id. Ignored for `LINK` buttons (pass `None`). Convention: `f"{component_name}-{tag}"` — the substring before the first `-` selects the `@Package.component` handler (see "Building and reading custom ids" above). |
| `label` | `str` | — (positional) | Button text. |
| `style` | `int` | `ButtonStyles.PRIMARY` (1) | One of `ButtonStyles`. |
| `emoji` | `dict \| None` | `None` | Partial emoji object, e.g. `{"name": "🔥"}` or `{"id": "123", "name": "x"}`. Only added if a non-empty `dict`. |
| `url` | `str \| None` | `None` | Only used when `style == LINK` (then always sent). |
| `disabled` | `bool` | `False` | Greys out the button. |

`to_dict()` → `{"type": 2, "label", "style", "disabled"}` plus `"url"` for `LINK` buttons, else `"custom_id"` (when not `None`), plus `"emoji"` if given.

> `LINK` buttons never include `custom_id` (Discord rejects it); `url` is sent instead. For other
> styles `custom_id` is sent when it is not `None`.

```python
Button("vote-1", "Vote", ButtonStyles.PRIMARY)
Button(None, "Docs", ButtonStyles.LINK, url="https://example.com")
```

---

## `SelectMenuOption(label, value, description="", emoji=None, default=False)`
**Source:** [src/disunity/models/components.py:90](src/disunity/models/components.py:90)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `label` | `str` | — | Display text. |
| `value` | `str \| int` | — | Value returned in `ctx.values` when chosen. Always sent as `str(value)`, so `ctx.values` holds strings. |
| `description` | `str` | `""` | Sub-text; omitted from the payload when empty. |
| `emoji` | `dict \| None` | `None` | Partial emoji; added only if non-empty dict. |
| `default` | `bool` | `False` | Preselect the option. Sent as `"default": True` only when `True`. |

`to_dict()` → `{"label", "value"[, "description"][, "emoji"][, "default"]}`.

### `MenuOption(...)` — alias
**Source:** [src/disunity/models/components.py:134](src/disunity/models/components.py:134)
Subclass of `SelectMenuOption` (identical fields, including `default`). Use either.

---

## `SelectMenu(custom_id, options, placeholder="", disabled=False, min_values=None, max_values=None, required=None)`
**Source:** [src/disunity/models/components.py:148](src/disunity/models/components.py:148)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str` | — | Routing id (same prefix rule as buttons). |
| `options` | `list[SelectMenuOption \| MenuOption]` | — | Choices. **Raises `ValueError`** if more than 25. |
| `placeholder` | `str` | `""` | Placeholder text; omitted when empty. |
| `disabled` | `bool` | `False` | Disable the menu. |
| `min_values` | `int \| None` | `None` | Minimum selections. Sent only when not `None`. **Raises `ComponentsV2Error`** unless 0–25. |
| `max_values` | `int \| None` | `None` | Maximum selections. Sent only when not `None`. **Raises `ComponentsV2Error`** unless 1–25. |
| `required` | `bool \| None` | `None` | Whether a choice is required; Discord only uses it in modals. Sent only when not `None`. |

`to_dict()` → `{"type": 3, "custom_id", "options", "disabled"[, "placeholder"][, "min_values"][, "max_values"][, "required"]}`.

> This is the **string** select (type 3). The user, role, mentionable and channel selects (types 5–8)
> are [`UserSelect`, `RoleSelect`, `MentionableSelect` and `ChannelSelect`](#userselect-roleselect-mentionableselect-channelselect)
> below. The chosen option `value`s arrive in `ctx.values` (message) or `ctx.modal_select_values(custom_id)`
> (inside a `Label` in a modal).
>
> Inside a `Label` a `SelectMenu` must not be `disabled=True` (see [`Label`](#label)); its `"disabled": False`
> is dropped from the label's payload.

```python
from disunity.models import SelectMenu, SelectMenuOption, ActionRow
menu = SelectMenu("pick-color", [
    SelectMenuOption("Blue", "blue"),
    SelectMenuOption("Red", "red", description="warm"),
], placeholder="Choose a color")
row = ActionRow([menu])
```

---

## `UserTextInput(custom_id, label=None, style=SHORT, min_length=None, max_length=4000, required=False, value=None, placeholder=None)`
**Source:** [src/disunity/models/components.py:207](src/disunity/models/components.py:207)

A modal text field (component type 4). Only valid inside a `Modal`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str` | — | Field id; appears as `custom_id` in `ctx.modal_values`. |
| `label` | `str \| None` | `None` | Field label. Optional **only** when the input is wrapped in a [`Label`](#label) (which carries the label); `Modal` raises `ComponentsV2Error` for an input without a label outside a `Label`. Omitted from the dict when `None`. Positional calls `UserTextInput("id", "Label", ...)` are unchanged. |
| `style` | `int` | `TextInputStyles.SHORT` (1) | `1`=short, `2`=paragraph. |
| `min_length` | `int \| None` | `None` | Minimum length (sent when not `None`). |
| `max_length` | `int` | `4000` | Maximum length (always included in the dict). |
| `required` | `bool` | `False` | Whether the field is required. |
| `value` | `str \| None` | `None` | Pre-filled value. |
| `placeholder` | `str \| None` | `None` | Placeholder. |

`to_dict()` → `{"type": 4, "custom_id", "style"[, "label"], "required", "max_length"}` plus `value`, `placeholder`, `min_length` each when not `None` (`label` only when not `None`). They can be combined freely.

---

## `Modal(title, custom_id, components)`
**Source:** [src/disunity/models/components.py:266](src/disunity/models/components.py:266)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `title` | `str` | — | Modal title. |
| `custom_id` | `str` | — | Modal id. On submit, routed to the `@Package.component` whose name matches the part before the first `-` (`utils.parse_custom_id`). |
| `components` | `list[UserTextInput \| Label \| TextDisplay]` | — | Inputs. **Raises `ValueError` if empty.** Each `UserTextInput` is automatically wrapped in its **own** `ActionRow` (one input per row, the legacy form). A `Label` or `TextDisplay` is emitted as is, in the order given. A `UserTextInput` without a label raises `ComponentsV2Error` (wrap it in a `Label`). |

`to_dict()` → `{"title", "custom_id", "components": [ActionRow([input]).to_dict() | label.to_dict() | text_display.to_dict(), ...]}`.

The extra checks apply **only when at least one `Label` or `TextDisplay` is present** (a modal of plain
`UserTextInput`s is validated exactly as before): 1–5 top-level components, `title` at most 45
characters, and the `TextDisplay` text of the modal totalling at most 4000 characters. Each raises
`ComponentsV2Error`. Mixing action-row text inputs and `Label`s in one modal works (verified on Discord, see
[gotchas.md](gotchas.md) #13).

Open a modal with `return await ctx.modal_response(modal)` (see [context.md](context.md)). Read
submitted values with `ctx.modal_value(custom_id)` (text inputs), `ctx.modal_select_values(custom_id)`
(selects) or `ctx.modal_values` in the routed component handler.
A modal submit honors the handler's `requires_ack` (type 6 when the modal was opened from a message,
else type 5) and `timeout`.

```python
from disunity.models import Modal, UserTextInput, TextInputStyles

modal = Modal("Apply", "apply-form", [
    UserTextInput("name", "Name", required=True),
    UserTextInput("why", "Why you?", style=TextInputStyles.PARAGRAPH),
])
# in the command handler:
return await ctx.modal_response(modal)

# separate handler for the submit (name "apply" matches "apply-form".split("-")[0]):
@package.Package.component("apply")
async def on_apply(self, ctx):
    return await ctx.callback(f"Thanks {ctx.modal_value('name')}", ephemeral=True)
```

> Note: the modal `custom_id` prefix (before the first `-`) must equal the component handler name.
> Here `"apply-form"` → handler `"apply"`.

---

# Components V2

Components V2 (added in 0.3.0) is Discord's layout system for messages: text, images, files, separators
and containers are components, instead of `content` and `embeds`. It is **opt-in per message**:

- Passing a layout component (`TextDisplay`, `Section`, `MediaGallery`, `File`, `Separator`,
  `Container`) at the top level of `components` switches the message to V2 automatically, and disunity
  sets the `IS_COMPONENTS_V2` flag (`1 << 15` = `32768`, `utils.MessageFlags.IS_COMPONENTS_V2`).
- A message that only has `ActionRow`s stays a legacy message unless you pass `components_v2=True`
  (see [context.md](context.md) for `callback`, `followup`, `edit_original`, and [models.md](models.md)
  for `Message.edit_as_webhook` / `edit_as_bot`).
- A V2 message cannot have `content` or `embeds`, and the flag cannot be removed afterwards. See
  [gotchas.md](gotchas.md) #13.
- Legacy messages and legacy modals produce exactly the same payload as in 0.2.0.

Every new class lives in [src/disunity/models/components.py](src/disunity/models/components.py) and is
exported from `disunity.models`. Each takes an optional keyword-only `id: int | None = None` (Discord's
component id, an int unique within the message; sent only when not `None`) and has a `to_dict()` that
builds the payload when called. Validation happens in `__init__` and raises
[`errors.ComponentsV2Error`](errors.md) (a `DisunityError` **and** a `ValueError`).

> **Tested live:** Components V2 was tested on Discord on 2026-11-29. What was verified and the few
> rules that are still **UNVERIFIED** are listed in [gotchas.md](gotchas.md) #13.

```python
from disunity.models import (
    ActionRow, Button, ButtonStyles, Container, Section, Separator, TextDisplay, Thumbnail,
)

return await ctx.callback(components=[
    Container([
        Section(["## Poll", "Pick one"], Thumbnail("https://example.com/poll.png")),
        Separator(),
        TextDisplay("Votes close in 10 minutes."),
        ActionRow([Button("vote-yes", "Yes", ButtonStyles.SUCCESS)]),
    ], accent_color=0x5865F2),
])
```

---

## Which component can go where

| Where | Accepted | disunity raises `ComponentsV2Error` for |
|-------|----------|------------------------------------------|
| Top level of a V2 message | `ActionRow`, `Section`, `TextDisplay`, `MediaGallery`, `File`, `Separator`, `Container` | anything else (`Thumbnail`, `Label`, `Button`, `Modal`, `str`, `Embed`, ...); more than 40 components in total (nested ones included) |
| `Container` children | `ActionRow`, `TextDisplay`, `Section`, `MediaGallery`, `Separator`, `File` (a bare `str` becomes a `TextDisplay`) | any other type (`Container` inside `Container`, `Thumbnail`, `Label`, ...) |
| `Section.components` | 1 to 3 `TextDisplay` (a bare `str` becomes one) | other types; fewer than 1 or more than 3 |
| `Section.accessory` | `Button` or `Thumbnail` (required) | other types |
| `ActionRow` children | `Button`, `SelectMenu`, `UserSelect`, `RoleSelect`, `MentionableSelect`, `ChannelSelect` | not validated (as before) |
| Top level of a `Modal` | `UserTextInput` (wrapped in an action row, legacy), `Label`, `TextDisplay` | see [`Modal`](#modalttitle-custom_id-components) |
| `Label.component` | `UserTextInput`, `SelectMenu`, `UserSelect`, `RoleSelect`, `MentionableSelect`, `ChannelSelect` | other types |
| `Thumbnail` | only as a `Section.accessory` | at the top level of a message or in a `Container` |
| `Label` | only at the top level of a `Modal` | in a message or a `Container` |

In a message **without** layout components (legacy mode) non-`ActionRow` objects are silently dropped
exactly as before, except that a `Thumbnail`, `Label`, `MediaGalleryItem` or `SelectDefaultValue` passed
at the top level raises.

---

## `ComponentTypes`
**Source:** [src/disunity/models/components.py:327](src/disunity/models/components.py:327)

Integer constants: `ACTION_ROW=1`, `BUTTON=2`, `STRING_SELECT=3`, `TEXT_INPUT=4`, `USER_SELECT=5`,
`ROLE_SELECT=6`, `MENTIONABLE_SELECT=7`, `CHANNEL_SELECT=8`, `SECTION=9`, `TEXT_DISPLAY=10`,
`THUMBNAIL=11`, `MEDIA_GALLERY=12`, `FILE=13`, `SEPARATOR=14`, `CONTAINER=17`, `LABEL=18`. Compare with
`ctx.component_type` or the `type` of raw component dicts.

## `SeparatorSpacing`
**Source:** [src/disunity/models/components.py:348](src/disunity/models/components.py:348)

`SMALL=1`, `LARGE=2`.

---

## Media: URLs and `attachment://`

`Thumbnail`, `MediaGalleryItem` and `File` take either a string or an
[`Attachment`](models.md). An `Attachment` becomes `{"url": "attachment://<filename>"}`; a string
`Thumbnail` / `MediaGalleryItem` source is used as the URL as is (any URL, or `attachment://name`).
`File` **only supports `attachment://`**: pass an `Attachment`, `"attachment://report.txt"` or the bare
filename `"report.txt"`; a string containing `://` that does not start with `attachment://` raises.
An empty string or an `Attachment` without a filename raises.

The file itself must be uploaded with the same message (`followup(attachments=...)` or
`edit_original(attachments=...)`; the interaction `callback` cannot upload files). disunity checks that
every referenced name matches a passed `Attachment`. Attachments are not shown unless a component
references them. See [gotchas.md](gotchas.md) #13.

```python
report = Attachment("report.txt", b"hello")
await ctx.followup(components=[File(report), MediaGallery(["https://example.com/a.png"])],
                   attachments=report)
```

---

## `TextDisplay(content, *, id=None)`
**Source:** [src/disunity/models/components.py:401](src/disunity/models/components.py:401)

Markdown text (type 10).

| Param | Type | Meaning |
|-------|------|---------|
| `content` | `str` | 1 to 4000 characters. **Raises** if empty, not a `str` or longer. |

`to_dict()` → `{"type": 10, "content"[, "id"]}`. The `TextDisplay` text of a whole message (all nested
ones included) or modal is limited to **4000 characters in total**; disunity checks it when the components
are sent (or when the `Modal` is built) and raises.

## `Thumbnail(media, *, description=None, spoiler=False, id=None)`
**Source:** [src/disunity/models/components.py:430](src/disunity/models/components.py:430)

A small image (type 11). Only valid as the `accessory` of a `Section`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `media` | `str \| Attachment` | — | URL or attachment (see above). |
| `description` | `str \| None` | `None` | Alt text, at most 1024 characters (raises when longer). |
| `spoiler` | `bool` | `False` | Sent as `"spoiler": True` only when `True`. |

`to_dict()` → `{"type": 11, "media": {"url"}[, "description"][, "spoiler"][, "id"]}`.

## `MediaGalleryItem(media, *, description=None, spoiler=False)` and `MediaGallery(items, *, id=None)`
**Source:** [src/disunity/models/components.py:478](src/disunity/models/components.py:478),
[:518](src/disunity/models/components.py:518)

`MediaGalleryItem` takes the same `media`, `description` (at most 1024) and `spoiler` as `Thumbnail`;
`to_dict()` → `{"media": {"url"}[, "description"][, "spoiler"]}` (no `type`, no `id`).

`MediaGallery` (type 12) takes `items: list[MediaGalleryItem | str | Attachment]` or one such item without a
list; a bare URL or `Attachment` is wrapped in a `MediaGalleryItem`. **Raises** unless it has 1 to 10 items.
`to_dict()` → `{"type": 12, "items": [...][, "id"]}`.

## `File(file, *, spoiler=False, id=None)`
**Source:** [src/disunity/models/components.py:562](src/disunity/models/components.py:562)

Shows an attachment of the same message as a file (type 13). `file` is an `Attachment`, a filename or an
`attachment://` string (see above; anything else with `://` raises). `to_dict()` →
`{"type": 13, "file": {"url": "attachment://<name>"}[, "spoiler"][, "id"]}`.

## `Separator(*, divider=True, spacing=SeparatorSpacing.SMALL, id=None)`
**Source:** [src/disunity/models/components.py:614](src/disunity/models/components.py:614)

Vertical padding with an optional line (type 14). `spacing` must be `1` or `2` (raises otherwise).
`to_dict()` always includes both: `{"type": 14, "divider": True, "spacing": 1[, "id"]}`.

## `Section(components, accessory, *, id=None)`
**Source:** [src/disunity/models/components.py:653](src/disunity/models/components.py:653)

Text next to an accessory (type 9).

| Param | Type | Meaning |
|-------|------|---------|
| `components` | `list[TextDisplay \| str] \| TextDisplay \| str` | 1 to 3 text displays; a bare `str` is wrapped in a `TextDisplay`. |
| `accessory` | `Button \| Thumbnail` | Required. |

`to_dict()` → `{"type": 9, "components": [...], "accessory": {...}[, "id"]}`. Raises on a wrong child
type, a wrong count or a wrong accessory.

## `Container(components, *, accent_color=None, spoiler=False, id=None)`
**Source:** [src/disunity/models/components.py:709](src/disunity/models/components.py:709)

A box that groups components, optionally with a coloured left border (type 17).

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `components` | `list`, or one child | — | **1 to 40** items (raises otherwise; Discord: "Must be between 1 and 40 in length"): `ActionRow`, `TextDisplay`, `Section`, `MediaGallery`, `Separator`, `File`; a bare `str` becomes a `TextDisplay`. Others raise (the message names the type, e.g. "Thumbnail can only be used as a Section accessory"). |
| `accent_color` | `int \| None` | `None` | `0x000000` to `0xFFFFFF`. Raises for other values and for a `bool`. |
| `spoiler` | `bool` | `False` | Sent as `"spoiler": True` only when `True`. |

`to_dict()` → `{"type": 17, "components": [...][, "accent_color"][, "spoiler"][, "id"]}`.

---

## `SelectDefaultValue(id, type)`
**Source:** [src/disunity/models/components.py:781](src/disunity/models/components.py:781)

A preselected entry of a user/role/mentionable/channel select. `id` is a snowflake (`int` or `str`,
sent as `str`); `type` is `"user"`, `"role"` or `"channel"` (raises otherwise).
`to_dict()` → `{"id": "<snowflake>", "type": "user"}`.

## `UserSelect`, `RoleSelect`, `MentionableSelect`, `ChannelSelect`
**Source:** [src/disunity/models/components.py:886](src/disunity/models/components.py:886),
[:916](src/disunity/models/components.py:916), [:924](src/disunity/models/components.py:924),
[:935](src/disunity/models/components.py:935) (shared base `_AutoSelect` at
[:805](src/disunity/models/components.py:805))

Native selects with types 5, 6, 7 and 8. All parameters after `custom_id` are keyword-only:

```python
UserSelect(custom_id, *, placeholder=None, default_values=None, min_values=None, max_values=None,
           disabled=False, required=None, id=None)
ChannelSelect(...same..., channel_types=None)   # channel_types before id
```

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str` | — | 1 to 100 characters (raises otherwise). Routes like any component `custom_id`. |
| `placeholder` | `str \| None` | `None` | At most 150 characters. |
| `default_values` | `list[SelectDefaultValue \| int \| str] \| None` | `None` | A bare snowflake becomes a default of the select's own kind (`user`, `role`, `channel`). **`MentionableSelect` has no inferable kind, so it only accepts `SelectDefaultValue` objects** (raises on a bare id). The count must be within `min_values`..`max_values` (defaults 1..1 when `None`), else it raises. |
| `min_values` | `int \| None` | `None` | 0 to 25 (Discord default 1). |
| `max_values` | `int \| None` | `None` | 1 to 25 (Discord default 1). `min_values` above `max_values` (counting the defaults) raises. |
| `disabled` | `bool` | `False` | Messages only. Sent as `"disabled": True` only when `True`. |
| `required` | `bool \| None` | `None` | Modals only. Sent only when not `None`. |
| `channel_types` | `list[int] \| None` | `None` | `ChannelSelect` only; limit the selectable channel types (see `utils.ChannelTypes`). |

`to_dict()` → `{"type": 5-8, "custom_id"[, "placeholder"][, "default_values"][, "min_values"][, "max_values"][, "required"][, "channel_types"][, "id"][, "disabled"]}`.

In a message they go inside an `ActionRow`; the chosen ids arrive in `ctx.values`. In a modal they go
inside a `Label`; read them with `ctx.modal_select_values(custom_id)`. The selected entities are in
`ctx.resolved`.

```python
row = ActionRow([RoleSelect("pick-role", placeholder="Pick a role", max_values=3)])
```

## `Label`
**Source:** [src/disunity/models/components.py:975](src/disunity/models/components.py:975)

`Label(label, component, *, description=None, id=None)` (type 18) wraps one modal input and carries its
label. **Modals only**, at the top level.

| Param | Type | Meaning |
|-------|------|---------|
| `label` | `str` | 1 to 45 characters (raises otherwise). |
| `component` | `UserTextInput \| SelectMenu \| UserSelect \| RoleSelect \| MentionableSelect \| ChannelSelect` | The input. Other types raise. |
| `description` | `str \| None` | At most 100 characters. |

`to_dict()` → `{"type": 18, "label"[, "description"], "component": {...}[, "id"]}`. The wrapped component's
dict is copied (the original is not modified) with these changes:

- A `UserTextInput`'s own `label` is **dropped**: the `Label` carries the label. (Discord deprecates
  the text input `label` in favour of the `Label`; whether Discord would also accept both is **UNVERIFIED**.)
- A select's `"disabled": False` is dropped, and `disabled=True` **raises** (Discord rejects it in a
  modal). The check also runs at construction.

### Modal with `Label`s, and reading the submission

```python
from disunity.models import (
    Label, Modal, TextDisplay, TextInputStyles, UserSelect, UserTextInput, SelectMenu, SelectMenuOption,
)

modal = Modal("Report a user", "report-form", [
    TextDisplay("Reports are reviewed by staff."),
    Label("Who?", UserSelect("who", required=True)),
    Label("Category", SelectMenu("kind", [SelectMenuOption("Spam", "spam"),
                                          SelectMenuOption("Abuse", "abuse")])),
    Label("Details", UserTextInput("details", style=TextInputStyles.PARAGRAPH),
          description="What happened?"),
])
return await ctx.modal_response(modal)

@package.Package.component("report")
async def on_report(self, ctx):
    who = ctx.modal_select_values("who")[0]          # user id (str) from the user select
    kind = ctx.modal_select_values("kind")           # ["spam"]
    details = ctx.modal_value("details", "")         # text input value
    return await ctx.callback(f"Reported <@{who}> ({', '.join(kind)})", ephemeral=True)
```

`ctx.modal_values` is the flat list of input dicts (Labels are flattened), `ctx.modal_value(id)` returns
the `value` of a text input and `ctx.modal_select_values(id)` the `values` list of a select (`[]` when the
id is missing). See [context.md](context.md).
