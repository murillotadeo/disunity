import pytest

from conftest import command_payload, component_payload, names


@pytest.fixture
def after_calls(app):
    calls = []

    async def after(ctx):
        calls.append(ctx)

    app.global_after_interaction = after
    return calls


async def test_global_check_dict_is_response(app, package, post_interaction, client):
    async def check(ctx):
        return {"type": 4, "data": {"content": "denied"}}

    app.global_check = check
    resp = await post_interaction(client, command_payload("ping"))
    assert (await resp.get_json())["data"]["content"] == "denied"
    assert package.calls == []


async def test_global_check_false_component_silent_ack(app, package, post_interaction, client):
    async def check(ctx):
        return False

    app.global_check = check
    resp = await post_interaction(client, component_payload("btn-1"))
    assert await resp.get_json() == {"type": 6}
    assert package.calls == []


async def test_global_check_false_command_does_not_run(app, package, post_interaction, client):
    async def check(ctx):
        return False

    app.global_check = check
    resp = await post_interaction(client, command_payload("ping"))
    assert resp.status_code == 200
    assert package.calls == []


async def test_before_interaction_called(app, post_interaction, client):
    seen = []

    async def before(ctx):
        seen.append(ctx.command_name)

    app.global_before_interaction = before
    await post_interaction(client, command_payload("ping"))
    assert seen == ["ping"]


async def test_after_interaction_non_ack(client, post_interaction, drain, after_calls):
    await post_interaction(client, command_payload("ping"))
    await drain()
    assert len(after_calls) == 1


async def test_after_interaction_ack(client, post_interaction, drain, after_calls):
    await post_interaction(client, command_payload("slowpub"))
    await drain()
    assert len(after_calls) == 1


async def test_after_interaction_when_handler_raises(
    app, client, post_interaction, drain, after_calls
):
    errors_seen = []
    app.error_handler = errors_seen.append
    resp = await post_interaction(client, command_payload("boom"))
    assert resp.status_code == 200
    await drain()
    assert len(after_calls) == 1
    assert [str(e) for e in errors_seen] == ["boom"]


async def test_after_interaction_when_ack_handler_raises(
    app, client, post_interaction, drain, after_calls
):
    errors_seen = []
    app.error_handler = errors_seen.append
    await post_interaction(client, command_payload("boomack"))
    await drain()
    assert len(after_calls) == 1
    assert [str(e) for e in errors_seen] == ["boomack"]


async def test_default_error_handler_reraises(app):
    with pytest.raises(RuntimeError, match="boom"):
        await app.dispatch(command_payload("boom"))
