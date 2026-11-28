# Packages & decorators — `Package`

Defined in [src/disunity/package.py](src/disunity/package.py). A `Package` is a class that groups
handlers. You subclass it, decorate `async` methods to declare handlers, instantiate the subclass,
and register the instance with `app.register_package(...)`.

```python
from disunity import package

class MyPackage(package.Package):
    def __init__(self, app):
        self.app = app          # conventional; not required by the base class

    @package.Package.command("ping")
    async def ping(self, ctx):
        return await ctx.callback("Pong!")

def setup(app):
    app.register_package(MyPackage(app))
```

> The base `Package.__init__` sets `self.commands = []` and `self.components = []`
> ([src/disunity/package.py:39](src/disunity/package.py:39)). If you override `__init__` you do
> **not** need `super().__init__()` — those lists are unused; discovery happens in `unpack()`.

All decorators are `@classmethod`s: write `@Package.command(...)` / `@package.Package.command(...)`.

All decorated methods **must** be `async def`, or the decorator raises `TypeError` at class-definition
time. `staticmethod`-wrapped coroutines are unwrapped and supported. Each decorator tags the function
via `_mark` ([package.py:19](src/disunity/package.py:19)), which sets the marker attributes
(`__command__`, `__component__`, `__subcommand__`, `__autocomplete__`) and `__data__`.

---

## `@Package.command(name, requires_ack=False, requires_ephemeral=False)`

**Source:** [src/disunity/package.py:44](src/disunity/package.py:44)

Declares a top-level slash command (no subcommands).

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `name` | `str` | — | The command name; the routing key. |
| `requires_ack` | `bool` | `False` | If `True`, the server immediately sends a deferred response (type 5) and runs the handler in the background; reply with `ctx.followup(...)`. If `False`, **return** a response dict (`return await ctx.callback(...)`). |
| `requires_ephemeral` | `bool` | `False` | Only with `requires_ack=True`: the deferred response is `{"type": 5, "data": {"flags": 64}}`, so followups can be ephemeral. No effect for non-ack commands (use `ctx.callback(..., ephemeral=True)`). |

**Positional order:** `(name, requires_ack, requires_ephemeral)`.

**Handler signature:** `async def handler(self, ctx: Context)`. Options are in `ctx.options`
(`{name: value}`). See [commands.md](commands.md).

```python
@Package.command("ban", True, True)        # acked, ephemeral deferral
async def ban(self, ctx):
    await ctx.followup(f"Banned {ctx.options['user']}", ephemeral=True)

@Package.command("hello")                  # not acked
async def hello(self, ctx):
    return await ctx.callback("hi", ephemeral=True)
```

`unpack()` builds `Command(name, method, requires_ack, requires_ephemeral)`
([src/disunity/identifiers.py:145](src/disunity/identifiers.py:145)).

---

## `@Package.component(name, requires_ack=False, requires_ephemeral=False, timeout=0.0)`

**Source:** [src/disunity/package.py:64](src/disunity/package.py:64)

Handler for a message component (button / select menu) **and** for modal submits — both route by
`custom_id`.

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `name` | `str` | — | Routing key: the part of the incoming `custom_id` **before the first `-`**. Must **not contain `-`** — a `ValueError` is raised at decoration time ([package.py:92](src/disunity/package.py:92)). |
| `requires_ack` | `bool` | `False` | If `True`, deferred response (type 6 for components and for modal submits that came from a message, else type 5) and the handler runs in the background; reply with `ctx.followup(...)`. |
| `requires_ephemeral` | `bool` | `False` | Only with `requires_ack=True`: adds `"data": {"flags": 64}` to the deferred response. |
| `timeout` | `float` | `0.0` | Seconds after the **creation of the component's message** after which the component stops working. `<= 0` = never. |

**Positional order:** `(name, requires_ack, requires_ephemeral, timeout)`.

**custom_id rules:** the `custom_id` you put on the button/menu/modal is `f"{name}-{tag}"` (tag = any
per-instance discriminator, available as `ctx.custom_id`). A bare `custom_id` with no `-` also routes. Build ids with `disunity.make_custom_id(name, *args)`; read the parts
back with `ctx.component_name` / `ctx.custom_args` (see [components.md](components.md)).

**Timeout semantics** ([identifiers.py:119](src/disunity/identifiers.py:119), enforced in
[server.py:345](src/disunity/server.py:345)): enforced for **both** acked and non-acked components
and for modal submits. Age = now − `ctx.raw["message"]["timestamp"]` (creation time of the message
holding the component). If exceeded, the response is an ephemeral type-4 "This component has timed
out." and the **handler does not run**. Interactions without a message (e.g. a modal opened from a
slash command) never expire. See [gotchas.md](gotchas.md) #5.

```python
@Package.component("confirm", timeout=60.0)   # button valid for 60s after its message was created
async def confirm(self, ctx):
    if not ctx.check_user():                   # only the original invoker may click
        return await ctx.callback("Not for you.", ephemeral=True)
    return await ctx.callback("Confirmed!", response_type=7)  # 7 = edit the message
```

`unpack()` builds `Component(name, method, requires_ack, requires_ephemeral, timeout)`
([src/disunity/identifiers.py:104](src/disunity/identifiers.py:104)).

---

## `@Package.sub(name, sub_commands, group=None)`

**Source:** [src/disunity/package.py:104](src/disunity/package.py:104)

Declares subcommands; details in [subcommands.md](subcommands.md).

| Param | Type | Default | Meaning |
|-------|------|---------|---------|
| `name` | `str` | — | The base command name. |
| `sub_commands` | `list[str \| SubOption] \| str \| SubOption` | — | Subcommand name(s) routed to this method. `SubOption` gives a subcommand its own `requires_ack` / `requires_ephemeral`; a bare `str` means ack=False. |
| `group` | `str \| None` | `None` | Subcommand **group** these belong to. |

`unpack()` builds `TopLevelSubCommand(name, method, sub_commands, group)`. Multiple `@Package.sub`
decorations for the same base `name` — including several for the same group — are **merged**.

---

## `@Package.autocomplete(command_name)`

**Source:** [src/disunity/package.py:125](src/disunity/package.py:125)

| Param | Type | Meaning |
|-------|------|---------|
| `command_name` | `str` | Command this provides autocomplete for (routing key). |

**Handler:** `async def handler(self, ctx: Context)`. **Return a `list`** of choice dicts
(`{"name": ..., "value": ...}`); only the first **25** are sent; a non-list yields `[]`. Read typed
values from `ctx.options` and the focused option from `ctx.focused_option`.

```python
@Package.autocomplete("color")
async def color_autocomplete(self, ctx):
    return [{"name": "Blue", "value": "blue"}, {"name": "Red", "value": "red"}]
```

Builds `Autocomplete(command_name, method)` ([src/disunity/identifiers.py:160](src/disunity/identifiers.py:160)).

---

## `Package.unpack()`

**Source:** [src/disunity/package.py:146](src/disunity/package.py:146)

Called by `register_package`. Introspects coroutine-function members whose names don't start **and**
end with `__`, reads `__data__` + marker attributes, returns `Command` / `Component` /
`TopLevelSubCommand` / `Autocomplete` objects. Undecorated methods are silently skipped.
