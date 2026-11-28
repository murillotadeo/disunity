from __future__ import annotations


class Channel:
    """A (partial) channel as found in an interaction's resolved data."""

    def __init__(self, raw: dict):
        self.raw: dict = raw
        self.id: int = int(raw["id"])
        self.type: int = int(raw.get("type") or 0)
        self.name: str | None = raw.get("name")
        self.parent_id: int | None = (
            int(raw["parent_id"]) if raw.get("parent_id") else None
        )
        self.permissions: int = int(raw.get("permissions") or 0)
        self.nsfw: bool = bool(raw.get("nsfw", False))
        self.thread_metadata: dict | None = raw.get("thread_metadata")

    @property
    def mention(self) -> str:
        return f"<#{self.id}>"
