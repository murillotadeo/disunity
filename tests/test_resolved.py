from disunity.models import Channel, Member, Message, ResolvedAttachment, Role, User
from disunity.models.context import Context
from conftest import base, user_dict

RESOLVED = {
    "users": {"10": user_dict("10", "alice"), "11": user_dict("11", "bob")},
    "members": {
        "10": {"roles": ["5"], "nick": "Al", "joined_at": "2020-01-01T00:00:00+00:00"},
    },
    "roles": {"20": {"id": "20", "name": "Admins"}},
    "channels": {"30": {"id": "30", "name": "general", "type": 0}},
    "attachments": {"40": {"id": "40", "filename": "a.png", "size": 3}},
    "messages": {"50": {"id": "50", "channel_id": "555", "content": "hello"}},
}


def make(app, options=None, target_id=None, resolved=RESOLVED):
    data = {"id": "1", "name": "cmd", "type": 1, "resolved": resolved}
    if options is not None:
        data["options"] = options
    if target_id is not None:
        data["target_id"] = target_id
    return Context(app, base(2, data))


def opt(name, value, type_=6):
    return {"name": name, "type": type_, "value": value}


def test_get_user(app):
    ctx = make(app, [opt("who", "10")])
    user = ctx.get_user("who")
    assert isinstance(user, User)
    assert user.id == 10
    assert user.username == "alice"


def test_get_user_missing_option(app):
    assert make(app, []).get_user("who") is None
    assert make(app).get_user("who") is None


def test_get_user_not_resolved(app):
    assert make(app, [opt("who", "99")]).get_user("who") is None
    assert make(app, [opt("who", "10")], resolved=None).get_user("who") is None


def test_get_user_mentionable_role_is_none(app):
    ctx = make(app, [opt("target", "20", 9)])
    assert ctx.get_user("target") is None
    assert ctx.get_role("target").name == "Admins"


def test_get_user_mentionable_user(app):
    assert make(app, [opt("target", "11", 9)]).get_user("target").username == "bob"


def test_get_user_accepts_int_value(app):
    assert make(app, [opt("who", 10)]).get_user("who").id == 10


def test_get_member_merges_user(app):
    member = make(app, [opt("who", "10")]).get_member("who")
    assert isinstance(member, Member)
    assert member.user.username == "alice"
    assert member.nick == "Al"
    assert member.roles == [5]
    assert member.guild_id == 777
    # the payload's resolved data must not be mutated
    assert "user" not in RESOLVED["members"]["10"]


def test_get_member_missing(app):
    assert make(app, []).get_member("who") is None
    # user resolved but no member (e.g. user outside the guild / DMs)
    assert make(app, [opt("who", "11")]).get_member("who") is None


def test_get_role(app):
    role = make(app, [opt("r", "20", 8)]).get_role("r")
    assert isinstance(role, Role) and role.id == 20 and role.name == "Admins"
    assert make(app, [opt("r", "21", 8)]).get_role("r") is None
    assert make(app, []).get_role("r") is None


def test_get_channel(app):
    channel = make(app, [opt("c", "30", 7)]).get_channel("c")
    assert isinstance(channel, Channel) and channel.name == "general"
    assert make(app, [opt("c", "31", 7)]).get_channel("c") is None
    assert make(app, []).get_channel("c") is None


def test_get_attachment(app):
    att = make(app, [opt("f", "40", 11)]).get_attachment("f")
    assert isinstance(att, ResolvedAttachment) and att.filename == "a.png" and att.size == 3
    assert make(app, [opt("f", "41", 11)]).get_attachment("f") is None
    assert make(app, []).get_attachment("f") is None


def test_target_id_none_for_slash_command(app):
    ctx = make(app, [])
    assert ctx.target_id is None
    assert ctx.get_target_user() is None
    assert ctx.get_target_member() is None
    assert ctx.get_target_message() is None


def test_user_command_targets(app):
    ctx = make(app, target_id="10")
    assert ctx.target_id == 10
    assert ctx.get_target_user().username == "alice"
    member = ctx.get_target_member()
    assert member.user.id == 10 and member.nick == "Al"
    assert ctx.get_target_message() is None


def test_user_command_target_without_member(app):
    ctx = make(app, target_id="11")
    assert ctx.get_target_user().username == "bob"
    assert ctx.get_target_member() is None


def test_message_command_target(app):
    ctx = make(app, target_id="50")
    assert ctx.target_id == 50
    msg = ctx.get_target_message()
    assert isinstance(msg, Message)
    assert msg.id == 50 and msg.content == "hello"
    assert msg.interaction_token == "interaction-token"
    assert ctx.get_target_user() is None


def test_target_not_resolved(app):
    ctx = make(app, target_id="999")
    assert ctx.get_target_user() is None
    assert ctx.get_target_member() is None
    assert ctx.get_target_message() is None
