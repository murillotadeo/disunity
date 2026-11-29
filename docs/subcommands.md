# Subcommands & subcommand groups

Subcommands are declared with `@Package.sub` and a `SubOption`. The relevant source is
[src/disunity/package.py:104](src/disunity/package.py:104) (decorator),
[src/disunity/identifiers.py:9](src/disunity/identifiers.py:9) (`SubOption`, `SubCommand`,
`TopLevelSubCommand`, `CacheableSubCommand`), and `_resolve_command` at
[src/disunity/server.py:371](src/disunity/server.py:371).

---

## `SubOption(name, requires_ack=False, requires_ephemeral=False)`

**Source:** [src/disunity/identifiers.py:9](src/disunity/identifiers.py:9)

A lightweight descriptor that lets one subcommand carry its own ack/ephemeral settings. Exported at
top level as `disunity.SubOption`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `name` | `str` | — | The subcommand name (as registered with Discord). |
| `requires_ack` | `bool` | `False` | Defer this subcommand (respond via `ctx.followup`). Stored on `SubOption.ack`. |
| `requires_ephemeral` | `bool` | `False` | Only with ack: ephemeral deferred response. Stored on `SubOption.ephemeral`. |

```python
from disunity import SubOption
SubOption("delete", requires_ack=True, requires_ephemeral=True)
```

A bare `str` used in place of a `SubOption` is equivalent to `SubOption(name, False, False)`.

---

## `@Package.sub(name, sub_commands, group=None)`

**Source:** [src/disunity/package.py:104](src/disunity/package.py:104)

One decorated method handles one or more subcommands of the base command `name`. The **same**
handler coroutine is invoked for every subcommand it lists; branch on `ctx.sub_command` (and
`ctx.sub_command_group`) to tell them apart.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `name` | `str` | — | Base (top-level) command name. |
| `sub_commands` | `str \| SubOption \| list[str \| SubOption]` | — | Subcommand(s) this method handles. |
| `group` | `str \| None` | `None` | The subcommand-group name these belong to, or `None` for direct subcommands of the base. |

### How `sub_commands` is normalized

`TopLevelSubCommand.__init__` ([src/disunity/identifiers.py:54](src/disunity/identifiers.py:54))
turns the argument into a list of `SubCommand` objects, all bound to the **same** coroutine:
- `str` → `SubCommand(name, coroutine, False, False)`
- `SubOption` → `SubCommand(opt.name, coroutine, opt.ack, opt.ephemeral)`
- `list` → each element handled as above. Any other element type raises `TypeError`.

### Cache merge

`ApplicationCache.add_item` ([src/disunity/cache.py:22](src/disunity/cache.py:22)) stores sub command
bases under `commands[base_name]` as a `CacheableSubCommand`
([identifiers.py:85](src/disunity/identifiers.py:85)). Several `@Package.sub` decorations with the
**same base name — and the same group** — are merged (they no longer overwrite each other), so you can
split a base command's subcommands across methods. Layout of `CacheableSubCommand.map`:
- Direct subcommands (`group is None`) → `map["sub_commands"][sub_name]`.
- Grouped → `map[group_name][sub_name]`.

Registering a sub command whose base name was already a plain `@Package.command` logs a warning and
replaces the plain command.

---

## Routing & dispatch

`_resolve_command` ([server.py:371](src/disunity/server.py:371)) uses `split_sub_command`
([context.py:40](src/disunity/models/context.py:40)) on `data.options`:

1. **Group** — first option has type 2: group = its name, sub command = its first nested option.
2. **Direct sub command** — first option has type 1.
3. Otherwise a plain command.

For a `CacheableSubCommand` base, `command.get(sub, group)` is looked up; missing → `CommandNotFound`
(message includes `"base group sub"`). If a sub command arrives for a base registered as a plain
command → `InvalidMethodUse` ("…must be registered using the `Package.sub` decorator").

The sub command's own options are flattened into `ctx.options`; `ctx.sub_command` and
`ctx.sub_command_group` hold the names. A sub command's ack/ephemeral come from its `SubCommand`
(i.e. your `SubOption`), **not** from the base. `requires_ephemeral=True` on an acked sub command works
(`{"type": 5, "data": {"flags": 64}}`).

---

## Examples

### Direct subcommands

```python
from disunity import package, SubOption

class Settings(package.Package):
    def __init__(self, app):
        self.app = app

    # one method handles both `/config get` and `/config set`
    @package.Package.sub("config", ["get", SubOption("set", requires_ack=True)])
    async def config(self, ctx):
        if ctx.sub_command == "get":
            return await ctx.callback("current value …")
        else:  # "set" — acked
            await ctx.followup("updated")
```

> `ctx.command_name` is the **base** name (`config`); the chosen sub command is `ctx.sub_command`,
> and its options are flattened into `ctx.options`.

### Subcommand group

```python
@package.Package.sub("mod", ["ban", "kick"], group="punish")
async def punish(self, ctx):
    # routed for `/mod punish ban` and `/mod punish kick`
    # ctx.sub_command_group == "punish"; ctx.sub_command == "ban" / "kick"
    ...
```

You can add more subcommands to the same `mod` base from another method, e.g.
`@Package.sub("mod", ["info"])` for `/mod info`.
