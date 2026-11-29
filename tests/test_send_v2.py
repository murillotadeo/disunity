
import pytest

from conftest import FAKE_MESSAGE, command_payload, component_payload, modal_payload
from disunity import Attachment, Embed, errors
from disunity.models import (
    ActionRow,
    Button,
    Container,
    File,
    Label,
    MediaGallery,
    Message,
    RoleSelect,
    Section,
    Separator,
    TextDisplay,
    Thumbnail,
    UserTextInput,
)
from disunity.models import context as context_module
from disunity.models._v2 import attachment_refs, build_message_components
from disunity.models.context import Context
from disunity.models.interaction import Interaction

V2 = 32768
EPHEMERAL = 64
URL = "webhooks/123/interaction-token/messages/@original"
V2Error = errors.ComponentsV2Error


@pytest.fixture(autouse=True)
def fast_retries(monkeypatch):
    monkeypatch.setattr(context_module, "UNKNOWN_WEBHOOK_RETRY_DELAYS", (0, 0, 0))


@pytest.fixture
def ctx(app):
    ctx = Context(app, command_payload("ping"))
    ctx.acked = True
    return ctx


def row():
    return ActionRow([Button("a-1", "A")])


def text(s="hi"):
    return TextDisplay(s)


def v2_message(app, flags=V2, **extra):
    raw = {**FAKE_MESSAGE, "flags": flags, **extra}
    return Message(raw, app, "interaction-token")


# ---------------------------------------------------------------------- helper


def test_build_legacy_drops_non_rows():
    built, is_v2 = build_message_components([row(), "x", Button("a", "b")], force_v2=False, where="t")
    assert built == [row().to_dict()]
    assert is_v2 is False
    assert build_message_components(None, force_v2=False, where="t") == ([], False)
    assert build_message_components(row(), force_v2=False, where="t") == ([row().to_dict()], False)


def test_build_rejects_new_classes_at_top_level():
    for obj in (Thumbnail("u"), Label("l", UserTextInput("a"))):
        with pytest.raises(V2Error):
            build_message_components([obj], force_v2=False, where="t")
        with pytest.raises(V2Error):
            build_message_components([obj], force_v2=True, where="t")


def test_build_v2_rejects_other_top_level_types():
    for bad in ("text", Button("a", "b"), Embed(title="t")):
        with pytest.raises(V2Error, match=type(bad).__name__):
            build_message_components([text(), bad], force_v2=False, where="t")


def test_build_v2_limits():
    with pytest.raises(V2Error):
        build_message_components([text("a")] * 41, force_v2=True, where="t")
    build_message_components([text("a")] * 40, force_v2=True, where="t")
    with pytest.raises(V2Error, match="4000"):
        build_message_components(
            [text("a" * 3000), Container([text("b" * 1001)])], force_v2=False, where="t"
        )


def test_build_v2_counts_nested_components():
    # 1 container + 39 texts = 40: accepted; Discord rejected 2 x (1 + 25).
    build_message_components([Container([text("a")] * 39)], force_v2=False, where="t")
    with pytest.raises(V2Error, match="including nested"):
        build_message_components(
            [Container([text("a")] * 25), Container([text("b")] * 25)], force_v2=False, where="t"
        )
    # buttons inside a row count too
    with pytest.raises(V2Error, match="including nested"):
        build_message_components(
            [Container([text("a")] * 34), row(), ActionRow([Button(f"b-{i}", "b") for i in range(5)])],
            force_v2=False,
            where="t",
        )


def test_media_gallery_items_do_not_count():
    gallery = MediaGallery(["https://x/1.png"] * 10)
    build_message_components([Container([text("a")] * 38), gallery], force_v2=False, where="t")


def test_attachment_refs():
    att = Attachment("pic.png", b"")
    comps = [
        Container([Section("s", Thumbnail(att)), MediaGallery([att, "https://x/y.png"])]),
        File("doc.txt"),
        text(),
    ]
    assert attachment_refs(comps) == {"pic.png", "doc.txt"}
    assert attachment_refs(None) == set()


# -------------------------------------------------------------------- callback


async def test_callback_legacy_unchanged(ctx):
    body = await ctx.callback("hi", components=row(), ephemeral=True)
    assert body == {
        "type": 4,
        "data": {
            "content": "hi",
            "embeds": [],
            "components": [row().to_dict()],
            "flags": EPHEMERAL,
        },
    }
    assert list(body["data"]) == ["content", "embeds", "components", "flags"]


async def test_callback_auto_flags_v2(ctx):
    body = await ctx.callback(components=[text("hi"), row()])
    assert body == {
        "type": 4,
        "data": {"components": [text("hi").to_dict(), row().to_dict()], "flags": V2},
    }


async def test_callback_v2_ephemeral_and_mentions(ctx):
    body = await ctx.callback(
        components=text(), ephemeral=True, allowed_mentions={"parse": []}
    )
    assert body["data"] == {
        "components": [text().to_dict()],
        "flags": V2 | EPHEMERAL,
        "allowed_mentions": {"parse": []},
    }


async def test_callback_components_v2_flag_with_only_rows(ctx):
    body = await ctx.callback(components=row(), components_v2=True)
    assert body["data"] == {"components": [row().to_dict()], "flags": V2}


async def test_callback_v2_rejects_content_and_embeds(ctx):
    with pytest.raises(V2Error, match="TextDisplay"):
        await ctx.callback("hi", components=text())
    with pytest.raises(V2Error):
        await ctx.callback(embeds=Embed(title="t"), components=text())
    with pytest.raises(V2Error):
        await ctx.callback(embeds=[Embed(title="t")], components_v2=True)
    assert (await ctx.callback(embeds=[], components=text()))["data"]["flags"] == V2


async def test_callback_v2_rejects_deferred_channel_message(ctx):
    with pytest.raises(V2Error, match="edit_original"):
        await ctx.callback(components=text(), response_type=5)


async def test_callback_v2_rejects_attachment_refs(ctx):
    with pytest.raises(V2Error, match="followup"):
        await ctx.callback(components=File("a.txt"))


async def test_callback_update_message_on_v2_message_forces_flag(app):
    payload = component_payload("btn-1")
    payload["message"]["flags"] = V2
    ctx = Context(app, payload)
    body = await ctx.callback(components=row(), response_type=7)
    assert body == {"type": 7, "data": {"components": [row().to_dict()], "flags": V2}}
    with pytest.raises(V2Error):
        await ctx.callback("text", response_type=7)


async def test_callback_update_message_on_legacy_message_unchanged(app):
    ctx = Context(app, component_payload("btn-1"))
    body = await ctx.callback("x", components=row(), response_type=7)
    assert body["data"] == {"content": "x", "embeds": [], "components": [row().to_dict()]}


async def test_callback_marks_original_v2(app):
    ctx = Context(app, command_payload("ping"))
    assert ctx._original_is_v2 is False
    await ctx.callback("legacy")
    assert ctx._original_is_v2 is False
    await ctx.callback(components=text())
    assert ctx._original_is_v2 is True


# -------------------------------------------------------------------- followup


async def test_followup_legacy_unchanged(app, ctx):
    await ctx.followup("hi", components=row(), ephemeral=True)
    method, url, payload, files = app.http_calls[0]
    assert payload == {
        "content": "hi",
        "embeds": [],
        "components": [row().to_dict()],
        "attachments": [],
        "flags": EPHEMERAL,
    }
    assert files is None


async def test_followup_auto_flags_v2(app, ctx):
    await ctx.followup(components=[text(), row()])
    payload = app.http_calls[0][2]
    assert payload == {
        "components": [text().to_dict(), row().to_dict()],
        "attachments": [],
        "flags": V2,
    }


async def test_followup_v2_ephemeral_and_forced(app, ctx):
    await ctx.followup(components=row(), components_v2=True, ephemeral=True)
    assert app.http_calls[0][2]["flags"] == V2 | EPHEMERAL


async def test_followup_v2_rejects_content_and_embeds(app, ctx):
    with pytest.raises(V2Error):
        await ctx.followup("hi", components=text())
    with pytest.raises(V2Error):
        await ctx.followup(embeds=Embed(title="t"), components=text())
    assert app.http_calls == []


async def test_followup_v2_attachment_validation(app, ctx):
    att = Attachment("pic.png", b"png")
    comps = Container([MediaGallery([att]), File("doc.txt")])
    with pytest.raises(V2Error, match="doc.txt"):
        await ctx.followup(components=comps, attachments=att)
    assert app.http_calls == []

    doc = Attachment("doc.txt", b"doc")
    await ctx.followup(components=comps, attachments=[att, doc])
    _, _, payload, files = app.http_calls[0]
    assert payload["attachments"] == [
        {"id": 0, "filename": "pic.png"},
        {"id": 1, "filename": "doc.txt"},
    ]
    assert files == [
        {"id": 0, "filename": "pic.png", "content": b"png"},
        {"id": 1, "filename": "doc.txt", "content": b"doc"},
    ]


async def test_followup_still_requires_ack(app):
    ctx = Context(app, command_payload("ping"))
    with pytest.raises(errors.InvalidMethodUse):
        await ctx.followup(components=text())


# --------------------------------------------------------------- edit_original


async def test_edit_original_auto_v2(app, ctx):
    msg = await ctx.edit_original(components=[text(), Separator()])
    assert app.http_calls == [
        (
            "PATCH",
            URL,
            {
                "components": [text().to_dict(), Separator().to_dict()],
                "flags": V2,
                "content": None, "embeds": [],
            },
            None,
        )
    ]
    assert isinstance(msg, Message)
    assert ctx._original_is_v2 is True


async def test_edit_original_components_v2_with_only_rows(app, ctx):
    await ctx.edit_original(components=row(), components_v2=True)
    assert app.http_calls[0][2] == {
        "components": [row().to_dict()],
        "flags": V2,
        "content": None, "embeds": [],
    }


async def test_edit_original_v2_rejects_content_and_embeds(app, ctx):
    with pytest.raises(V2Error):
        await ctx.edit_original(content="x", components=text())
    with pytest.raises(V2Error):
        await ctx.edit_original(embeds=[Embed(title="t")], components=text())
    await ctx.edit_original(embeds=[], components=text())
    # only the conversion clears them; the passed embeds=[] is not what is sent
    assert app.http_calls[0][2]["embeds"] == []
    assert app.http_calls[0][2]["content"] is None
    assert app.http_calls[0][2]["flags"] == V2


async def test_edit_original_after_v2_callback_stays_v2(app):
    ctx = Context(app, command_payload("ping"))
    await ctx.callback(components=text())
    await ctx.edit_original(components=row())
    assert app.http_calls[0][2] == {"components": [row().to_dict()], "flags": V2}
    with pytest.raises(V2Error):
        await ctx.edit_original(content="x")


async def test_edit_original_v2_without_components_only_sends_flag_when_known(app, ctx):
    ctx._original_is_v2 = True
    await ctx.edit_original(allowed_mentions={"parse": []})
    assert app.http_calls[0][2] == {"flags": V2, "allowed_mentions": {"parse": []}}


async def test_edit_original_detects_v2_from_returned_message(app, ctx, monkeypatch):
    async def fake(method, url, **kwargs):
        return {**FAKE_MESSAGE, "flags": V2}

    monkeypatch.setattr(app, "make_https_request", fake)
    await ctx.edit_original(content="legacy edit")
    assert ctx._original_is_v2 is True


async def test_edit_original_v2_attachment_refs(app, ctx):
    comps = File("doc.txt")
    # attachments not given: retained attachments unknown, no validation
    await ctx.edit_original(components=comps)
    assert app.http_calls[0][2] == {"components": [comps.to_dict()], "flags": V2, "content": None, "embeds": []}
    with pytest.raises(V2Error, match="doc.txt"):
        await ctx.edit_original(components=comps, attachments=[])
    with pytest.raises(V2Error):
        await ctx.edit_original(components=comps, attachments=Attachment("other.txt", b""))
    await ctx.edit_original(components=comps, attachments=Attachment("doc.txt", b"d"))
    _, _, payload, files = app.http_calls[1]
    assert payload == {
        "components": [comps.to_dict()],
        "flags": V2,
        "attachments": [{"id": 0, "filename": "doc.txt"}],
    }
    assert files == [{"id": 0, "filename": "doc.txt", "content": b"d"}]


async def test_edit_original_legacy_unchanged(app, ctx):
    await ctx.edit_original(content="x", embeds=[], components=row())
    assert app.http_calls[0][2] == {"content": "x", "embeds": [], "components": [row().to_dict()]}
    assert ctx._original_is_v2 is False


# --------------------------------------------------------------------- Message


def test_message_flags(app):
    assert Message(dict(FAKE_MESSAGE), app).flags == 0
    assert Message(dict(FAKE_MESSAGE), app).is_components_v2 is False
    msg = v2_message(app, flags=V2 | 4)
    assert msg.flags == V2 | 4
    assert msg.is_components_v2 is True
    msg.remake(dict(FAKE_MESSAGE))
    assert msg.flags == 0
    assert msg.is_components_v2 is False


async def test_edit_as_webhook_on_v2_message_keeps_flag(app):
    msg = v2_message(app)
    await msg.edit_as_webhook(components=[text("new")])
    method, url, payload, _ = app.http_calls[0]
    assert (method, url) == ("PATCH", "webhooks/123/interaction-token/messages/1")
    assert payload == {"components": [text("new").to_dict()], "flags": V2}


async def test_edit_as_bot_on_v2_message_preserves_suppress_embeds(app):
    msg = v2_message(app, flags=V2 | 4)
    await msg.edit_as_bot(components=row())
    method, url, payload, _ = app.http_calls[0]
    assert (method, url) == ("PATCH", "channels/2/messages/1")
    assert payload == {"components": [row().to_dict()], "flags": V2 | 4}


async def test_edit_v2_message_rejects_content_and_embeds(app):
    msg = v2_message(app)
    with pytest.raises(V2Error):
        await msg.edit_as_bot(content="x")
    with pytest.raises(V2Error):
        await msg.edit_as_webhook(embeds=Embed(title="t"))
    assert app.http_calls == []


async def test_edit_converts_legacy_message(app):
    msg = Message(dict(FAKE_MESSAGE, flags=4), app, "interaction-token")
    await msg.edit_as_bot(components=[text("converted")])
    assert app.http_calls[0][2] == {
        "components": [text("converted").to_dict()],
        "flags": V2 | 4,
        "content": None,
        "embeds": [],
    }
    # the fake response has no flag, so the message is still legacy afterwards
    await msg.edit_as_webhook(components=row(), components_v2=True)
    assert app.http_calls[1][2]["content"] is None


async def test_edit_legacy_message_unchanged(app):
    msg = Message(dict(FAKE_MESSAGE), app, "interaction-token")
    assert await msg.edit_as_bot() is msg
    assert app.http_calls == []
    await msg.edit_as_bot(content="x", components=row())
    assert app.http_calls[0][2] == {"content": "x", "components": [row().to_dict()]}
    assert Message._build_edit_body("x", None, None) == {"content": "x"}


async def test_edit_v2_message_without_components_sends_flag_only(app):
    msg = v2_message(app)
    await msg.edit_as_bot(embeds=[])
    assert app.http_calls[0][2] == {"flags": V2}


# ----------------------------------------------------------------- modal submit


def test_modal_submit_with_labels():
    submitted = [
        {"type": 10, "id": 1, "content": "intro"},
        {
            "type": 18,
            "id": 2,
            "component": {"type": 4, "id": 3, "custom_id": "name", "value": "Ada"},
        },
        {
            "type": 18,
            "id": 4,
            "component": {"type": 6, "id": 5, "custom_id": "role", "values": ["10", "11"]},
        },
    ]
    interaction = Interaction(modal_payload("m-1", submitted))
    assert interaction.modal_value("name") == "Ada"
    assert interaction.modal_select_values("role") == ["10", "11"]
    assert interaction.modal_select_values("missing") == []
    assert interaction.modal_select_values("name") == []
    assert interaction.modal_value("missing", "dflt") == "dflt"


def test_modal_select_values_on_non_modal_interaction():
    interaction = Interaction(component_payload("btn-1"))
    assert interaction.modal_select_values("x") == []


def test_modal_round_trip_shapes():
    # the Label payload we send is what Discord echoes back, minus the extras
    label = Label("Role", RoleSelect("role"))
    assert label.to_dict()["component"]["custom_id"] == "role"


# ------------------------------------------------------------ review follow-ups


async def test_edit_v2_message_without_changes_sends_nothing(app):
    msg = v2_message(app)
    assert await msg.edit_as_webhook() is msg
    assert await msg.edit_as_bot() is msg
    assert app.http_calls == []


async def test_callback_update_message_converts_legacy_message(app):
    ctx = Context(app, component_payload("btn-1"))
    body = await ctx.callback(components=text(), response_type=7)
    assert body == {
        "type": 7,
        "data": {
            "components": [text().to_dict()],
            "flags": V2,
            "content": None,
            "embeds": [],
        },
    }


async def test_callback_update_message_may_reference_existing_attachments(app):
    payload = component_payload("btn-1")
    payload["message"]["flags"] = V2
    ctx = Context(app, payload)
    body = await ctx.callback(components=File("a.txt"), response_type=7)
    assert body["data"]["components"][0]["file"] == {"url": "attachment://a.txt"}


async def test_edit_original_clears_legacy_fields_only_until_known_v2(app, ctx):
    await ctx.edit_original(components=text())
    assert app.http_calls[0][2]["content"] is None
    await ctx.edit_original(components=text())
    assert app.http_calls[1][2] == {"components": [text().to_dict()], "flags": V2}


async def test_component_on_v2_message_starts_known_v2(app):
    payload = component_payload("btn-1")
    payload["message"]["flags"] = V2
    ctx = Context(app, payload)
    ctx.acked = True
    await ctx.edit_original(components=row())
    assert app.http_calls[0][2] == {"components": [row().to_dict()], "flags": V2}
    with pytest.raises(V2Error):
        await ctx.edit_original(content="x")


async def test_legacy_new_message_callback_resets_tracking(app):
    payload = component_payload("btn-1")
    payload["message"]["flags"] = V2
    ctx = Context(app, payload)
    await ctx.callback("new legacy message")
    assert ctx._original_is_v2 is False


# ------------------------------------------------------------- review follow-ups


def v2_ctx(app):
    payload = component_payload("btn-1")
    payload["message"]["flags"] = V2
    ctx = Context(app, payload)
    return ctx


async def test_deferred_channel_message_resets_tracking(app):
    ctx = v2_ctx(app)
    assert ctx._message_is_v2 is True
    assert ctx._original_is_v2 is True
    await ctx.callback(response_type=5)
    assert ctx._original_is_v2 is False
    await ctx.edit_original(content="done")
    assert app.http_calls[0][2] == {"content": "done"}


async def test_edit_original_accepts_generator(app, ctx):
    await ctx.edit_original(components=(c for c in [text(), Separator()]))
    assert app.http_calls[0][2]["components"] == [text().to_dict(), Separator().to_dict()]
    await ctx.edit_original(components=(c for c in [row()]))
    assert app.http_calls[1][2]["components"] == [row().to_dict()]


async def test_edit_original_legacy_generator(app, ctx):
    await ctx.edit_original(content="x", components=(c for c in [row()]))
    assert app.http_calls[0][2] == {"content": "x", "components": [row().to_dict()]}


async def test_followup_generator_runs_attachment_check(app, ctx):
    att = Attachment("pic.png", b"png")
    with pytest.raises(V2Error, match="doc.txt"):
        await ctx.followup(
            components=(c for c in [MediaGallery([att]), File("doc.txt")]), attachments=att
        )
    assert app.http_calls == []


async def test_callback_generator(ctx):
    body = await ctx.callback(components=(c for c in [text()]))
    assert body["data"]["components"] == [text().to_dict()]


async def test_message_edit_with_generator(app):
    await v2_message(app).edit_as_webhook(components=(c for c in [text("new")]))
    assert app.http_calls[0][2] == {"components": [text("new").to_dict()], "flags": V2}
    await Message({**FAKE_MESSAGE}, app, "t").edit_as_webhook(
        components=(c for c in [text("a"), text("b")])
    )
    assert app.http_calls[1][2]["components"] == [text("a").to_dict(), text("b").to_dict()]
    await Message({**FAKE_MESSAGE}, app, "t").edit_as_bot(components=(c for c in [row()]))
    assert app.http_calls[2][2] == {"components": [row().to_dict()]}


async def test_empty_v2_callback_raises(ctx):
    for response_type in (4, 7):
        with pytest.raises(V2Error, match="at least one component"):
            await ctx.callback(components_v2=True, response_type=response_type)
    with pytest.raises(V2Error):
        await ctx.callback(components=[], components_v2=True)


async def test_empty_v2_update_on_v2_message_raises(app):
    with pytest.raises(V2Error):
        await v2_ctx(app).callback(response_type=7)


async def test_legacy_callback_without_components_still_works(ctx):
    body = await ctx.callback("hi")
    assert body["data"]["components"] == []


async def test_empty_v2_followup_raises(app, ctx):
    with pytest.raises(V2Error, match="at least one component"):
        await ctx.followup(components_v2=True)
    assert app.http_calls == []


async def test_empty_v2_edit_original_raises(app, ctx):
    with pytest.raises(V2Error):
        await ctx.edit_original(components=[], components_v2=True)
    with pytest.raises(V2Error, match="converting"):
        await ctx.edit_original(components_v2=True)  # converting, no components
    assert app.http_calls == []
    # Legacy still clears components
    await ctx.edit_original(components=[])
    assert app.http_calls[0][2] == {"components": []}


async def test_known_v2_edit_original_without_components_allowed(app):
    ctx = v2_ctx(app)
    ctx.acked = True
    await ctx.edit_original(allowed_mentions={"parse": []})
    assert app.http_calls[0][2] == {"flags": V2, "allowed_mentions": {"parse": []}}
    with pytest.raises(V2Error):
        await ctx.edit_original(components=[])


async def test_empty_v2_message_edit_raises(app):
    with pytest.raises(V2Error):
        await v2_message(app).edit_as_webhook(components=[])
    with pytest.raises(V2Error):
        await v2_message(app).edit_as_bot(components=[])
    legacy = Message({**FAKE_MESSAGE}, app, "t")
    with pytest.raises(V2Error):
        await legacy.edit_as_webhook(components_v2=True)
    with pytest.raises(V2Error):
        await legacy.edit_as_bot(components=[], components_v2=True)
    assert app.http_calls == []
    # legacy clearing and known-V2 edits without components still work
    await legacy.edit_as_webhook(components=[])
    assert app.http_calls[0][2] == {"components": []}
    await v2_message(app).edit_as_webhook(embeds=[])
    assert app.http_calls[1][2] == {"flags": V2}


async def test_empty_string_content_allowed_in_v2(ctx):
    body = await ctx.callback(content="", components=[text()])
    assert "content" not in body["data"]
    with pytest.raises(V2Error):
        await ctx.callback(content="x", components=[text()])
