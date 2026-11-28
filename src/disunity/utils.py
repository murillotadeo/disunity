from enum import Enum, IntEnum

from . import __version__  # noqa: F401  (kept for backwards compatibility)

CDN_URL = "https://cdn.discordapp.com"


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


class MessageFlags(IntEnum):
    EPHEMERAL = 64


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
