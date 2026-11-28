import pytest

from conftest import component_payload, member_dict, user_dict
from disunity import Embed, errors
from disunity.embed import EmptyEmbedError
from disunity.models import Button, ButtonStyles, Member, Message, SelectMenuOption, UserTextInput
from disunity.models.context import Context
from disunity.models.message import ExpiredInteractionError

CDN = "https://cdn.discordapp.com"


def make_user(**over):
    from disunity.models import User

    return User(user_dict() | over)


def test_user_new_username_system():
    u = make_user(id="1000", username="bob", discriminator="0")
    assert u.username == "bob"
    assert u.mention == "<@1000>"


def test_user_default_avatar_new_system():
    uid = (3 << 22) + 5
    u = make_user(id=str(uid), avatar=None)
    assert u.avatar_url == f"{CDN}/embed/avatars/{(uid >> 22) % 6}.png"


def test_user_legacy_discriminator():
    u = make_user(id="1000", username="name", discriminator="1234", avatar=None)
    assert u.username == "name#1234"
    assert u.avatar_url == f"{CDN}/embed/avatars/{1234 % 5}.png"


def test_user_custom_avatar_url():
    u = make_user(id="5", avatar="abc")
    assert u.avatar_url == f"{CDN}/avatars/5/abc.png?size=1024"
    assert make_user(id="5", avatar="a_abc").avatar_url.endswith("a_abc.gif?size=1024")


def test_member_server_avatar_url():
    m = Member(member_dict(uid="42") | {"avatar": "hash"}, 777)
    assert m.server_avatar_url == f"{CDN}/guilds/777/users/42/avatars/hash.png?size=1024"


def test_member_server_avatar_none_without_avatar():
    assert Member(member_dict(), 777).server_avatar_url is None


def test_member_missing_optional_keys():
    m = Member({"user": user_dict(), "roles": []}, 777)
    assert m.nick is None
    assert m.deaf is False
    assert m.permissions == 0


def test_check_user_without_metadata_false(app):
    ctx = Context(app, component_payload("btn-1", with_metadata=False))
    assert ctx.check_user() is False


def test_check_user_matching(app):
    ctx = Context(app, component_payload("btn-1"))
    assert ctx.check_user() is True


def test_check_user_different_user(app):
    payload = component_payload("btn-1")
    payload["message"]["interaction_metadata"]["user"] = user_dict(uid="99")
    assert Context(app, payload).check_user() is False


def test_check_user_non_component_raises(app):
    from conftest import command_payload

    with pytest.raises(errors.InvalidMethodUse):
        Context(app, command_payload("ping")).check_user()


def test_link_button_has_url_no_custom_id():
    d = Button("cid", "go", ButtonStyles.LINK, url="https://x.y").to_dict()
    assert d["url"] == "https://x.y"
    assert "custom_id" not in d


def test_normal_button_has_custom_id():
    d = Button("cid", "go").to_dict()
    assert d["custom_id"] == "cid"
    assert "url" not in d


def test_text_input_with_all_optionals():
    d = UserTextInput("c", "L", min_length=2, value="v", placeholder="p").to_dict()
    assert d["value"] == "v"
    assert d["placeholder"] == "p"
    assert d["min_length"] == 2


def test_select_option_value_stringified_and_empty_description_omitted():
    d = SelectMenuOption("L", 5, "").to_dict()
    assert d["value"] == "5"
    assert "description" not in d


def test_embed_add_field_zero_values():
    e = Embed().add_field(0, 0)
    assert e.fields == [{"name": "0", "value": "0", "inline": False}]


def test_embed_add_field_none_raises():
    with pytest.raises(EmptyEmbedError):
        Embed().add_field(None, "x")


def test_embed_add_field_empty_string_raises():
    with pytest.raises(EmptyEmbedError):
        Embed().add_field("n", "")


class RecordingServer:
    config = {"CLIENT_ID": "123", "BOT_TOKEN": "tok"}

    def __init__(self, error=None):
        self.calls = []
        self.error = error

    async def make_https_request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if self.error:
            raise self.error
        return {"id": "1", "channel_id": "2", "content": "new"}


def make_message(server):
    return Message({"id": "1", "channel_id": "2", "content": "old"}, server, "tok-int")


async def test_edit_as_webhook_only_sends_given_fields():
    server = RecordingServer()
    msg = make_message(server)
    await msg.edit_as_webhook(content="hello")
    method, url, kw = server.calls[0]
    assert method == "PATCH"
    assert url == "webhooks/123/tok-int/messages/1"
    assert kw["payload"] == {"content": "hello"}
    assert msg.content == "new"


async def test_edit_as_webhook_nothing_to_send_no_request():
    server = RecordingServer()
    msg = make_message(server)
    assert await msg.edit_as_webhook() is msg
    assert server.calls == []


async def test_edit_as_webhook_unknown_webhook_expired():
    server = RecordingServer(errors.HTTPRequestError(404, {"code": 10015}))
    with pytest.raises(ExpiredInteractionError):
        await make_message(server).edit_as_webhook(content="x")


async def test_edit_as_webhook_other_error_reraised():
    server = RecordingServer(errors.HTTPRequestError(403, {"code": 50013}))
    with pytest.raises(errors.HTTPRequestError) as info:
        await make_message(server).edit_as_webhook(content="x")
    assert info.value.code == 50013
