from __future__ import annotations


class ResolvedAttachment:
    """An attachment uploaded by a user, as found in an interaction's resolved data."""

    def __init__(self, raw: dict):
        self.raw: dict = raw
        self.id: int = int(raw["id"])
        self.filename: str = raw.get("filename", "")
        self.size: int = int(raw.get("size") or 0)
        self.url: str = raw.get("url", "")
        self.proxy_url: str = raw.get("proxy_url", "")
        self.content_type: str | None = raw.get("content_type")
        self.description: str | None = raw.get("description")
        self.title: str | None = raw.get("title")
        self.height: int | None = raw.get("height")
        self.width: int | None = raw.get("width")
        self.ephemeral: bool = bool(raw.get("ephemeral", False))
