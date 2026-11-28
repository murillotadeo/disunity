from __future__ import annotations

import time

from .. import utils
from ..errors import InvalidMethodUse
from .member import Member
from .user import User

DISCORD_EPOCH_MS = 1420070400000


def snowflake_time(snowflake: int) -> float:
    """Unix timestamp (seconds) at which a Discord snowflake was created."""
    return ((int(snowflake) >> 22) + DISCORD_EPOCH_MS) / 1000


def _flatten_modal_components(components: list | None) -> list[dict]:
    """
    Every input component of a modal submit, in order.

    Handles both the legacy layout (action rows, type 1, with ``components``)
    and Label components (type 18, with a single ``component``).
    """
    result: list[dict] = []
    for comp in components or []:
        if not isinstance(comp, dict):
            continue
        if "components" in comp:
            result.extend(_flatten_modal_components(comp["components"]))
        elif "component" in comp:
            result.extend(_flatten_modal_components([comp["component"]]))
        elif "custom_id" in comp:
            result.append(comp)
    return result


def _metadata_user(message: dict) -> User | None:
    """The user that triggered the interaction which created ``message``."""
    for key in ("interaction_metadata", "interaction"):
        user = (message.get(key) or {}).get("user")
        if user:
            return User(user)
    return None


class Interaction:
    def __init__(self, received: dict):
        self.raw: dict = received
        #: Local unix time at which the payload was parsed.
        self.received_at: float = time.time()

        self.id: int = int(received["id"])
        self.application_id: int | None = (
            int(received["application_id"]) if received.get("application_id") else None
        )
        self.token: str = received["token"]
        self.interaction_type: int = int(received["type"])
        self.app_permissions: int = int(received.get("app_permissions") or 0)
        self.guild_id: int | None = (
            int(received["guild_id"]) if received.get("guild_id") else None
        )
        self.channel_id: int | None = (
            int(received["channel_id"]) if received.get("channel_id") else None
        )
        self.locale: str | None = received.get("locale")
        self.guild_locale: str | None = received.get("guild_locale")

        self.data: dict = received.get("data") or {}
        self.resolved: None | dict = self.data.get("resolved", None)
        self.component_type: None | int = self.data.get("component_type", None)
        self.custom_id: None | str = self.data.get("custom_id", None)
        #: Component name and arguments parsed from custom_id (see utils.make_custom_id).
        self.component_name: str | None = None
        self.custom_args: list[str] = []
        if self.custom_id is not None:
            self.component_name, self.custom_args = utils.parse_custom_id(self.custom_id)
        self.values: list = self.data.get("values", [])
        self.command_name: str | None = self.data.get("name", None)

        self.member: None | Member = None
        self.used_by: None | User = None
        self.modal_values: None | list[dict] = None

        if "member" in received:  # guild interaction
            self.member = Member(received["member"], self.guild_id)
            author = self.member.user
        else:  # DM interaction
            author = User(received["user"]) if received.get("user") else None
        self.invoked_by: User | None = author

        if self.interaction_type == utils.InteractionTypes.MESSAGE_COMPONENT:
            # invoked_by is whoever used the command that created the message,
            # used_by is whoever clicked the component.
            self.invoked_by = _metadata_user(received.get("message") or {})
            self.used_by = author

        elif self.interaction_type == utils.InteractionTypes.MODAL_SUBMIT:
            self.modal_values = _flatten_modal_components(self.data.get("components"))

    @property
    def created_at(self) -> float:
        """Unix timestamp at which Discord created the interaction."""
        return snowflake_time(self.id)

    def modal_value(self, custom_id: str, default: str | None = None) -> str | None:
        """Value of the modal input with the given custom_id."""
        for comp in self.modal_values or []:
            if comp.get("custom_id") == custom_id:
                return comp.get("value", default)
        return default

    def modal_select_values(self, custom_id: str) -> list[str]:
        """Selected values of the modal select with the given custom_id, [] when missing."""
        for comp in self.modal_values or []:
            if comp.get("custom_id") == custom_id:
                return list(comp.get("values") or [])
        return []

    def check_user(self) -> bool:
        """
        For components, checks if the component user and
        the interaction author are the same.

        Returns False when the message wasn't created by an interaction
        (there is no author to compare with).
        """

        if self.interaction_type != utils.InteractionTypes.MESSAGE_COMPONENT:
            raise InvalidMethodUse("Interaction is not a component interaction")

        if self.invoked_by is None or self.used_by is None:
            return False
        return self.invoked_by.id == self.used_by.id
