import pytest

from disunity import errors
from conftest import command_payload, names


async def test_sub_command_routes_with_options(client, post_interaction, package):
    payload = command_payload(
        "base", [{"name": "a", "type": 1, "options": [{"name": "n", "type": 4, "value": 3}]}]
    )
    resp = await post_interaction(client, payload)
    assert (await resp.get_json())["data"]["content"] == "a"
    ctx = package.calls[0][1]
    assert ctx.options == {"n": 3}
    assert ctx.sub_command == "a"


async def test_sub_command_without_options_key(client, post_interaction, package):
    resp = await post_interaction(client, command_payload("base", [{"name": "a", "type": 1}]))
    assert resp.status_code == 200
    assert names(package) == ["base:a"]
    assert package.calls[0][1].options == {}


async def test_sub_option_with_ack(client, post_interaction, drain):
    resp = await post_interaction(client, command_payload("base", [{"name": "b", "type": 1}]))
    assert await resp.get_json() == {"type": 5}
    await drain()


@pytest.mark.parametrize("sub, expected", [("x", "g_x"), ("y", "g_y")])
async def test_group_sub_commands_both_route(client, post_interaction, package, sub, expected):
    payload = command_payload(
        "base2",
        [{"name": "g", "type": 2, "options": [{"name": sub, "type": 1, "options": []}]}],
    )
    resp = await post_interaction(client, payload)
    assert resp.status_code == 200
    assert names(package) == [expected]
    ctx = package.calls[0][1]
    assert ctx.sub_command_group == "g"


async def test_unknown_sub_command_raises(app):
    with pytest.raises(errors.CommandNotFound):
        await app.dispatch(command_payload("base", [{"name": "zzz", "type": 1}]))


async def test_unknown_group_raises(app):
    payload = command_payload(
        "base2", [{"name": "other", "type": 2, "options": [{"name": "x", "type": 1}]}]
    )
    with pytest.raises(errors.CommandNotFound):
        await app.dispatch(payload)


async def test_plain_command_with_sub_payload_raises(app):
    with pytest.raises(errors.InvalidMethodUse):
        await app.dispatch(command_payload("ping", [{"name": "a", "type": 1}]))


async def test_sub_base_without_sub_raises(app):
    with pytest.raises(errors.CommandNotFound):
        await app.dispatch(command_payload("base"))
