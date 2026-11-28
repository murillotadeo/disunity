from __future__ import annotations

from .. import errors
from ..embed import Embed
from .components import ActionRow
from .user import User


class MissingTokenError(errors.DisunityError):
    def __init__(self, func_name):
        super().__init__(f"A bot token is required to use the {func_name} method")


class ExpiredInteractionError(errors.DisunityError):
    def __init__(self):
        super().__init__(
            "The token belonging to this interaction has expired or leads to an unkown webhook"
        )


class Message:
    def __init__(self, raw_message, server, token=None):
        self.server = server
        self.raw: dict = raw_message
        self.id: int = int(raw_message["id"])
        self.author: User | dict | None = raw_message.get("author", None)
        if self.author is not None:
            self.author = User(self.author)

        self.channel_id: int = raw_message["channel_id"]
        self.components: list[dict] = raw_message.get("components") or []
        self.embeds: list[dict] = raw_message.get("embeds") or []
        self.attachments: list[dict] = raw_message.get("attachments") or []
        self.content: str = raw_message.get("content") or ""
        self.interaction_token: str | None = token

    def remake(self, new_raw):
        self.raw = new_raw
        self.content = new_raw.get("content") or ""
        self.embeds = new_raw.get("embeds") or []
        self.components = new_raw.get("components") or []
        self.attachments = new_raw.get("attachments") or []

    @staticmethod
    def _build_edit_body(content, embeds, components) -> dict:
        body: dict = {}

        if content is not None:
            body["content"] = str(content)

        if embeds is not None:
            if isinstance(embeds, Embed):
                embeds = [embeds]
            body["embeds"] = [emb.as_dict() for emb in embeds if isinstance(emb, Embed)]

        if components is not None:
            if isinstance(components, ActionRow):
                components = [components]
            body["components"] = [
                row.to_dict() for row in components if isinstance(row, ActionRow)
            ]

        return body

    async def edit_as_webhook(
        self,
        content: None | str = None,
        embeds: None | list[Embed] | Embed = None,
        components: None | list[ActionRow] | ActionRow = None,
    ) -> Message:
        body = self._build_edit_body(content, embeds, components)
        if not body:
            return self

        try:
            response = await self.server.make_https_request(
                "PATCH",
                f"webhooks/{self.server.config['CLIENT_ID']}/{self.interaction_token}/messages/{self.id}",
                payload=body,
            )
        except errors.HTTPRequestError as exc:
            if exc.code in (10015, 50027):
                raise ExpiredInteractionError() from exc
            raise

        if isinstance(response, dict):
            self.remake(response)
        return self

    async def edit_as_bot(
        self,
        content: None | str = None,
        embeds: None | list[Embed] | Embed = None,
        components: None | list[ActionRow] | ActionRow = None,
    ) -> Message:
        if self.server.config["BOT_TOKEN"] is None:
            raise MissingTokenError("Message.edit_as_bot")

        body = self._build_edit_body(content, embeds, components)
        if not body:
            return self

        response = await self.server.make_https_request(
            "PATCH",
            f"channels/{self.channel_id}/messages/{self.id}",
            payload=body,
        )

        if isinstance(response, dict):
            self.remake(response)
        return self

    async def delete_as_webhook(self):
        await self.server.make_https_request(
            "DELETE",
            f"webhooks/{self.server.config['CLIENT_ID']}/{self.interaction_token}/messages/{self.id}",
        )

    async def delete_as_bot(self):
        if self.server.config["BOT_TOKEN"] is None:
            raise MissingTokenError("Message.delete_as_bot")

        await self.server.make_https_request(
            "DELETE", f"channels/{self.channel_id}/messages/{self.id}"
        )
