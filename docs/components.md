# Components — buttons, selects, action rows, modals

All component model classes live in
[src/disunity/models/components.py](src/disunity/models/components.py) and are re-exported from
`disunity.models`. Each has a `to_dict()` that produces the Discord JSON. You put components into an
`ActionRow`, then pass rows to `ctx.callback(components=...)` / `ctx.followup(components=...)`.

Handling component clicks is done with `@Package.component("name", ...)` (see
[packages.md](packages.md)); routing is by `custom_id` prefix (see "custom_id rules" there).

---

## `ButtonStyles`
**Source:** [src/disunity/models/components.py:4](src/disunity/models/components.py:4)

Integer constants: `PRIMARY=1`, `SECONDARY=2`, `SUCCESS=3`, `DANGER=4`, `LINK=5`.

## `TextInputStyles`
**Source:** [src/disunity/models/components.py:12](src/disunity/models/components.py:12)

`SHORT=1`, `PARAGRAPH=2`.

---

## `ActionRow(components)`
**Source:** [src/disunity/models/components.py:17](src/disunity/models/components.py:17)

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
**Source:** [src/disunity/models/components.py:38](src/disunity/models/components.py:38)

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

## `SelectMenuOption(label, value, description="", emoji=None)`
**Source:** [src/disunity/models/components.py:85](src/disunity/models/components.py:85)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `label` | `str` | — | Display text. |
| `value` | `str \| int` | — | Value returned in `ctx.values` when chosen. Always sent as `str(value)`, so `ctx.values` holds strings. |
| `description` | `str` | `""` | Sub-text; omitted from the payload when empty. |
| `emoji` | `dict \| None` | `None` | Partial emoji; added only if non-empty dict. |

`to_dict()` → `{"label", "value"[, "description"][, "emoji"]}`.

### `MenuOption(...)` — alias
**Source:** [src/disunity/models/components.py:119](src/disunity/models/components.py:119)
Subclass of `SelectMenuOption` (identical fields). Use either.

---

## `SelectMenu(custom_id, options, placeholder="", disabled=False)`
**Source:** [src/disunity/models/components.py:132](src/disunity/models/components.py:132)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str` | — | Routing id (same prefix rule as buttons). |
| `options` | `list[SelectMenuOption \| MenuOption]` | — | Choices. **Raises `ValueError`** if more than 25. |
| `placeholder` | `str` | `""` | Placeholder text; omitted when empty. |
| `disabled` | `bool` | `False` | Disable the menu. |

`to_dict()` → `{"type": 3, "custom_id", "options", "disabled"[, "placeholder"]}`.

> This is a **string** select (type 3) only. No native user/role/channel/mentionable select
> (types 5–8) wrapper is provided. The chosen option `value`s arrive in `ctx.values`.

```python
from disunity.models import SelectMenu, SelectMenuOption, ActionRow
menu = SelectMenu("pick-color", [
    SelectMenuOption("Blue", "blue"),
    SelectMenuOption("Red", "red", description="warm"),
], placeholder="Choose a color")
row = ActionRow([menu])
```

---

## `UserTextInput(custom_id, label, style=SHORT, min_length=None, max_length=4000, required=False, value=None, placeholder=None)`
**Source:** [src/disunity/models/components.py:172](src/disunity/models/components.py:172)

A modal text field (component type 4). Only valid inside a `Modal`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `custom_id` | `str` | — | Field id; appears as `custom_id` in `ctx.modal_values`. |
| `label` | `str` | — | Field label. |
| `style` | `int` | `TextInputStyles.SHORT` (1) | `1`=short, `2`=paragraph. |
| `min_length` | `int \| None` | `None` | Minimum length (sent when not `None`). |
| `max_length` | `int` | `4000` | Maximum length (always included in the dict). |
| `required` | `bool` | `False` | Whether the field is required. |
| `value` | `str \| None` | `None` | Pre-filled value. |
| `placeholder` | `str \| None` | `None` | Placeholder. |

`to_dict()` → `{"type": 4, "custom_id", "style", "label", "required", "max_length"}` plus `value`, `placeholder`, `min_length` each when not `None`. They can be combined freely.

---

## `Modal(title, custom_id, components)`
**Source:** [src/disunity/models/components.py:228](src/disunity/models/components.py:228)

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `title` | `str` | — | Modal title. |
| `custom_id` | `str` | — | Modal id. On submit, routed to the `@Package.component` whose name matches the part before the first `-` (`utils.parse_custom_id`). |
| `components` | `list[UserTextInput]` | — | Inputs. **Raises `ValueError` if empty.** Each input is automatically wrapped in its **own** `ActionRow` (one input per row, as Discord requires). |

`to_dict()` → `{"title", "custom_id", "components": [ActionRow([input]).to_dict(), ...]}`.

Open a modal with `return await ctx.modal_response(modal)` (see [context.md](context.md)). Read
submitted values with `ctx.modal_value(custom_id)` (or `ctx.modal_values`) in the routed component handler.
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
