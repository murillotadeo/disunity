from __future__ import annotations


class Role:
    def __init__(self, raw: dict):
        self.raw: dict = raw
        self.id: int = int(raw["id"])
        self.name: str = raw.get("name", "")
        self.color: int = int(raw.get("color") or 0)
        self.hoist: bool = bool(raw.get("hoist", False))
        self.position: int = int(raw.get("position") or 0)
        self.permissions: int = int(raw.get("permissions") or 0)
        self.managed: bool = bool(raw.get("managed", False))
        self.mentionable: bool = bool(raw.get("mentionable", False))
        self.icon: str | None = raw.get("icon")
        self.unicode_emoji: str | None = raw.get("unicode_emoji")
        self.flags: int = int(raw.get("flags") or 0)

    @property
    def mention(self) -> str:
        return f"<@&{self.id}>"
