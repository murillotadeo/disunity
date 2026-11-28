import pytest

import disunity
from conftest import command_payload, component_payload, modal_payload, names
from disunity import utils
from disunity.models.context import Context


def test_constants():
    assert utils.CUSTOM_ID_SEPARATOR == "-"
    assert utils.CUSTOM_ID_MAX_LENGTH == 100


def test_exported_at_top_level():
    assert disunity.make_custom_id is utils.make_custom_id
    assert "make_custom_id" in disunity.__all__


def test_make_custom_id_joins_and_stringifies():
    assert utils.make_custom_id("vote") == "vote"
    assert utils.make_custom_id("vote", 5, "yes", 7.5) == "vote-5-yes-7.5"


def test_make_custom_id_empty_name():
    with pytest.raises(ValueError):
        utils.make_custom_id("")
    with pytest.raises(ValueError):
        utils.make_custom_id("", 1)


def test_make_custom_id_separator_in_name_or_arg():
    with pytest.raises(ValueError):
        utils.make_custom_id("a-b")
    with pytest.raises(ValueError):
        utils.make_custom_id("a", "x-y")
    with pytest.raises(ValueError):
        utils.make_custom_id("a", -1)  # str(-1) contains the separator


def test_make_custom_id_length_limit():
    ok = "a" * 100
    assert utils.make_custom_id(ok) == ok
    with pytest.raises(ValueError):
        utils.make_custom_id("a" * 101)
    with pytest.raises(ValueError):
        utils.make_custom_id("a" * 99, "b")  # 99 + separator + 1 = 101


def test_parse_custom_id():
    assert utils.parse_custom_id("vote") == ("vote", [])
    assert utils.parse_custom_id("vote-5-yes") == ("vote", ["5", "yes"])
    assert utils.parse_custom_id("vote-") == ("vote", [""])
    assert utils.parse_custom_id("") == ("", [])


def test_round_trip():
    custom_id = utils.make_custom_id("vote", 5, "yes", "")
    assert utils.parse_custom_id(custom_id) == ("vote", ["5", "yes", ""])


def test_context_component_name_and_args(app):
    ctx = Context(app, component_payload("btn-12-yes"))
    assert ctx.custom_id == "btn-12-yes"
    assert ctx.component_name == "btn"
    assert ctx.custom_args == ["12", "yes"]


def test_context_component_without_args(app):
    ctx = Context(app, component_payload("btn"))
    assert (ctx.component_name, ctx.custom_args) == ("btn", [])


def test_context_modal_has_custom_args(app):
    ctx = Context(app, modal_payload("modal-3", []))
    assert (ctx.component_name, ctx.custom_args) == ("modal", ["3"])


def test_context_without_custom_id(app):
    ctx = Context(app, command_payload("ping"))
    assert ctx.custom_id is None
    assert ctx.component_name is None
    assert ctx.custom_args == []


def test_component_name_rejects_separator_via_package():
    from disunity import Package

    with pytest.raises(ValueError):
        Package.component("a-b")


async def test_routing_uses_name_part(app, package, post_interaction, client):
    await post_interaction(client, component_payload("btn-1-2-3"))
    await post_interaction(client, component_payload("btn"))
    await post_interaction(client, modal_payload("modal-x", []))
    assert names(package) == ["btn", "btn", "modal"]
    assert package.calls[0][1].custom_args == ["1", "2", "3"]
