import logging

from .identifiers import (
    Autocomplete,
    CacheableSubCommand,
    Command,
    Component,
    TopLevelSubCommand,
)

log = logging.getLogger(__name__)


class ApplicationCache:
    """Registry of every handler, keyed by the name Discord sends us."""

    def __init__(self):
        self.commands: dict[str, Command | CacheableSubCommand] = {}
        self.components: dict[str, Component] = {}
        self.autocompletes: dict[str, Autocomplete] = {}

    def add_item(
        self, incoming: TopLevelSubCommand | Command | Component | Autocomplete
    ):
        if isinstance(incoming, TopLevelSubCommand):
            name = str(incoming.name)
            existing = self.commands.get(name)
            if isinstance(existing, Command):
                log.warning(
                    "Sub commands of %r replace the plain command with the same name", name
                )
                existing = None
            if existing is None:
                existing = self.commands[name] = CacheableSubCommand(name)
            existing.add(incoming)

        elif isinstance(incoming, Command):
            name = str(incoming.name)
            if name in self.commands:
                log.warning("Command %r is registered more than once; the last one wins", name)
            self.commands[name] = incoming

        elif isinstance(incoming, Component):
            name = str(incoming.name)
            if name in self.components:
                log.warning("Component %r is registered more than once; the last one wins", name)
            self.components[name] = incoming

        elif isinstance(incoming, Autocomplete):
            name = str(incoming.command_name)
            if name in self.autocompletes:
                log.warning(
                    "Autocomplete for %r is registered more than once; the last one wins", name
                )
            self.autocompletes[name] = incoming

        else:
            raise TypeError(f"Cannot cache object of type {type(incoming).__name__}")
