import pytest

from disunity import errors
from conftest import command_payload, names


async def test_plain_command_returns_callback(client, post_interaction, package):
    resp = await post_interaction(client, command_payload("ping"))
    body = await resp.get_json()
    assert body["type"] == 4
    assert body["data"]["content"] == "pong"
    assert names(package) == ["ping"]


async def test_command_options_populated(client, post_interaction, package):
    opts = [{"name": "amount", "type": 4, "value": 5}, {"name": "who", "type": 3, "value": "x"}]
    await post_interaction(client, command_payload("opts", opts))
    ctx = package.calls[0][1]
    assert ctx.options == {"amount": 5, "who": "x"}


async def test_ack_ephemeral_command(client, post_interaction, package, drain, app):
    resp = await post_interaction(client, command_payload("slow"))
    assert await resp.get_json() == {"type": 5, "data": {"flags": 64}}
    await drain()
    assert names(package) == ["slow"]
    assert len(app.http_calls) == 1
    method, url, payload, _ = app.http_calls[0]
    assert method == "POST"
    assert url == "webhooks/123/interaction-token"
    assert payload["content"] == "done"


async def test_ack_without_ephemeral_has_no_data(client, post_interaction, drain):
    resp = await post_interaction(client, command_payload("slowpub"))
    body = await resp.get_json()
    assert body == {"type": 5}
    assert "data" not in body
    await drain()


async def test_unknown_command_raises(app):
    with pytest.raises(errors.CommandNotFound):
        await app.dispatch(command_payload("nope"))
