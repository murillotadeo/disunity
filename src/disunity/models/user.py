from .. import utils


class User:
    def __init__(self, received: dict):
        self.raw: dict = received
        self.id: int = int(received["id"])
        self.name: str = received.get("username", "")
        self.global_name: str | None = received.get("global_name")
        self.discriminator: int = int(received.get("discriminator") or 0)
        self.avatar_decoration: str = received.get("avatar_decoration", "")
        self.public_flags: int = int(received.get("public_flags") or 0)
        self.bot: bool = bool(received.get("bot", False))

    @property
    def avatar_url(self) -> str:
        return utils.return_avatar_as_cdn(
            self.raw.get("avatar"), self.id, self.discriminator
        )

    @property
    def display_name(self) -> str:
        """The global display name, falling back to the username."""
        return self.global_name or self.name

    @property
    def username(self) -> str:
        """``name#1234`` for legacy users, just ``name`` on the new username system."""
        if self.discriminator:
            return f"{self.name}#{self.discriminator:04d}"
        return self.name

    @property
    def mention(self) -> str:
        return f"<@{self.id}>"
