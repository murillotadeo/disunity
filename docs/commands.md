# Commands & autocomplete

This covers plain slash commands (no subcommands). For subcommands see
[subcommands.md](subcommands.md); for the decorator parameter table see [packages.md](packages.md).

## Declaring a command

```python
from disunity import package

class Misc(package.Package):
    def __init__(self, app):
        self.app = app

    @package.Package.command("echo")
    async def echo(self, ctx):
        text = ctx.options.get("text", "")
        return await ctx.callback(text)
```

The handler is `async def (self, ctx: Context)`. It either **returns** a response dict (non-ack) or
uses `ctx.followup` (ack). See the ack invariant in [index.md](index.md) and [gotchas.md](gotchas.md).

## Reading options — `ctx.options`

**Source:** [src/disunity/models/context.py:79](src/disunity/models/context.py:79)

`Context.__init__` flattens the interaction's (leaf) options into a plain dict. For sub commands and
groups, only the sub command's own options are included. It works for commands **and autocomplete**:

```python
self.options = {option["name"]: option.get("value") for option in leaf_options}
```

- `ctx.options` is `{ option_name: option_value }`. Values are whatever Discord sent (string / int /
  bool / snowflake-as-string). For resolved entities (users, channels, roles, attachments) you get the
  **id**; full objects are in `ctx.resolved` ([interaction.py:70](src/disunity/models/interaction.py:70)).
- `ctx.focused_option` — name of the option being typed (autocomplete only, else `None`).
- `ctx.sub_command` / `ctx.sub_command_group` — chosen sub command / group names, or `None`.
  `ctx.command_name` is always the base command name.

```python
@package.Package.command("ban", True)     # acked
async def ban(self, ctx):
    user_id = ctx.options["target"]        # snowflake string for a USER option
    reason  = ctx.options.get("reason", "No reason")
    await ctx.followup(f"Banned <@{user_id}> — {reason}")
```

> There is **no** typed option-parsing layer; resolve ids against `ctx.resolved` yourself.

## Command types

Commands are stored by name and matched by `data.name`; only CHAT_INPUT slash commands are clearly
supported. USER/MESSAGE context-menu commands are **UNVERIFIED** (`Command.command_type` is a legacy
attribute fixed at `2`, [identifiers.py:145](src/disunity/identifiers.py:145)).

## Autocomplete

Declared with `@Package.autocomplete("command_name")`
([src/disunity/package.py:125](src/disunity/package.py:125)). The handler returns a `list` of choice
dicts (at most **25** are sent). The router responds with type `8`.

```python
COLORS = ["blue", "red", "green"]

@package.Package.command("color")
async def color(self, ctx):
    return await ctx.callback(f"You picked {ctx.options['name']}")

@package.Package.autocomplete("color")
async def color_ac(self, ctx):
    typed = ctx.options.get("name", "")      # ctx.focused_option == "name"
    return [{"name": c.title(), "value": c} for c in COLORS if c.startswith(typed)]
```

Notes:
- Autocomplete handlers are **never** acked/deferred; `global_check` and the other global hooks are
  not invoked for them.
- Returning a non-list yields an empty choice list. Exceptions go to `error_handler`.
- An autocomplete for an unregistered command raises `AutocompleteNotFound`
  ([src/disunity/errors.py:20](src/disunity/errors.py:20)).
