from __future__ import annotations

import asyncio
import logging
import time

from .. import embed, errors, utils
from .attachment import Attachment
from .components import ActionRow, Modal
from .interaction import Interaction
from .message import Message

log = logging.getLogger(__name__)

_SUB_COMMAND = utils.ApplicationCommandOptionTypes.SUB_COMMAND
_SUB_COMMAND_GROUP = utils.ApplicationCommandOptionTypes.SUB_COMMAND_GROUP

#: Delays between retries of a followup that failed with Unknown Webhook
#: shortly after the interaction was deferred (see Context.followup).
UNKNOWN_WEBHOOK_RETRY_DELAYS = (0.5, 1.0, 2.0)
#: Only retry Unknown Webhook when it happens this soon after deferring.
UNKNOWN_WEBHOOK_RETRY_WINDOW = 10.0


def split_sub_command(options: list | None) -> tuple[str | None, str | None, list]:
    """
    Split application command options into (group, sub command, leaf options).

    Works for commands, sub commands, sub command groups and autocomplete
    payloads. ``options`` keys may be missing when a sub command has no
    arguments.
    """
    options = options or []
    if options and isinstance(options[0], dict):
        first = options[0]
        if first.get("type") == _SUB_COMMAND_GROUP:
            subs = first.get("options") or []
            sub = subs[0] if subs else {}
            return first.get("name"), sub.get("name"), sub.get("options") or []
        if first.get("type") == _SUB_COMMAND:
            return None, first.get("name"), first.get("options") or []
    return None, None, options


def _as_list(value, cls) -> list:
    if value is None:
        return []
    if isinstance(value, cls):
        return [value]
    return [v for v in value if isinstance(v, cls)]


class Context(Interaction):
    def __init__(self, app, received: dict):
        super().__init__(received)
        self._app = app
        self.acked: bool = False
        #: Unix time at which the deferred response was handed to Discord.
        self.deferred_at: float | None = None

        group, sub, leaf = split_sub_command(self.data.get("options"))
        self.sub_command_group: str | None = group
        self.sub_command: str | None = sub
        self.options: dict = {}
        #: Name of the option being typed in (autocomplete only).
        self.focused_option: str | None = None
        for option in leaf:
            if not isinstance(option, dict) or "name" not in option:
                continue
            self.options[option["name"]] = option.get("value")
            if option.get("focused"):
                self.focused_option = option["name"]

    @property
    def app(self):
        return self._app

    async def callback(
        self,
        content: None | str = None,
        embeds: list[embed.Embed] | embed.Embed | None = None,
        components: list[ActionRow] | ActionRow | None = None,
        ephemeral: bool = False,
        response_type: int = utils.InteractionCallbackTypes.CHANNEL_MESSAGE_WITH_SOURCE,
        allowed_mentions: dict | None = None,
    ) -> dict:
        """
        Creates the first interation response.

        Parameters
        ----------
        content: str
            The content of the message
        embeds: List[disunity.Embed] | disunity.Embed
            List of embeds to send, will all be shown at once
        components: List[ActionRow] | ActionRow:
            List of components to send
            Modal can't be used here
        ephemeral: bool
            Will the message show publically or privately
        response_type: int
            Callback interaction type
        allowed_mentions: dict
            Discord allowed mentions object
        """

        message_body = {
            "type": response_type,
            "data": {
                "content": str(content) if content is not None else "",
                "embeds": [e.as_dict() for e in _as_list(embeds, embed.Embed)],
                "components": [row.to_dict() for row in _as_list(components, ActionRow)],
            },
        }

        if ephemeral:
            message_body["data"]["flags"] = utils.MessageFlags.EPHEMERAL
        if allowed_mentions is not None:
            message_body["data"]["allowed_mentions"] = allowed_mentions

        self.acked = True
        return message_body

    async def followup(
        self,
        content: None | str = None,
        embeds: list[embed.Embed] | embed.Embed | None = None,
        components: list[ActionRow] | ActionRow | None = None,
        attachments: list[Attachment] | Attachment | None = None,
        ephemeral: bool = False,
        allowed_mentions: dict | None = None,
    ) -> Message:
        """
        Used to create a follow up response to an already acked interaction.

        If the first followup fails with Unknown Webhook (10015) right after
        the interaction was deferred, it is retried a few times: Discord can
        receive the followup before it has processed the deferred response.

        Parameters
        ----------
        content: str
            The content of the message
        embeds: List[disunity.Embed] | disunity.Embed
            List of embeds to send, will all be shown at once
        components: List[ActionRow] | ActionRow:
            List of components to send with the message
            Modal can't be used here
        attachments: List[Attachment] | Attachment
            List of attachments to send with the message
        ephemeral: bool
            Will the message show publically or privately
        allowed_mentions: dict
            Discord allowed mentions object
        """

        if not self.acked:
            raise errors.InvalidMethodUse(
                "Cannot followup an interaction that hasn't been acked"
            )

        attachments = _as_list(attachments, Attachment)

        message_body = {
            "content": str(content) if content is not None else "",
            "embeds": [e.as_dict() for e in _as_list(embeds, embed.Embed)],
            "components": [row.to_dict() for row in _as_list(components, ActionRow)],
            "attachments": [],
        }
        for i, att in enumerate(attachments):
            entry = {"id": i, "filename": att.filename}
            if att.description is not None:
                entry["description"] = att.description
            message_body["attachments"].append(entry)

        if ephemeral:
            message_body["flags"] = utils.MessageFlags.EPHEMERAL
        if allowed_mentions is not None:
            message_body["allowed_mentions"] = allowed_mentions

        files = None
        if attachments:
            files = [
                {"id": i, "filename": att.filename, "content": att.content}
                for i, att in enumerate(attachments)
            ]

        maybe_message = await self._webhook_request(
            "POST",
            f"webhooks/{self._app.config['CLIENT_ID']}/{self.token}",
            payload=message_body,
            files=files,
        )

        return Message(maybe_message, self._app, self.token)

    async def _webhook_request(self, method: str, url: str, **kwargs):
        """make_https_request with the Unknown Webhook retry described in followup()."""
        delays = iter(UNKNOWN_WEBHOOK_RETRY_DELAYS)
        attempt = 0
        while True:
            try:
                result = await self._app.make_https_request(method, url, **kwargs)
            except errors.HTTPRequestError as exc:
                if exc.code != 10015:
                    raise
                delay = next(delays, None)
                if delay is None or not self._recently_deferred():
                    self._log_unknown_webhook(attempt)
                    raise
                attempt += 1
                await asyncio.sleep(delay)
                continue

            if attempt:
                log.warning(
                    "Followup for interaction %s succeeded after %d Unknown Webhook "
                    "retries (Discord had not processed the deferred response yet). %s",
                    self.id,
                    attempt,
                    self.timing_summary(),
                )
            return result

    def _recently_deferred(self) -> bool:
        return (
            self.deferred_at is not None
            and time.time() - self.deferred_at < UNKNOWN_WEBHOOK_RETRY_WINDOW
        )

    def timing_summary(self) -> str:
        """Human readable latency info, useful when debugging expired tokens."""
        created = self.created_at
        parts = [f"received {self.received_at - created:.2f}s after creation"]
        if self.deferred_at is not None:
            parts.append(f"deferred {self.deferred_at - created:.2f}s after creation")
        parts.append(f"now {time.time() - created:.2f}s after creation")
        return ", ".join(parts)

    def _log_unknown_webhook(self, retries: int):
        hint = ""
        if self.deferred_at is not None and self.deferred_at - self.created_at > 3:
            hint = (
                " The deferred response was sent more than 3s after Discord created "
                "the interaction, so Discord had already invalidated the token - "
                "the event loop was probably blocked."
            )
        log.warning(
            "Unknown Webhook (10015) for interaction %s after %d retries: %s.%s",
            self.id,
            retries,
            self.timing_summary(),
            hint,
        )

    async def modal_response(self, modal: Modal):
        """
        Responds to the interaction with a modal.
        The interaction can't be previously acknowledged.

        Parameters
        ----------
        modal : components.Modal
            The modal to respond with.
        """

        self.acked = True
        return {"type": utils.InteractionCallbackTypes.MODAL, "data": modal.to_dict()}
