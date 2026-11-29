"""Helpers shared by the message sending methods for Components V2."""

from __future__ import annotations

from .. import errors
from ..utils import MessageFlags
from .components import (
    ATTACHMENT_PREFIX,
    ActionRow,
    Container,
    File,
    Label,
    MediaGallery,
    MediaGalleryItem,
    Section,
    SelectDefaultValue,
    Separator,
    TextDisplay,
    Thumbnail,
    _check_text_total,
    iter_components,
)

#: Top-level components that are only available with Components V2.
V2_LAYOUT = (Section, TextDisplay, MediaGallery, File, Separator, Container)
#: New classes that are never valid at the top level of a message.
_NEVER_TOP_LEVEL = (Thumbnail, Label, MediaGalleryItem, SelectDefaultValue)

#: Total components in a message, nested ones included.
MAX_TOTAL_COMPONENTS = 40


def normalize(components) -> list:
    """None -> [], a single object -> [obj], an iterable -> list."""
    if components is None:
        return []
    if not isinstance(components, (str, bytes)) and hasattr(components, "__iter__"):
        return list(components)
    return [components]


def has_layout(components) -> bool:
    """Does the top level contain a Components V2 layout component?"""
    return any(isinstance(c, V2_LAYOUT) for c in normalize(components))


def v2_flags(*, ephemeral: bool = False, keep: int = 0) -> int:
    """Message flags of a Components V2 message; ``keep`` carries over flags to preserve."""
    flags = MessageFlags.IS_COMPONENTS_V2 | keep
    if ephemeral:
        flags |= MessageFlags.EPHEMERAL
    return int(flags)


def clear_legacy_fields(body: dict) -> None:
    """
    Clear the content and embeds of a legacy message that is converted to Components V2.

    Discord rejects setting the flag while they are present (verified live; content
    null + embeds [] is accepted, also on an empty deferred response).
    """
    body["content"] = None
    body["embeds"] = []


def require_components(built: list, where: str, *, converting: bool = False) -> None:
    """A Components V2 message can't be empty; ``built`` is the serialised component list."""
    if not built:
        detail = " when converting a message to Components V2" if converting else ""
        raise errors.ComponentsV2Error(
            f"{where}: a Components V2 message needs at least one component{detail}"
        )


def check_v2_fields(content, embeds, where: str) -> None:
    """Content and embeds can't be combined with Components V2."""
    if content is not None and content != "":
        raise errors.ComponentsV2Error(
            f"{where}: content can't be used with Components V2; put text in a TextDisplay"
        )
    if embeds is not None and not (isinstance(embeds, (list, tuple)) and len(embeds) == 0):
        raise errors.ComponentsV2Error(
            f"{where}: embeds can't be used with Components V2; use a Container or MediaGallery"
        )


def build_message_components(
    components, *, force_v2: bool, where: str
) -> tuple[list[dict], bool]:
    """
    Serialise the components of a message.

    Returns ``(component dicts, is_v2)``. Without V2 the result is exactly what
    the legacy code produced: only ActionRows are kept, anything else is dropped.
    """
    items = normalize(components)

    for item in items:
        if isinstance(item, _NEVER_TOP_LEVEL):
            name = type(item).__name__
            if isinstance(item, Thumbnail):
                rule = "can only be used as a Section accessory"
            elif isinstance(item, Label):
                rule = "can only be used in a modal"
            else:
                rule = "can't be used as a message component"
            raise errors.ComponentsV2Error(f"{where}: {name} {rule}")

    is_v2 = force_v2 or any(isinstance(item, V2_LAYOUT) for item in items)
    if not is_v2:
        return [item.to_dict() for item in items if isinstance(item, ActionRow)], False

    for item in items:
        if not isinstance(item, (ActionRow, *V2_LAYOUT)):
            raise errors.ComponentsV2Error(
                f"{where}: {type(item).__name__} can't be a top-level component of a "
                "Components V2 message"
            )
    walked = list(iter_components(items))
    _check_text_total(where, walked)

    # Verified live: nested components count ("Total number of components cannot
    # exceed 40"). MediaGalleryItems are not components and don't count.
    total = sum(1 for c in walked if not isinstance(c, MediaGalleryItem))
    if total > MAX_TOTAL_COMPONENTS:
        raise errors.ComponentsV2Error(
            f"{where}: a message accepts up to {MAX_TOTAL_COMPONENTS} components including "
            f"nested ones (rows, buttons, section accessories, ...), got {total}"
        )
    return [item.to_dict() for item in items], True


def attachment_refs(components) -> set[str]:
    """Filenames referenced through ``attachment://`` by Thumbnail, MediaGalleryItem and File."""
    refs: set[str] = set()
    for comp in iter_components(normalize(components)):
        if isinstance(comp, (Thumbnail, MediaGalleryItem)):
            url = comp.media["url"]
        elif isinstance(comp, File):
            url = comp.file["url"]
        else:
            continue
        if url.startswith(ATTACHMENT_PREFIX):
            refs.add(url[len(ATTACHMENT_PREFIX) :])
    return refs
