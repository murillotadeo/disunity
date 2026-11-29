# Gotchas & invariants

Non-obvious behaviors that can't be inferred from signatures. Each is grounded in source. Read this
before editing handlers.

---

## 1. Respond exactly once; the method depends on `requires_ack`

- **`requires_ack=False` (default):** the handler must **`return`** a dict — normally
  `return await ctx.callback(...)`. `dispatch` returns that dict as the response
  ([server.py:357](src/disunity/server.py:357)). A non-dict return logs a warning
  ([server.py:362](src/disunity/server.py:362)) and Discord gets an invalid response (the interaction fails).
- **`requires_ack=True`:** the router **immediately** returns a deferred response and runs your handler
  as a background task ([server.py:350](src/disunity/server.py:350)). The handler must use
  **`await ctx.followup(...)`**. Its return value is **discarded**; `ctx.callback` builds a dict that
  goes nowhere.

**When is ack mandatory?** Discord requires *some* response within **3 seconds**. If the handler does
slow work (DB, external HTTP, anything that may exceed ~3s) before it can produce a message, set
`requires_ack=True`; otherwise the user sees "This interaction failed." If it always replies fast,
leave `requires_ack=False`. The server logs a warning when the initial response is ready later than
`late_response_warning` (2.5s) after the interaction was created ([server.py:410](src/disunity/server.py:410)).

---

## 2. `requires_ephemeral` on acked handlers

`requires_ephemeral=True` (with `requires_ack=True`) works for commands, sub commands (`SubOption`)
and components. The deferred response gets `"data": {"flags": 64}`, e.g. `{"type": 5, "data":
{"flags": 64}}` for a command ([server.py:424](src/disunity/server.py:424)). For components (type 6)
Discord ignores the flag; followups choose their own visibility. Without `requires_ack` it has no effect.

---

## 3. `response_type` cheat sheet

`ctx.callback(response_type=...)`:
- **`4`** (default) — send a new message.
- **`7`** (`UPDATE_MESSAGE`) — **component handlers only**: edit the message the button/select is on.
- **`6`** (`DEFERRED_UPDATE_MESSAGE`) — emitted automatically for acked components and for acked modal
  submits that came from a message, and for a silent `global_check` block on components.
- **`5`** — emitted automatically for acked commands (and acked modal submits not from a message).
- **`9`** — modal; use `ctx.modal_response()`.

Full table: [context.md](context.md).

---

## 4. Component / modal routing is by `custom_id` prefix before the first `-`

Router ([server.py:328](src/disunity/server.py:328)): `utils.parse_custom_id(custom_id)` gives the name
that is looked up in the component cache (same for modal submits); `ctx.component_name` /
`ctx.custom_args` use the same function. Build ids with `make_custom_id` (rejects `-` inside parts and
ids over 100 characters).

- `@Package.component("NAME")` registers under `NAME`.
- The `custom_id` of the button/select/modal must be `f"{NAME}-{anything}"` (or exactly `NAME`).
  Everything after the first `-` is your per-instance tag, readable as `ctx.custom_id`.
- **Component names containing `-` raise `ValueError` at decoration time**
  ([package.py:92](src/disunity/package.py:92)).
- Modals route the same way: `Modal(custom_id="apply-form")` is handled by `@Package.component("apply")`.
- Unknown prefix → `ComponentNotFound`.

---

## 4b. A crashing handler shows "Something went wrong" (only if `error_handler` swallows)

When a handler raises and your `error_handler` does not re-raise, the user gets
`DisunityServer.error_message` as an ephemeral message (a type-4 response, or a followup for acked
handlers). Set `error_message = None` to keep the old behavior (nothing sent). With the default
re-raising `error_handler` nothing changes. See [server.md](server.md).

---

## 5. Component `timeout` applies to acked components and modal submits too

`Component.is_expired` ([identifiers.py:119](src/disunity/identifiers.py:119)), enforced in
`dispatch` ([server.py:345](src/disunity/server.py:345)):
- `timeout` = seconds after the **creation time of the component's message**
  (`ctx.raw["message"]["timestamp"]`). `0.0` (default) = never.
- Enforced regardless of `requires_ack`, and for modal submits that carry a message.
- When expired the response is an ephemeral type-4 "This component has timed out." and the handler
  does **not** run (`global_after_interaction` still does).
- Interactions without `message` (e.g. a modal opened from a slash command) never expire.
- `global_check` and `global_before_interaction` run **before** the timeout check.

---

## 6. Interaction token & timing lifetimes

- **3 seconds:** the initial response (ack/defer or `callback`) must reach Discord within ~3s.
- **~15 minutes:** the token is valid for follow-ups/edits. After that `ctx.followup` raises
  `HTTPRequestError`; `Message.edit_as_webhook` translates Discord codes `10015`/`50027` into
  `ExpiredInteractionError` ([message.py:128](src/disunity/models/message.py:128)) and re-raises any other
  `HTTPRequestError`.
- `ctx.followup` and `ctx.edit_original` raise `InvalidMethodUse` if called before the interaction is acked
  ([context.py:260](src/disunity/models/context.py:260)).

---

## 7. Followup "Unknown Webhook" (10015) right after deferring

Right after the deferred response is returned, Discord sometimes hasn't processed it yet when the first
followup arrives, and answers `Unknown Webhook` (code 10015). `ctx.followup` handles this
([context.py:462](src/disunity/models/context.py:462)):
- It retries 10015 up to **3 times** (sleeping **0.5s, 1s, 2s**), only while within **10s** of
  `ctx.deferred_at`.
- It logs a **warning** including `ctx.timing_summary()` when a followup succeeded after retrying, and
  when it finally failed (then the `HTTPRequestError` is re-raised). If the deferral itself went out
  >3s after the interaction was created, the log hints that the token was already dead — the event
  loop was probably blocked.
- `ctx.followup` and `ctx.edit_original` / `get_original` / `delete_original` retry (they share
  `_webhook_request`); other calls using the token (`Message.edit_as_webhook`, ...) do not.
- Server side: a warning is logged when the initial response/deferral is ready >`late_response_warning`
  (2.5s) after creation ([server.py:410](src/disunity/server.py:410)). If you see these, something
  blocks the event loop or the handler is too slow before responding.

---

## 8. Async / ordering assumptions

- Acked handlers run as background tasks; the HTTP response (the defer) returns first and
  **concurrently**. Tasks are kept referenced and their unhandled exceptions are logged
  ([server.py:489](src/disunity/server.py:489)).
- `make_https_request` uses **one shared** `aiohttp.ClientSession`, created lazily on the running loop
  and closed by an `after_serving` hook ([server.py:157](src/disunity/server.py:157)). Creating it
  outside the serving loop is a problem — see #11.
- Client-credential tokens are cached in `self.config` until half their `expires_in` elapses
  ([server.py:192](src/disunity/server.py:192)).
- Handlers are plain methods on a **single shared package instance**. Mutable instance state is shared
  across all concurrent interactions — guard it if you mutate it.

---

## 9. `global_check` semantics are strict-`True`

`if check != True:` ([server.py:337](src/disunity/server.py:337)). Only the literal `True` proceeds.
- `True` → run the handler.
- A `dict` with a `"type"` key → that dict is the response; handler skipped.
- Anything else (including truthy `1`, `None`, `False`, a dict without `"type"`) → handler skipped and
  - **components** (and modal submits from a message) get `{"type": 6}`: silently acknowledged;
  - **commands** get a bare PONG (`{"type": 1}`) and Discord shows "interaction failed".
  To block a command visibly, return `await ctx.callback(..., ephemeral=True)`.

Hook/error ordering: `global_after_interaction` runs in the background after the handler **even if the
handler raised**, and is not called for autocomplete. `error_handler` is always called inside the
`except` block, also for exceptions raised by `global_after_interaction`. See [server.md](server.md).

---

## 10. Decorated methods must be `async`, and discovery skips dunders

- All four decorators raise `TypeError` at import time if the function isn't a coroutine function
  ([package.py:27](src/disunity/package.py:27)). `staticmethod`-wrapped coroutines are unwrapped.
- `unpack()` skips names that start **and** end with `__` ([package.py:150](src/disunity/package.py:150)).
- Undecorated coroutine methods are silently skipped.
- Registering the same command / component / autocomplete name twice logs a **warning** (last wins).
  Several `@Package.sub` for the same base and group merge instead of overwriting.

---

## 11. Sync `before_serving` runs in a worker thread

Quart runs **sync** `before_serving` functions in a worker thread (`ensure_async`), not on the
serving event loop. Anything that creates an `aiohttp.ClientSession`, `asyncio.Lock`/tasks, or
otherwise touches the loop — in a package `__init__` or `setup(app)` called from such a hook — binds to
the wrong loop (or none). Use an **async** `before_serving` hook:

```python
@server.before_serving
async def load_packages():          # async, so it runs on the serving loop
    for module in ...:
        server.load_package(module)
```

(`DisunityServer` itself re-creates its HTTP session when the running loop differs
([server.py:157](src/disunity/server.py:157)), but your own sessions/objects won't.)

---

## 12. Misc

- Only CHAT_INPUT slash commands are clearly supported; USER/MESSAGE context-menu commands are
  **UNVERIFIED** (`ctx.target_id` and the `get_target_*` helpers read the payload but are only unit tested). See [commands.md](commands.md).
- `ctx.values` for select menus are strings (option values are always sent as `str`).
- `quart.flask_patch` is not used anymore: `from quart import request`.

---

## 13. Components V2

Reference: [components.md](components.md#components-v2). Components V2 was tested live on Discord
(2026-11-29), except for what is listed under "UNVERIFIED" at the end of this section.

**Rules (all raise `errors.ComponentsV2Error`, a `DisunityError` and a `ValueError`)**

- **No `content` and no `embeds`.** A message using V2 has none of them; put text in a `TextDisplay` and
  rich blocks in a `Container` / `MediaGallery`. Passing non-empty `content` or non-empty `embeds`
  raises. `content=""`, `embeds=[]` and `None` are accepted but never sent. disunity never sends `content` / `embeds` keys
  in V2 mode (except the conversion body below).
- **A V2 message can't be empty.** A V2 `callback` (type 4 / 7) or `followup` without components, an
  edit with `components=[]`, and converting a legacy message to V2 without passing components all raise.
  Edits of a message that already is V2 may leave `components` out (they keep the current ones).
- **V2 is chosen by what you pass.** A top-level layout component switches to V2 automatically;
  `components_v2=True` is only needed for a message with just `ActionRow`s. Without V2, non-`ActionRow`
  objects in `components` are still silently dropped, as in 0.2.0.
- **The flag can't be removed, so edits of a V2 message stay V2.** `edit_original` after a V2 `callback`
  (type 4 or 7) or V2 edit, `Message.edit_as_webhook` / `edit_as_bot` on a message with
  `is_components_v2`, and `callback(response_type=7)` on a component whose message has the flag all re-send
  `flags: 32768`, so `content` / `embeds` raise there too, even if you did not pass a layout component.
  `edit_original` knows the original is V2 from the flag of the component's own message
  (`ctx.raw["message"]["flags"]`, for component interactions and modal submits from a message), from a V2
  callback (type 4 / 7) or V2 edit / returned flag on the same `ctx`; a legacy type 4 or 5 callback resets it.
  Otherwise pass `components_v2=True`.
- **A deferred response (type 5) can't be V2.** `callback(response_type=5, components=[TextDisplay(...)])`
  raises. Defer (`requires_ack=True`), then create the message with `await ctx.edit_original(components=[...])`
  or `ctx.followup`.
- **`callback` can't upload files.** Components that reference `attachment://...` raise in a type 4
  callback; use `followup` / `edit_original` with `attachments=[...]`. `UPDATE_MESSAGE` (type 7) may
  reference attachments the message already has (verified, no re-upload).
- **Attachments are not shown unless a component references them** (`File`, `Thumbnail`, `MediaGallery`,
  via `attachment://<filename>`; an `Attachment` object becomes that URL for you, resolved
  when the message is sent, so renaming the `Attachment` afterwards is honoured). `File` only supports
  `attachment://`. With `followup` every reference must match an uploaded `Attachment.filename`; with
  `edit_original(attachments=...)` the list is the full final one and is checked the same way; with
  `attachments=None` references are not checked.
- **4000 characters of text in total.** The `TextDisplay` contents of a whole message (including those
  inside `Section` and `Container`) or modal add up; over 4000 raises. A single `TextDisplay` is 1 to 4000.
- **Limits:** at most **40 components in total per message, nested ones included** (action rows, their
  buttons/selects, sections with their text displays and accessory, container children, ...; raises).
  `MediaGalleryItem`s don't count. `Container` takes 1 to 40 children (raises), `Section` 1 to 3 text
  displays, `MediaGallery` 1 to 10 items, `Modal` with a `Label`/`TextDisplay` 1 to 5 components and a title
  of at most 45 characters, `Label.label` 1 to 45.
- **`Message.attachments` is normally empty on a V2 message.** Discord's `attachments` field leaves out
  files that are only referenced by components (`File`, `MediaGallery`, `Thumbnail`), so the `Message`
  returned by `followup` / `edit_original` has `attachments == []` even though the files display and
  download fine. Don't use it to check what was uploaded.
- **A rejected initial callback shows only "didn't respond in time".** If Discord rejects the layout of the
  initial interaction response (`ctx.callback` / the handler's return value), the client shows "<bot>
  didn't respond in time" even though the server answered instantly, and Discord gives no error text. To
  debug a layout, send it through an acked handler (`requires_ack=True`, then `ctx.edit_original` or
  `ctx.followup`): those raise `HTTPRequestError` with Discord's message and error code.
- **`Thumbnail` is only valid as a `Section` accessory**, and **`Label` only in modals** (top level);
  disunity raises when you put them anywhere else.
- **Selects in modals:** `disabled=True` on a select inside a `Label` raises (Discord rejects it).
  Use `required=` instead. Read them with `ctx.modal_select_values(custom_id)`; `ctx.modal_value` only
  returns text input values.
- **`Label` drops the wrapped `UserTextInput`'s own `label`** (the `Label` carries it; the original object
  is not modified). A `UserTextInput(custom_id)` without a label outside a `Label` raises in `Modal`.
- Interaction followups and edits don't need `?with_components=true` on the webhook URL: application-owned
  webhooks can always send components.

**Verified on Discord (tested 2026-11-29)**

- A plain V2 callback (`Container`, `Section` + `Thumbnail`, `Separator`, `TextDisplay`, `MediaGallery` with
  a spoiler item, `Section` with a link-`Button` accessory) renders.
- User, role, mentionable and channel selects with `default_values` and `channel_types` work in V2 messages.
- `UPDATE_MESSAGE` works on a V2 message, and also converting a legacy message (`content` null + `embeds`
  `[]`).
- Modals with a `TextDisplay` and `Label`s (a text input whose own label is stripped, a string select, a
  user select) work, and `ctx.modal_value` / `ctx.modal_select_values` read the submission. Mixing a
  legacy action-row text input and a `Label` in one modal works too.
- Deferring, then `edit_original` with V2 works.
- A followup with uploaded `attachments` and the V2 flag works: `MediaGallery` and `File` referencing
  `attachment://<filename>` display and download. The Execute Webhook doc sentence that `files[n]` uploads
  fail with the V2 flag does not apply here. The returned `Message.attachments` was empty (see above).
- `UPDATE_MESSAGE` referencing attachments the message already has (no re-upload) works; both files kept
  showing.
- `Message.edit_as_webhook` on a V2 message works (flag re-sent), and so does converting a legacy followup
  with it (`content` null + `embeds` `[]`).
- `edit_original` converting a legacy original that has `content`: **without** clearing, Discord answers
  400, code `50035`, error code `MESSAGE_CANNOT_USE_LEGACY_FIELDS_WITH_COMPONENTS_V2` ("The 'content' field
  cannot be used when using MessageFlags.IS_COMPONENTS_V2"). disunity therefore sends `"content": null`
  and `"embeds": []` while it does not know the original is V2, and then the conversion works.
- Sending `content` null + `embeds` `[]` + the flag to a message that is already V2 is accepted, so the
  clearing is harmless when disunity's knowledge of the original is wrong.
- A `Container` with 41 children is rejected: `BASE_TYPE_BAD_LENGTH` "Must be between 1 and 40 in length"
  (at `components[0].components`). This is not in Discord's docs; disunity raises first.
- Nested components count toward the 40: 1 container + 39 text displays (40 in total) is accepted; 2
  containers x 25 text displays (52 in total, no single list over 40) is rejected with
  `COMPONENT_MAX_TOTAL_COMPONENTS_EXCEEDED` "Total number of components cannot exceed 40".
- A rejected initial callback shows "didn't respond in time" with no error text (see above).

**UNVERIFIED (not covered by Discord's docs, or not tested)**

- **Buttons / selects inside action rows and `Section` accessories counting toward the 40.** disunity
  counts them exactly like layout components; only nested `TextDisplay`s and `Container`s were tested.
- **A Text Input inside a `Label` keeping its own `label`**: disunity strips it (Discord deprecates it in
  favour of the `Label`).
- **Whether `content: ""` would be accepted** instead of null in a V2 body: disunity never sends it.
- **`Message.edit_as_bot`**: not tested live (only `edit_as_webhook` was).
- **Omitting the V2 flag when editing a V2 message.** Unknown what Discord does; disunity always re-sends
  the flag (preserving `SUPPRESS_EMBEDS` in `Message` edits).
