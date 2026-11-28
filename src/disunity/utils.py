from enum import Enum, IntEnum

from . import __version__  # noqa: F401  (kept for backwards compatibility)

CDN_URL = "https://cdn.discordapp.com"

#: Separates the component name from its arguments in a custom_id.
CUSTOM_ID_SEPARATOR = "-"
#: Discord's limit for the length of a custom_id.
CUSTOM_ID_MAX_LENGTH = 100


def make_custom_id(name: str, *args) -> str:
    """
    Build a custom_id routed to the component called ``name``.

    Every part is converted with ``str()`` and the parts are joined with
    ``CUSTOM_ID_SEPARATOR``. Raises ``ValueError`` when ``name`` is empty, a
    part contains the separator, or the result is longer than
    ``CUSTOM_ID_MAX_LENGTH`` characters.
    """
    parts = [str(name), *(str(arg) for arg in args)]
    if not parts[0]:
        raise ValueError("custom_id name must not be empty")
    for part in parts:
        if CUSTOM_ID_SEPARATOR in part:
            raise ValueError(
                f"custom_id part {part!r} must not contain {CUSTOM_ID_SEPARATOR!r}"
            )
    custom_id = CUSTOM_ID_SEPARATOR.join(parts)
    if len(custom_id) > CUSTOM_ID_MAX_LENGTH:
        raise ValueError(
            f"custom_id is {len(custom_id)} characters long, "
            f"the maximum is {CUSTOM_ID_MAX_LENGTH}"
        )
    return custom_id


def parse_custom_id(custom_id: str) -> tuple[str, list[str]]:
    """Split a custom_id into ``(name, args)``. The inverse of ``make_custom_id``."""
    name, *args = str(custom_id).split(CUSTOM_ID_SEPARATOR)
    return name, args


class InteractionTypes(IntEnum):
    PING = 1
    APPLICATION_COMMAND = 2
    MESSAGE_COMPONENT = 3
    APPLICATION_COMMAND_AUTOCOMPLETE = 4
    MODAL_SUBMIT = 5


class InteractionCallbackTypes(IntEnum):
    PONG = 1
    CHANNEL_MESSAGE_WITH_SOURCE = 4
    DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE = 5
    DEFERRED_UPDATE_MESSAGE = 6
    UPDATE_MESSAGE = 7
    APPLICATION_COMMAND_AUTOCOMPLETE_RESULT = 8
    MODAL = 9
    PREMIUM_REQUIRED = 10  # deprecated by Discord


class ApplicationCommandOptionTypes(IntEnum):
    SUB_COMMAND = 1
    SUB_COMMAND_GROUP = 2
    STRING = 3
    INTEGER = 4
    BOOLEAN = 5
    USER = 6
    CHANNEL = 7
    ROLE = 8
    MENTIONABLE = 9
    NUMBER = 10
    ATTACHMENT = 11


class ChannelTypes(IntEnum):
    GUILD_TEXT = 0
    DM = 1
    GUILD_VOICE = 2
    GROUP_DM = 3
    GUILD_CATEGORY = 4
    GUILD_ANNOUNCEMENT = 5
    ANNOUNCEMENT_THREAD = 10
    PUBLIC_THREAD = 11
    PRIVATE_THREAD = 12
    GUILD_STAGE_VOICE = 13
    GUILD_DIRECTORY = 14
    GUILD_FORUM = 15
    GUILD_MEDIA = 16


class MessageFlags(IntEnum):
    SUPPRESS_EMBEDS = 4
    EPHEMERAL = 64
    IS_COMPONENTS_V2 = 1 << 15


class DefaultAvatars(Enum):
    blurple = 0
    grey = 1
    gray = 1
    green = 2
    orange = 3
    red = 4
    pink = 5

    def __str__(self):
        return self.name


def default_avatar_index(uid: int, discriminator: int = 0) -> int:
    """
    Index of the default avatar Discord shows for a user without one.

    Users on the new username system (discriminator ``0``) use
    ``(user_id >> 22) % 6``; legacy users use ``discriminator % 5``.
    """
    if discriminator:
        return int(discriminator) % 5
    return (int(uid) >> 22) % 6


def return_avatar_as_cdn(avatar, uid, discriminator: int = 0) -> str:
    if avatar:
        suffix = "gif" if avatar.startswith("a_") else "png"
        return f"{CDN_URL}/avatars/{uid}/{avatar}.{suffix}?size=1024"
    return f"{CDN_URL}/embed/avatars/{default_avatar_index(uid, discriminator)}.png"


def return_member_avatar_as_cdn(avatar: str, guild_id, uid) -> str:
    suffix = "gif" if avatar.startswith("a_") else "png"
    return f"{CDN_URL}/guilds/{guild_id}/users/{uid}/avatars/{avatar}.{suffix}?size=1024"
