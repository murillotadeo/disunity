from __future__ import annotations

from .. import errors, utils
from ..embed import Embed
from ._v2 import (
    build_message_components,
    check_v2_fields,
    clear_legacy_fields,
    has_layout,
    normalize,
    require_components,
    v2_flags,
)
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
        self.flags: int = raw_message.get("flags") or 0
        self.interaction_token: str | None = token

    @property
    def is_components_v2(self) -> bool:
        """Whether the message uses Components V2 (the IS_COMPONENTS_V2 flag is set)."""
        return bool(self.flags & utils.MessageFlags.IS_COMPONENTS_V2)

    def remake(self, new_raw):
        self.raw = new_raw
        self.flags = new_raw.get("flags") or 0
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

    def _build_edit_body_for(self, content, embeds, components, components_v2: bool) -> dict:
        """The edit body, in Components V2 mode when the message or the call requires it."""
        if components is not None:
            # Read more than once below, so a one-shot iterable is consumed here.
            components = normalize(components)
        nothing_given = content is None and embeds is None and components is None
        if nothing_given and not components_v2:
            # Same as before V2 existed: an edit without changes sends no request.
            return {}
        if not (components_v2 or self.is_components_v2 or has_layout(components)):
            return self._build_edit_body(content, embeds, components)

        where = "Message edit"
        check_v2_fields(content, embeds, where)
        body: dict = {}
        if components is not None:
            body["components"], _ = build_message_components(
                components, force_v2=True, where=where
            )
            require_components(
                body["components"], where, converting=not self.is_components_v2
            )
        elif not self.is_components_v2:
            require_components([], where, converting=True)
        body["flags"] = v2_flags(keep=self.flags & utils.MessageFlags.SUPPRESS_EMBEDS)
        if not self.is_components_v2:
            clear_legacy_fields(body)
        return body

    async def edit_as_webhook(
        self,
        content: None | str = None,
        embeds: None | list[Embed] | Embed = None,
        components: None | list[ActionRow] | ActionRow = None,
        components_v2: bool = False,
    ) -> Message:
        body = self._build_edit_body_for(content, embeds, components, components_v2)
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
        components_v2: bool = False,
    ) -> Message:
        if self.server.config["BOT_TOKEN"] is None:
            raise MissingTokenError("Message.edit_as_bot")

        body = self._build_edit_body_for(content, embeds, components, components_v2)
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
