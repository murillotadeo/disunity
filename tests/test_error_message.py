import logging

import pytest

from conftest import command_payload, component_payload
from disunity import Package

FALLBACK = {
    "type": 4,
    "data": {"content": "Something went wrong. Please try again later.", "flags": 64},
}


@pytest.fixture
def swallow(app):
    seen = []
    app.error_handler = seen.append
    return seen


@pytest.fixture
def after_calls(app):
    calls = []

    async def after(ctx):
        calls.append(ctx)

    app.global_after_interaction = after
    return calls


def add_boom_component(package, app):
    # components are registered on the cache at register_package time
    class Extra(Package):
        @Package.component("cboom")
        async def cboom(self, ctx):
            raise RuntimeError("cboom")

        @Package.component("cboomack", requires_ack=True)
        async def cboomack(self, ctx):
            raise RuntimeError("cboomack")

        @Package.command("none")
        async def none(self, ctx):
            return None

    app.register_package(Extra())


def test_default_error_message(app):
    assert app.error_message == "Something went wrong. Please try again later."


async def test_command_fallback(app, swallow, post_interaction, client):
    resp = await post_interaction(client, command_payload("boom"))
    assert await resp.get_json() == FALLBACK
    assert [str(e) for e in swallow] == ["boom"]


async def test_component_fallback(app, package, swallow, post_interaction, client):
    add_boom_component(package, app)
    resp = await post_interaction(client, component_payload("cboom-1"))
    assert await resp.get_json() == FALLBACK


async def test_custom_error_message(app, swallow, post_interaction, client):
    app.error_message = "oops"
    resp = await post_interaction(client, command_payload("boom"))
    assert (await resp.get_json())["data"]["content"] == "oops"


async def test_no_fallback_when_error_message_none(app, swallow, post_interaction, client):
    app.error_message = None
    resp = await post_interaction(client, command_payload("boom"))
    assert await resp.get_json() is None
    assert len(swallow) == 1


async def test_default_reraising_error_handler_unchanged(app):
    with pytest.raises(RuntimeError, match="boom"):
        await app.dispatch(command_payload("boom"))


async def test_no_warning_when_handler_returns_dict_or_raised(
    app, swallow, post_interaction, client, caplog
):
    with caplog.at_level(logging.WARNING, logger="disunity.server"):
        await post_interaction(client, command_payload("boom"))
    assert "instead of an interaction response" not in caplog.text


async def test_returning_none_without_raising_still_warns(
    app, package, post_interaction, client, caplog
):
    add_boom_component(package, app)
    with caplog.at_level(logging.WARNING, logger="disunity.server"):
        resp = await post_interaction(client, command_payload("none"))
    assert await resp.get_json() is None
    assert "instead of an interaction response" in caplog.text


async def test_after_hook_still_runs_with_fallback(
    app, swallow, post_interaction, client, drain, after_calls
):
    await post_interaction(client, command_payload("boom"))
    await drain()
    assert len(after_calls) == 1


async def test_deferred_fallback_followup_once(
    app, swallow, post_interaction, client, drain, after_calls
):
    resp = await post_interaction(client, command_payload("boomack"))
    assert (await resp.get_json())["type"] == 5
    await drain()
    assert len(app.http_calls) == 1
    method, url, payload, _ = app.http_calls[0]
    assert (method, url) == ("POST", "webhooks/123/interaction-token")
    assert payload["content"] == "Something went wrong. Please try again later."
    assert payload["flags"] == 64
    assert len(swallow) == 1
    assert len(after_calls) == 1


async def test_deferred_component_fallback(app, package, swallow, post_interaction, client, drain):
    add_boom_component(package, app)
    await post_interaction(client, component_payload("cboomack-1"))
    await drain()
    assert len(app.http_calls) == 1
    assert app.http_calls[0][2]["flags"] == 64


async def test_deferred_no_followup_when_error_message_none(
    app, swallow, post_interaction, client, drain, after_calls
):
    app.error_message = None
    await post_interaction(client, command_payload("boomack"))
    await drain()
    assert app.http_calls == []
    assert len(after_calls) == 1


async def test_deferred_no_followup_without_error(app, package, post_interaction, client, drain):
    await post_interaction(client, command_payload("slowpub"))
    await drain()
    # only the handler's own followup
    assert [c[2]["content"] for c in app.http_calls] == ["done"]


async def test_deferred_followup_failure_logged_and_error_handler_not_called_again(
    app, swallow, post_interaction, client, drain, after_calls, monkeypatch, caplog
):
    async def failing(method, url, **kwargs):
        raise RuntimeError("discord down")

    monkeypatch.setattr(app, "make_https_request", failing)
    with caplog.at_level(logging.ERROR, logger="disunity.server"):
        await post_interaction(client, command_payload("boomack"))
        await drain()
    assert [str(e) for e in swallow] == ["boomack"]
    assert "Could not send the error message" in caplog.text
    assert len(after_calls) == 1


async def test_deferred_default_handler_reraises_no_fallback(
    app, post_interaction, client, drain, after_calls, caplog
):
    with caplog.at_level(logging.ERROR, logger="disunity.server"):
        await post_interaction(client, command_payload("boomack"))
        await drain()
    assert app.http_calls == []
    assert "Unhandled exception in background interaction task" in caplog.text
    assert len(after_calls) == 1


async def test_autocomplete_unchanged_on_error(app, package, swallow, post_interaction, client):
    from conftest import autocomplete_payload

    class Extra(Package):
        @Package.autocomplete("acboom")
        async def acboom(self, ctx):
            raise RuntimeError("ac")

    app.register_package(Extra())
    resp = await post_interaction(
        client, autocomplete_payload("acboom", [{"name": "x", "type": 3, "value": "", "focused": True}])
    )
    assert await resp.get_json() == {"type": 8, "data": {"choices": []}}
    assert len(swallow) == 1


async def test_deferred_fallback_skipped_for_dead_token(app, monkeypatch):
    """A crash caused by an expired token must not trigger a (doomed) fallback followup."""
    import asyncio
    import time

    from disunity import errors
    from disunity.identifiers import Command
    from disunity.models.context import Context

    calls = []

    async def fake_request(method, url, **kwargs):
        calls.append(url)
        return {"id": "1", "channel_id": "2", "content": "", "embeds": [], "components": []}

    monkeypatch.setattr(app, "make_https_request", fake_request)
    monkeypatch.setattr(app, "error_handler", lambda exc: None)

    async def boom(ctx):
        raise errors.HTTPRequestError(404, {"message": "Unknown Webhook", "code": 10015})

    from conftest import command_payload

    ctx = Context(app, command_payload("x"))
    ctx.acked = True
    ctx.deferred_at = time.time()
    await app._run_deferred(Command("x", boom, True), ctx)
    await asyncio.sleep(0)
    assert calls == []
