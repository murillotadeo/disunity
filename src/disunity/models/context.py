from __future__ import annotations

import asyncio
import logging
import time

from .. import embed, errors, utils
from ._v2 import attachment_refs, build_message_components, check_v2_fields, has_layout
from .attachment import Attachment
from .channel import Channel
from .components import ActionRow, Modal
from .interaction import Interaction
from .member import Member
from .message import Message
from .resolved_attachment import ResolvedAttachment
from .role import Role
from .user import User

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


def _attachment_entries(attachments: list[Attachment]) -> list[dict]:
    """Attachment metadata for a message body; ids match the uploaded files."""
    entries = []
    for i, att in enumerate(attachments):
        entry = {"id": i, "filename": att.filename}
        if att.description is not None:
            entry["description"] = att.description
        entries.append(entry)
    return entries


def _attachment_files(attachments: list[Attachment]) -> list[dict] | None:
    if not attachments:
        return None
    return [
        {"id": i, "filename": att.filename, "content": att.content}
        for i, att in enumerate(attachments)
    ]


class Context(Interaction):
    def __init__(self, app, received: dict):
        super().__init__(received)
        self._app = app
        self.acked: bool = False
        #: Unix time at which the deferred response was handed to Discord.
        self.deferred_at: float | None = None
        #: Whether the original response is a Components V2 message. For a component
        #: (or a modal submitted from a message) it starts as the flag of that message,
        #: which an UPDATE_MESSAGE / deferred update edits.
        message_flags = (self.raw.get("message") or {}).get("flags") or 0
        self._original_is_v2: bool = bool(message_flags & utils.MessageFlags.IS_COMPONENTS_V2)

        group, sub, leaf = split_sub_command(self.data.get("options"))
        self.sub_command_group: str | None = group
        self.sub_command: str | None = sub
        #: Id of the targeted user/message (user and message context menu commands).
        self.target_id: int | None = (
            int(self.data["target_id"]) if self.data.get("target_id") else None
        )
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
        components_v2: bool = False,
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
        components_v2: bool
            Send the message as a Components V2 message. Done automatically when
            ``components`` contains a V2 layout component (TextDisplay, Section,
            Container, ...), and when updating a message that already is V2.
            ``content`` and ``embeds`` can't be used then.
        """

        force_v2 = components_v2
        updating = response_type == utils.InteractionCallbackTypes.UPDATE_MESSAGE
        updated_is_v2 = False
        if updating:
            message = self.raw.get("message") or {}
            updated_is_v2 = bool(
                (message.get("flags") or 0) & utils.MessageFlags.IS_COMPONENTS_V2
            )
            if updated_is_v2:
                # The flag can't be removed from an existing message.
                force_v2 = True
        built, is_v2 = build_message_components(
            components, force_v2=force_v2, where="callback"
        )
        if is_v2:
            check_v2_fields(content, embeds, "callback")
            if response_type == utils.InteractionCallbackTypes.DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE:
                raise errors.ComponentsV2Error(
                    "callback: a deferred channel message can't be a Components V2 message; "
                    "defer and create the message with edit_original instead"
                )
            if not updating and attachment_refs(components):
                # An UPDATE_MESSAGE may reference attachments the message already has.
                raise errors.ComponentsV2Error(
                    "callback: can't upload files, use followup or edit_original "
                    "for components that reference attachments"
                )
            flags = utils.MessageFlags.IS_COMPONENTS_V2
            if ephemeral:
                flags |= utils.MessageFlags.EPHEMERAL
            data: dict = {"components": built, "flags": int(flags)}
            if updating and not updated_is_v2:
                # Converting a legacy message, same rule as Message edits. UNVERIFIED: the
                # docs give this rule for message edits, not for UPDATE_MESSAGE callbacks.
                data["content"] = None
                data["embeds"] = []
            if allowed_mentions is not None:
                data["allowed_mentions"] = allowed_mentions
            if response_type in (
                utils.InteractionCallbackTypes.CHANNEL_MESSAGE_WITH_SOURCE,
                utils.InteractionCallbackTypes.UPDATE_MESSAGE,
            ):
                self._original_is_v2 = True
            self.acked = True
            return {"type": response_type, "data": data}

        message_body = {
            "type": response_type,
            "data": {
                "content": str(content) if content is not None else "",
                "embeds": [e.as_dict() for e in _as_list(embeds, embed.Embed)],
                "components": built,
            },
        }

        if ephemeral:
            message_body["data"]["flags"] = utils.MessageFlags.EPHEMERAL
        if allowed_mentions is not None:
            message_body["data"]["allowed_mentions"] = allowed_mentions

        if response_type == utils.InteractionCallbackTypes.CHANNEL_MESSAGE_WITH_SOURCE:
            # A new legacy message is now the original response.
            self._original_is_v2 = False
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
        components_v2: bool = False,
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
        components_v2: bool
            Send the message as a Components V2 message. Done automatically when
            ``components`` contains a V2 layout component. ``content`` and
            ``embeds`` can't be used then, and every ``attachment://`` reference
            must match one of ``attachments``.
        """

        if not self.acked:
            raise errors.InvalidMethodUse(
                "Cannot followup an interaction that hasn't been acked"
            )

        attachments = _as_list(attachments, Attachment)

        built, is_v2 = build_message_components(
            components, force_v2=components_v2, where="followup"
        )
        if is_v2:
            check_v2_fields(content, embeds, "followup")
            self._check_attachment_refs(components, attachments, "followup")
            flags = utils.MessageFlags.IS_COMPONENTS_V2
            if ephemeral:
                flags |= utils.MessageFlags.EPHEMERAL
            message_body = {
                "components": built,
                "attachments": _attachment_entries(attachments),
                "flags": int(flags),
            }
        else:
            message_body = {
                "content": str(content) if content is not None else "",
                "embeds": [e.as_dict() for e in _as_list(embeds, embed.Embed)],
                "components": built,
                "attachments": _attachment_entries(attachments),
            }
            if ephemeral:
                message_body["flags"] = utils.MessageFlags.EPHEMERAL
        if allowed_mentions is not None:
            message_body["allowed_mentions"] = allowed_mentions

        files = _attachment_files(attachments)

        maybe_message = await self._webhook_request(
            "POST",
            f"webhooks/{self._app.config['CLIENT_ID']}/{self.token}",
            payload=message_body,
            files=files,
        )

        return Message(maybe_message, self._app, self.token)

    async def edit_original(
        self,
        content: None | str = None,
        embeds: list[embed.Embed] | embed.Embed | None = None,
        components: list[ActionRow] | ActionRow | None = None,
        attachments: list[Attachment] | Attachment | None = None,
        allowed_mentions: dict | None = None,
        components_v2: bool = False,
    ) -> Message:
        """
        Edits the original interaction response (the deferred response or the
        message sent with ``callback``).

        Only the fields that are given (not ``None``) are sent, everything else
        is left untouched. Pass ``components=[]`` to remove all components.
        Retries Unknown Webhook like ``followup``.

        The edit is a Components V2 edit when ``components`` contains a V2 layout
        component, when ``components_v2`` is set, or when the original response is
        already a V2 message (the flag can't be removed). ``content`` and ``embeds``
        can't be used then. When ``attachments`` is given, every ``attachment://``
        reference must match one of them (it is the full final list).

        Raises ``errors.InvalidMethodUse`` if the interaction hasn't been acked.
        """

        if not self.acked:
            raise errors.InvalidMethodUse(
                "Cannot edit the original response of an interaction that hasn't been acked"
            )

        is_v2 = components_v2 or self._original_is_v2 or has_layout(components)

        body: dict = {}
        if is_v2:
            check_v2_fields(content, embeds, "edit_original")
            if components is not None:
                body["components"], _ = build_message_components(
                    components, force_v2=True, where="edit_original"
                )
            body["flags"] = int(utils.MessageFlags.IS_COMPONENTS_V2)
            if not self._original_is_v2:
                # The original may be a legacy message with content or embeds: Discord rejects
                # setting the flag while they are present (verified live; content null +
                # embeds [] is accepted, also on an empty deferred response).
                body["content"] = None
                body["embeds"] = []
        else:
            if content is not None:
                body["content"] = str(content)
            if embeds is not None:
                body["embeds"] = [e.as_dict() for e in _as_list(embeds, embed.Embed)]
            if components is not None:
                body["components"], _ = build_message_components(
                    components, force_v2=False, where="edit_original"
                )
        files = None
        if attachments is not None:
            attachments = _as_list(attachments, Attachment)
            if is_v2:
                self._check_attachment_refs(components, attachments, "edit_original")
            body["attachments"] = _attachment_entries(attachments)
            files = _attachment_files(attachments)
        if allowed_mentions is not None:
            body["allowed_mentions"] = allowed_mentions

        raw = await self._webhook_request(
            "PATCH", self._original_url(), payload=body, files=files
        )
        message = Message(raw, self._app, self.token)
        if is_v2 or message.is_components_v2:
            self._original_is_v2 = True
        return message

    @staticmethod
    def _check_attachment_refs(components, attachments: list[Attachment], where: str) -> None:
        missing = attachment_refs(components) - {att.filename for att in attachments}
        if missing:
            raise errors.ComponentsV2Error(
                f"{where}: components reference attachments that were not passed: "
                + ", ".join(sorted(missing))
            )

    async def get_original(self) -> Message:
        """Fetches the original interaction response."""
        raw = await self._webhook_request("GET", self._original_url())
        return Message(raw, self._app, self.token)

    async def delete_original(self) -> None:
        """Deletes the original interaction response."""
        await self._webhook_request("DELETE", self._original_url())

    def _original_url(self) -> str:
        return f"webhooks/{self._app.config['CLIENT_ID']}/{self.token}/messages/@original"

    # ------------------------------------------------------------ resolved data

    def _option_id(self, option_name: str) -> str | None:
        value = self.options.get(option_name)
        return None if value is None else str(value)

    def _resolved(self, kind: str, key: str | None) -> dict | None:
        if key is None:
            return None
        found = ((self.resolved or {}).get(kind) or {}).get(key)
        return found if isinstance(found, dict) else None

    def _user_by_id(self, key: str | None) -> User | None:
        raw = self._resolved("users", key)
        return User(raw) if raw is not None else None

    def _member_by_id(self, key: str | None) -> Member | None:
        raw = self._resolved("members", key)
        user = self._resolved("users", key)
        if raw is None or user is None:
            return None
        return Member({**raw, "user": user}, self.guild_id)

    def get_user(self, option_name: str) -> User | None:
        """The resolved user of a user/mentionable option, None if it isn't one."""
        return self._user_by_id(self._option_id(option_name))

    def get_member(self, option_name: str) -> Member | None:
        """The resolved guild member of a user/mentionable option, None if unavailable."""
        return self._member_by_id(self._option_id(option_name))

    def get_role(self, option_name: str) -> Role | None:
        """The resolved role of a role/mentionable option."""
        raw = self._resolved("roles", self._option_id(option_name))
        return Role(raw) if raw is not None else None

    def get_channel(self, option_name: str) -> Channel | None:
        """The resolved (partial) channel of a channel option."""
        raw = self._resolved("channels", self._option_id(option_name))
        return Channel(raw) if raw is not None else None

    def get_attachment(self, option_name: str) -> ResolvedAttachment | None:
        """The resolved attachment (uploaded by the user) of an attachment option."""
        raw = self._resolved("attachments", self._option_id(option_name))
        return ResolvedAttachment(raw) if raw is not None else None

    def get_target_user(self) -> User | None:
        """The targeted user of a user context menu command."""
        return self._user_by_id(self._target_key())

    def get_target_member(self) -> Member | None:
        """The targeted guild member of a user context menu command."""
        return self._member_by_id(self._target_key())

    def get_target_message(self) -> Message | None:
        """The targeted message of a message context menu command."""
        raw = self._resolved("messages", self._target_key())
        return Message(raw, self._app, self.token) if raw is not None else None

    def _target_key(self) -> str | None:
        return None if self.target_id is None else str(self.target_id)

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
