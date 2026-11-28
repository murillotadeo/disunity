import time

import pytest

from conftest import FAKE_MESSAGE, command_payload
from disunity import errors
from disunity.models import context as context_module
from disunity.models.context import Context

UNKNOWN_WEBHOOK = {"message": "Unknown Webhook", "code": 10015}


@pytest.fixture(autouse=True)
def fast_retries(monkeypatch):
    monkeypatch.setattr(context_module, "UNKNOWN_WEBHOOK_RETRY_DELAYS", (0, 0, 0))


def make_ctx(app):
    ctx = Context(app, command_payload("ping"))
    ctx.acked = True
    return ctx


def flaky(app, monkeypatch, failures, error=None):
    error = error or errors.HTTPRequestError(404, UNKNOWN_WEBHOOK)
    state = {"calls": 0}

    async def fake(method, url, **kwargs):
        state["calls"] += 1
        if state["calls"] <= failures:
            raise error
        return dict(FAKE_MESSAGE)

    monkeypatch.setattr(app, "make_https_request", fake)
    return state


async def test_followup_requires_ack(app):
    ctx = Context(app, command_payload("ping"))
    with pytest.raises(errors.InvalidMethodUse):
        await ctx.followup("hi")


async def test_followup_retries_unknown_webhook(app, monkeypatch):
    state = flaky(app, monkeypatch, 2)
    ctx = make_ctx(app)
    ctx.deferred_at = time.time()
    msg = await ctx.followup("hi")
    assert state["calls"] == 3
    assert msg.id == 1


async def test_followup_no_retry_without_deferred_at(app, monkeypatch):
    state = flaky(app, monkeypatch, 2)
    ctx = make_ctx(app)
    ctx.deferred_at = None
    with pytest.raises(errors.HTTPRequestError):
        await ctx.followup("hi")
    assert state["calls"] == 1


async def test_followup_no_retry_when_deferred_long_ago(app, monkeypatch):
    state = flaky(app, monkeypatch, 2)
    ctx = make_ctx(app)
    ctx.deferred_at = time.time() - 60
    with pytest.raises(errors.HTTPRequestError):
        await ctx.followup("hi")
    assert state["calls"] == 1


async def test_followup_gives_up_after_all_delays(app, monkeypatch):
    state = flaky(app, monkeypatch, 99)
    ctx = make_ctx(app)
    ctx.deferred_at = time.time()
    with pytest.raises(errors.HTTPRequestError):
        await ctx.followup("hi")
    assert state["calls"] == 4  # first try + 3 retries


async def test_followup_other_error_codes_not_retried(app, monkeypatch):
    err = errors.HTTPRequestError(400, {"message": "Bad", "code": 50035})
    state = flaky(app, monkeypatch, 2, err)
    ctx = make_ctx(app)
    ctx.deferred_at = time.time()
    with pytest.raises(errors.HTTPRequestError) as info:
        await ctx.followup("hi")
    assert info.value.code == 50035
    assert state["calls"] == 1
