from conftest import autocomplete_payload, names


async def test_autocomplete_nested_sub_command_options(client, post_interaction, package):
    payload = autocomplete_payload(
        "base",
        [
            {
                "name": "a",
                "type": 1,
                "options": [
                    {"name": "first", "type": 3, "value": "abc"},
                    {"name": "second", "type": 3, "value": "d", "focused": True},
                ],
            }
        ],
    )
    resp = await post_interaction(client, payload)
    body = await resp.get_json()
    assert body == {"type": 8, "data": {"choices": [{"name": "n", "value": "v"}]}}
    ctx = package.calls[0][1]
    assert ctx.options == {"first": "abc", "second": "d"}
    assert ctx.focused_option == "second"


async def test_autocomplete_choices_capped_at_25(client, post_interaction):
    payload = autocomplete_payload("opts", [{"name": "q", "type": 3, "value": "", "focused": True}])
    resp = await post_interaction(client, payload)
    assert len((await resp.get_json())["data"]["choices"]) == 25


async def test_autocomplete_none_gives_empty_choices(client, post_interaction):
    resp = await post_interaction(client, autocomplete_payload("none", []))
    assert (await resp.get_json())["data"]["choices"] == []


async def test_autocomplete_unknown_raises(app):
    import pytest
    from disunity import errors

    with pytest.raises(errors.AutocompleteNotFound):
        await app.dispatch(autocomplete_payload("ghost", []))
