from __future__ import annotations

import inspect

from . import utils
from .identifiers import (
    Autocomplete,
    Command,
    Component,
    SubOption,
    TopLevelSubCommand,
)

__all__ = ["Package", "SubOption"]

_KINDS = ("__command__", "__component__", "__subcommand__", "__autocomplete__")


def _mark(kind: str, data: tuple, label: str):
    """Build a decorator that tags a coroutine as a handler of the given kind."""

    def decorator(coroutine):
        actual = coroutine
        if isinstance(actual, staticmethod):
            actual = actual.__func__

        if not inspect.iscoroutinefunction(actual):
            raise TypeError(f"{label} methods must be coroutine")

        for k in _KINDS:
            setattr(actual, k, k == kind)
        actual.__data__ = data
        return actual

    return decorator


class Package:
    def __init__(self):
        self.commands = []
        self.components = []

    @classmethod
    def command(
        cls, name: str, requires_ack: bool = False, requires_ephemeral: bool = False
    ):
        """
        Declare a command within the application.

        Parameters
        ----------
        name : str
            The command name
        requires_ack : bool
            Does the command need to be acked before the first response.
            Defaulted to False.
        requires_ephemeral : bool
            Only applicable if requires_ack is True. Acks the command
            using an ephemeral response. Default to False.
        """
        return _mark("__command__", (name, requires_ack, requires_ephemeral), "Command")

    @classmethod
    def component(
        cls,
        name: str,
        requires_ack: bool = False,
        requires_ephemeral: bool = False,
        timeout: float = 0.0,
    ):
        """
        Declares a component (button, select menu or modal) handler.

        Parameters
        ----------
        name : str
            The name of the component. The custom_id is matched on the part
            before the first "-", so use the format
            component_name-<anything, e.g. the interaction id>.
            The name itself must not contain "-".
        requires_ack : bool
            Does the interaction need to be acked before the first response
            Default to False.
        requires_ephemeral : bool
            Only applicable if requires_ack is True. Acks the interaction
            using an ephemeral response.
        timeout : float
            Seconds after the creation of the component's message after which
            the component stops working and replies "This component has timed
            out." 0 (default) means it never times out.
        """
        if utils.CUSTOM_ID_SEPARATOR in name:
            raise ValueError(
                f"Component name {name!r} must not contain {utils.CUSTOM_ID_SEPARATOR!r}, "
                "it is the custom_id separator"
            )
        return _mark(
            "__component__",
            (name, requires_ack, requires_ephemeral, timeout),
            "Component",
        )

    @classmethod
    def sub(
        cls,
        name: str,
        sub_commands: list[str | SubOption] | str | SubOption,
        group: None | str = None,
    ):
        """
        Declares a sub command within the application

        Parameters
        ----------
        name : str
            The name of the command base.
        sub_commands : list[str | SubOption] | str | SubOption
            The sub command options that this command has.
        group : str | None
            The group that the sub commands belong to. Defaults to None.
        """
        return _mark("__subcommand__", (name, sub_commands, group), "Sub command")

    @classmethod
    def autocomplete(cls, command_name: str):
        """
        Declares a autocomplete function for a command

        Should return a list of option choices (at most 25 are sent).
        The current option values are available in ``ctx.options`` and the
        name of the option being typed in ``ctx.focused_option``.

        Parameters
        ----------
        command_name : str
            Name of the command this autocomplete belongs to

        Example
        -------
        @Package.autocomplete("command")
        async def command_autocomplete(self, ctx: Context):
            return [{"name": "Blue", "value": "blue"}]
        """
        return _mark("__autocomplete__", (command_name,), "Autocomplete")

    def unpack(self):
        to_return = []

        for attr_name, meth in inspect.getmembers(self, inspect.iscoroutinefunction):
            if attr_name.startswith("__") and attr_name.endswith("__"):
                continue

            d = getattr(meth, "__data__", None)
            if d is None:
                continue

            if getattr(meth, "__command__", False):
                to_return.append(Command(d[0], meth, d[1], d[2]))
            elif getattr(meth, "__component__", False):
                to_return.append(Component(d[0], meth, d[1], d[2], d[3]))
            elif getattr(meth, "__subcommand__", False):
                to_return.append(TopLevelSubCommand(d[0], meth, d[1], d[2]))
            elif getattr(meth, "__autocomplete__", False):
                to_return.append(Autocomplete(d[0], meth))

        return to_return
