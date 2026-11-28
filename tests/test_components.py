import pytest

from disunity import Package, errors
from conftest import component_payload, modal_payload, names


async def test_component_routes_by_prefix(client, post_interaction, package):
    resp = await post_interaction(client, component_payload("btn-123"))
    assert resp.status_code == 200
    assert names(package) == ["btn"]


async def test_component_can_return_update_message(client, post_interaction):
    resp = await post_interaction(client, component_payload("btn-123"))
    body = await resp.get_json()
    assert body["type"] == 7
    assert body["data"]["content"] == "clicked"


async def test_unknown_component_raises(app):
    with pytest.raises(errors.ComponentNotFound):
        await app.dispatch(component_payload("ghost-1"))


def test_component_name_with_dash_rejected():
    with pytest.raises(ValueError):
        Package.component("bad-name")


async def _assert_timed_out(resp):
    body = await resp.get_json()
    assert body["type"] == 4
    assert body["data"]["flags"] == 64
    assert "timed out" in body["data"]["content"]


async def test_timeout_expired_without_ack(client, post_interaction, package):
    resp = await post_interaction(client, component_payload("timed-1", message_age=120))
    await _assert_timed_out(resp)
    assert package.calls == []


async def test_timeout_expired_with_ack(client, post_interaction, package, drain):
    resp = await post_interaction(client, component_payload("timedack-1", message_age=120))
    await _assert_timed_out(resp)
    await drain()
    assert package.calls == []


async def test_fresh_timed_component_runs(client, post_interaction, package):
    resp = await post_interaction(client, component_payload("timed-1", message_age=0))
    assert (await resp.get_json())["data"]["content"] == "ran"
    assert names(package) == ["timed"]


async def test_fresh_timed_ack_component_runs(client, post_interaction, package, drain):
    resp = await post_interaction(client, component_payload("timedack-1", message_age=1))
    assert await resp.get_json() == {"type": 6}
    await drain()
    assert names(package) == ["timedack"]


async def test_ack_component(client, post_interaction, drain):
    resp = await post_interaction(client, component_payload("ackc-1"))
    assert await resp.get_json() == {"type": 6}
    await drain()


async def test_ack_ephemeral_component(client, post_interaction, drain):
    resp = await post_interaction(client, component_payload("ackeph-1"))
    assert await resp.get_json() == {"type": 6, "data": {"flags": 64}}
    await drain()


# ------------------------------------------------------------------- modals

async def test_modal_legacy_action_row(client, post_interaction, package):
    comps = [{"type": 1, "components": [{"type": 4, "custom_id": "t", "value": "5"}]}]
    resp = await post_interaction(client, modal_payload("modal-1", comps))
    assert resp.status_code == 200
    ctx = package.calls[0][1]
    assert ctx.modal_values[0]["value"] == "5"
    assert ctx.modal_value("t") == "5"
    assert ctx.modal_value("missing") is None
    assert ctx.modal_value("missing", "d") == "d"


async def test_modal_label_layout(client, post_interaction, package):
    comps = [{"type": 18, "component": {"type": 4, "custom_id": "t", "value": "7"}}]
    await post_interaction(client, modal_payload("modal-1", comps))
    ctx = package.calls[0][1]
    assert ctx.modal_values[0]["value"] == "7"
    assert ctx.modal_value("t") == "7"


async def test_modal_ack_with_message_is_deferred_update(client, post_interaction, drain):
    resp = await post_interaction(client, modal_payload("modalack-1", [], with_message=True))
    assert await resp.get_json() == {"type": 6}
    await drain()


async def test_modal_ack_without_message_is_deferred_message(client, post_interaction, drain):
    resp = await post_interaction(client, modal_payload("modalack-1", [], with_message=False))
    assert await resp.get_json() == {"type": 5}
    await drain()
