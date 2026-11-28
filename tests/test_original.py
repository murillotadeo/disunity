import time

import pytest

from disunity import Attachment, Embed, errors
from disunity.models import Button, ButtonStyles, Message
from disunity.models import context as context_module
from disunity.models.components import ActionRow
from disunity.models.context import Context
from conftest import FAKE_MESSAGE, command_payload

URL = "webhooks/123/interaction-token/messages/@original"
UNKNOWN_WEBHOOK = {"message": "Unknown Webhook", "code": 10015}


@pytest.fixture(autouse=True)
def fast_retries(monkeypatch):
    monkeypatch.setattr(context_module, "UNKNOWN_WEBHOOK_RETRY_DELAYS", (0, 0, 0))


@pytest.fixture
def ctx(app):
    ctx = Context(app, command_payload("ping"))
    ctx.acked = True
    return ctx


def row():
    return ActionRow([Button("a-1", "A", ButtonStyles.PRIMARY)])


async def test_edit_original_only_sends_given_fields(app, ctx):
    msg = await ctx.edit_original(content="new")
    assert isinstance(msg, Message)
    assert app.http_calls == [("PATCH", URL, {"content": "new"}, None)]


async def test_edit_original_empty_call_sends_empty_body(app, ctx):
    await ctx.edit_original()
    assert app.http_calls == [("PATCH", URL, {}, None)]


async def test_edit_original_content_is_str(app, ctx):
    await ctx.edit_original(content=5)
    assert app.http_calls[0][2] == {"content": "5"}


async def test_edit_original_embeds_single_and_list(app, ctx):
    emb = Embed(title="t")
    await ctx.edit_original(embeds=emb)
    await ctx.edit_original(embeds=[emb, emb])
    await ctx.edit_original(embeds=[])
    assert app.http_calls[0][2] == {"embeds": [emb.as_dict()]}
    assert app.http_calls[1][2] == {"embeds": [emb.as_dict()] * 2}
    assert app.http_calls[2][2] == {"embeds": []}


async def test_edit_original_components(app, ctx):
    await ctx.edit_original(components=row())
    assert app.http_calls[0][2] == {"components": [row().to_dict()]}


async def test_edit_original_empty_components_clears(app, ctx):
    await ctx.edit_original(components=[])
    assert app.http_calls[0][2] == {"components": []}


async def test_edit_original_allowed_mentions(app, ctx):
    await ctx.edit_original(allowed_mentions={"parse": []})
    assert app.http_calls[0][2] == {"allowed_mentions": {"parse": []}}


async def test_edit_original_attachments_upload_files(app, ctx):
    a = Attachment("a.txt", b"aaa", "desc")
    b = Attachment("b.txt", b"bbb")
    await ctx.edit_original(attachments=[a, b])
    method, url, payload, files = app.http_calls[0]
    assert (method, url) == ("PATCH", URL)
    assert payload == {
        "attachments": [
            {"id": 0, "filename": "a.txt", "description": "desc"},
            {"id": 1, "filename": "b.txt"},
        ]
    }
    assert files == [
        {"id": 0, "filename": "a.txt", "content": b"aaa"},
        {"id": 1, "filename": "b.txt", "content": b"bbb"},
    ]


async def test_edit_original_single_attachment(app, ctx):
    await ctx.edit_original(attachments=Attachment("a.txt", b"aaa"))
    assert app.http_calls[0][2] == {"attachments": [{"id": 0, "filename": "a.txt"}]}
    assert len(app.http_calls[0][3]) == 1


async def test_edit_original_empty_attachments_clears_without_files(app, ctx):
    await ctx.edit_original(attachments=[])
    assert app.http_calls[0][2:] == ({"attachments": []}, None)


async def test_edit_original_requires_ack(app):
    ctx = Context(app, command_payload("ping"))
    with pytest.raises(errors.InvalidMethodUse):
        await ctx.edit_original("hi")
    assert app.http_calls == []


async def test_get_original(app, ctx):
    msg = await ctx.get_original()
    assert isinstance(msg, Message)
    assert msg.id == int(FAKE_MESSAGE["id"])
    assert msg.interaction_token == "interaction-token"
    assert app.http_calls == [("GET", URL, None, None)]


async def test_delete_original(app, ctx):
    assert await ctx.delete_original() is None
    assert app.http_calls == [("DELETE", URL, None, None)]


async def test_edit_original_retries_unknown_webhook(app, ctx, monkeypatch):
    calls = []

    async def fake(method, url, **kwargs):
        calls.append((method, url))
        if len(calls) <= 2:
            raise errors.HTTPRequestError(404, UNKNOWN_WEBHOOK)
        return dict(FAKE_MESSAGE)

    monkeypatch.setattr(app, "make_https_request", fake)
    ctx.deferred_at = time.time()
    msg = await ctx.edit_original("x")
    assert msg.id == 1
    assert calls == [("PATCH", URL)] * 3


async def test_edit_original_no_retry_when_not_recently_deferred(app, ctx, monkeypatch):
    calls = []

    async def fake(method, url, **kwargs):
        calls.append(1)
        raise errors.HTTPRequestError(404, UNKNOWN_WEBHOOK)

    monkeypatch.setattr(app, "make_https_request", fake)
    with pytest.raises(errors.HTTPRequestError):
        await ctx.edit_original("x")
    assert len(calls) == 1
