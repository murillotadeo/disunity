from .. import utils
from .user import User


class Member:
    def __init__(self, received: dict, guild_id: int | None = None):
        self.raw: dict = received
        self.guild_id: int | None = int(guild_id) if guild_id is not None else None
        self.deaf: bool = bool(received.get("deaf", False))
        self.pending: bool = bool(received.get("pending", False))
        self.joined_at: str | None = received.get("joined_at")
        self.mute: bool = bool(received.get("mute", False))
        self.nick: str | None = received.get("nick")
        self.permissions: int = int(received.get("permissions") or 0)
        self.roles: list[int] = [int(role) for role in received.get("roles", [])]
        self.user: User | None = User(received["user"]) if "user" in received else None
        self.flags: int = int(received.get("flags") or 0)

    @property
    def server_avatar_url(self) -> None | str:
        """The member's guild specific avatar, or None when they don't have one."""
        avatar = self.raw.get("avatar")
        if not avatar or self.user is None or self.guild_id is None:
            return None
        return utils.return_member_avatar_as_cdn(avatar, self.guild_id, self.user.id)

    @property
    def display_avatar_url(self) -> str | None:
        """Guild avatar if set, otherwise the user's avatar."""
        if url := self.server_avatar_url:
            return url
        return self.user.avatar_url if self.user is not None else None
