from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

Handler = Callable[..., Awaitable[Any]]


class SubOption:
    """
    Represents a sub command option

    Parameters
    ----------
    name : str
        The name of the sub command
    requires_ack : bool
        Does the command need to be acked (response using followup). Default
        to False
    requires_ephemeral : bool
        Only applicable if requires_ack is true. Sets the initial ack message
        to show ephemerally so following responses can be ephemeral.
    """

    def __init__(
        self, name: str, requires_ack: bool = False, requires_ephemeral: bool = False
    ):
        self.name: str = name
        self.ack: bool = requires_ack
        self.ephemeral: bool = requires_ephemeral


class _Invokable:
    """A registered handler. Calling it runs the user's coroutine."""

    coroutine: Handler

    async def __call__(self, context):
        return await self.coroutine(context)


class SubCommand(SubOption, _Invokable):
    def __init__(
        self,
        name: str,
        coroutine: Handler,
        requires_ack: bool = False,
        requires_ephemeral: bool = False,
    ):
        super().__init__(name, requires_ack, requires_ephemeral)
        self.coroutine: Handler = coroutine


class TopLevelSubCommand:
    def __init__(
        self,
        name: str,
        coroutine: Handler,
        sub_commands: list[str | SubOption] | str | SubOption | None = None,
        group: str | None = None,
    ):
        self.name: str = name
        self.coroutine: Handler = coroutine
        self.group: str | None = group
        self.sub_commands: list[SubCommand] = []

        if sub_commands is None:
            sub_commands = []
        elif not isinstance(sub_commands, list):
            sub_commands = [sub_commands]

        for sub in sub_commands:
            if isinstance(sub, str):
                self.sub_commands.append(SubCommand(sub, coroutine))
            elif isinstance(sub, SubOption):
                self.sub_commands.append(
                    SubCommand(sub.name, coroutine, sub.ack, sub.ephemeral)
                )
            else:
                raise TypeError(
                    f"Sub command options must be str or SubOption, not {type(sub).__name__}"
                )


class CacheableSubCommand:
    """All sub commands (and sub command groups) of one top level command."""

    def __init__(self, name: str):
        self.name: str = name
        self.map: dict[str, dict[str, SubCommand]] = {"sub_commands": {}}

    def add(self, incoming: TopLevelSubCommand) -> CacheableSubCommand:
        key = "sub_commands" if incoming.group is None else str(incoming.group)
        bucket = self.map.setdefault(key, {})
        for sub in incoming.sub_commands:
            bucket[str(sub.name)] = sub
        return self

    def get(self, sub_command: str, group: str | None = None) -> SubCommand | None:
        key = "sub_commands" if group is None else str(group)
        return self.map.get(key, {}).get(str(sub_command))


class Component(_Invokable):
    def __init__(
        self,
        name: str,
        coroutine: Handler,
        requires_ack: bool = False,
        requires_ephemeral: bool = False,
        timeout: float = 0.0,
    ):
        self.name: str = name
        self.coroutine: Handler = coroutine
        self.ack: bool = requires_ack
        self.ephemeral: bool = requires_ephemeral
        self.timeout: float | None = None if not timeout or timeout <= 0 else float(timeout)

    def is_expired(self, context) -> bool:
        """
        True when the component's message is older than ``timeout`` seconds.

        The age is measured from the creation time of the message the component
        is attached to. Interactions without a message (e.g. a modal opened from
        a slash command) never expire.
        """
        if self.timeout is None:
            return False

        message = context.raw.get("message") or {}
        timestamp = message.get("timestamp")
        if not timestamp:
            return False

        try:
            created = datetime.fromisoformat(timestamp)
        except ValueError:
            return False
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)

        return (datetime.now(timezone.utc) - created).total_seconds() > self.timeout


class Command(_Invokable):
    def __init__(
        self,
        name: str,
        coroutine: Handler,
        requires_ack: bool = False,
        requires_ephemeral: bool = False,
    ):
        self.name: str = name
        self.command_type: int = 2  # legacy attribute, kept for compatibility
        self.coroutine: Handler = coroutine
        self.ack: bool = requires_ack
        self.ephemeral: bool = requires_ephemeral


class Autocomplete(_Invokable):
    def __init__(self, command_name: str, coroutine: Handler):
        self.command_name: str = command_name
        self.coroutine: Handler = coroutine
