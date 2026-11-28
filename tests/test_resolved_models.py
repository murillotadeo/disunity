from disunity import utils
from disunity.models import Channel, ResolvedAttachment, Role


def test_role_full():
    role = Role({
        "id": "20", "name": "Admins", "color": 255, "hoist": True, "position": 3,
        "permissions": "8", "managed": True, "mentionable": True, "icon": "h",
        "unicode_emoji": "x", "flags": 1,
    })
    assert (role.id, role.name, role.color, role.hoist, role.position) == (20, "Admins", 255, True, 3)
    assert (role.permissions, role.managed, role.mentionable) == (8, True, True)
    assert (role.icon, role.unicode_emoji, role.flags) == ("h", "x", 1)
    assert role.mention == "<@&20>"
    assert role.raw["id"] == "20"


def test_role_missing_optional_keys():
    role = Role({"id": "5"})
    assert (role.name, role.color, role.hoist, role.position) == ("", 0, False, 0)
    assert (role.permissions, role.managed, role.mentionable, role.flags) == (0, False, False, 0)
    assert role.icon is None and role.unicode_emoji is None


def test_channel_full():
    ch = Channel({
        "id": "30", "type": 11, "name": "t", "parent_id": "29", "permissions": "1024",
        "nsfw": True, "thread_metadata": {"archived": False},
    })
    assert (ch.id, ch.type, ch.name, ch.parent_id) == (30, 11, "t", 29)
    assert (ch.permissions, ch.nsfw, ch.thread_metadata) == (1024, True, {"archived": False})
    assert ch.mention == "<#30>"


def test_channel_partial():
    ch = Channel({"id": "30"})
    assert ch.type == 0 and ch.name is None and ch.parent_id is None
    assert ch.permissions == 0 and ch.nsfw is False and ch.thread_metadata is None


def test_channel_types_enum():
    assert utils.ChannelTypes.GUILD_TEXT == 0
    assert utils.ChannelTypes.PUBLIC_THREAD == 11
    assert utils.ChannelTypes.GUILD_MEDIA == 16
    assert Channel({"id": "1", "type": 15}).type == utils.ChannelTypes.GUILD_FORUM


def test_resolved_attachment_full():
    att = ResolvedAttachment({
        "id": "40", "filename": "a.png", "size": 12, "url": "u", "proxy_url": "p",
        "content_type": "image/png", "description": "d", "title": "t",
        "height": 2, "width": 3, "ephemeral": True,
    })
    assert (att.id, att.filename, att.size, att.url, att.proxy_url) == (40, "a.png", 12, "u", "p")
    assert (att.content_type, att.description, att.title) == ("image/png", "d", "t")
    assert (att.height, att.width, att.ephemeral) == (2, 3, True)


def test_resolved_attachment_missing_optional_keys():
    att = ResolvedAttachment({"id": "40"})
    assert (att.filename, att.size, att.url, att.proxy_url) == ("", 0, "", "")
    assert att.content_type is None and att.description is None and att.title is None
    assert att.height is None and att.width is None and att.ephemeral is False
