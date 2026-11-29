from __future__ import annotations

from collections.abc import Iterable, Iterator

from .. import errors
from .attachment import Attachment


class ButtonStyles:
    PRIMARY: int = 1
    SECONDARY: int = 2
    SUCCESS: int = 3
    DANGER: int = 4
    LINK: int = 5


class TextInputStyles:
    SHORT = 1
    PARAGRAPH = 2


class ActionRow:
    """
    Represents an action row object.

    Parameters
    ----------
    components : list[Button | SelectMenu | UserTextInput]
        Components to be contained within the action row. Limited to 5 buttons per action row
        or 1 select menu per action row. UserTextInput can only be used in a modal.
    """

    def __init__(self, components: list[Button | SelectMenu | UserTextInput]):
        self.dict = {
            "type": 1,
            "components": [component.to_dict() for component in components],
        }

    def to_dict(self) -> dict:
        return self.dict


class Button:
    """
    Represents a button component.

    Parameters
    ----------
    custom_id : str | None
        The custom id of the button. Only set to None when using a ButtonStyles.LINK button style.
    style: int
        The button style, recommended use is ButtonStyles
    emoji : dict
        The emoji to be displayed on the button.
    url : str
        For a ButtonStyles.LINK style button, the url where the button will take the user.
    disabled : bool
        Will the button be disabled. Default to False.
    """

    def __init__(
        self,
        custom_id: str | None,
        label: str,
        style: int = ButtonStyles.PRIMARY,
        emoji: dict | None = None,
        url: str | None = None,
        disabled: bool = False,
    ):
        self.dict = {
            "type": 2,
            "label": label,
            "style": style,
            "disabled": disabled,
        }

        if style == ButtonStyles.LINK:
            # Discord rejects custom_id on link buttons; url is required.
            self.dict["url"] = url
        elif custom_id is not None:
            self.dict["custom_id"] = custom_id

        if emoji and isinstance(emoji, dict):
            self.dict["emoji"] = emoji

    def to_dict(self) -> dict:
        return self.dict


class SelectMenuOption:
    """
    Represents a select menu option.

    Parameters
    ----------
    label : str
        The text that will be displayed for the option name
    value : str | int
        The value of the menu option
    description : str
        The description of the menu option. Optional.
    emoji : dict
        The emoji to be displayed on the left of the menu option. Optional.
    default : bool
        Is the option selected by default. Defaults to False.
    """

    def __init__(
        self,
        label: str,
        value: str | int,
        description: str = "",
        emoji: dict | None = None,
        default: bool = False,
    ):
        self.dict = {
            "label": label,
            "value": str(value),
        }

        if description:
            self.dict["description"] = description

        if emoji and isinstance(emoji, dict):
            self.dict["emoji"] = emoji

        if default:
            self.dict["default"] = True

    def to_dict(self) -> dict:
        return self.dict


class MenuOption(SelectMenuOption):
    """Alias class for SelectMenuOption."""

    def __init__(
        self,
        label: str,
        value: str | int,
        description: str = "",
        emoji: dict | None = None,
        default: bool = False,
    ):
        super().__init__(label, value, description, emoji, default)


class SelectMenu:
    """
    Represents a select menu component object

    Parameters
    ----------
    custom_id : str
        The custom id for this component
    options : list[SelectMenuOption | MenuOption]
        The options to be displayed for this menu. Maximum of 25.
    placeholder : str
        Placeholder text for the menu
    disabled : bool
        Is the menu disabled or not
    min_values : int | None
        Minimum number of options that must be chosen (0 to 25). Optional.
    max_values : int | None
        Maximum number of options that can be chosen (1 to 25). Optional.
    required : bool | None
        Whether the menu is required, only used in modals. Optional.
    """

    def __init__(
        self,
        custom_id: str,
        options: list[SelectMenuOption | MenuOption],
        placeholder: str = "",
        disabled: bool = False,
        min_values: int | None = None,
        max_values: int | None = None,
        required: bool | None = None,
    ):
        if len(options) > 25:
            raise ValueError("SelectMenu cannot contain more than 25 options.")
        _check_value_counts("SelectMenu", min_values, max_values)

        self.dict = {
            "type": 3,
            "custom_id": custom_id,
            "options": [option.to_dict() for option in options],
            "disabled": disabled,
        }

        if placeholder:
            self.dict["placeholder"] = placeholder

        if min_values is not None:
            self.dict["min_values"] = min_values

        if max_values is not None:
            self.dict["max_values"] = max_values

        if required is not None:
            self.dict["required"] = required

    def to_dict(self) -> dict:
        return self.dict


class UserTextInput:
    """
    Represnets a user text input prompt (modal)
    Parameters
    ----------
    custom_id : str
        The custom id for this input prompt
    label : str | None
        The label for this input prompt. Leave as None when the input is wrapped in a Label.
    style : int | TextInputStyle
        The style of the text input. 1 for short, 2 for paragraph.
    min_length : int
        Minimum length for the input
    max_length : int
        The maximum length of the input, defaulted to 4000 characters.
    required : bool
        Is the input required, defaulted to False
    value : str | None
        The value of the input
    placeholder : str
        Placeholder test for the input
    """

    def __init__(
        self,
        custom_id: str,
        label: str | None = None,
        style: int = TextInputStyles.SHORT,
        min_length: int | None = None,
        max_length: int = 4000,
        required: bool = False,
        value: str | None = None,
        placeholder: str | None = None,
    ):
        self.dict = {
            "type": 4,
            "custom_id": custom_id,
            "style": style,
            "label": label,
            "required": required,
            "max_length": max_length,
        }

        if label is None:
            del self.dict["label"]

        if value is not None:
            self.dict["value"] = value

        if placeholder is not None:
            self.dict["placeholder"] = placeholder

        if min_length is not None:
            self.dict["min_length"] = min_length

    def to_dict(self) -> dict:
        return self.dict


class Modal:
    """
    Represents a Modal component object.

    Parameters
    ----------
    title : str
        The title of the Modal
    custom_id : str
        The custom id of the component
    components : list[UserTextInput | Label | TextDisplay]
        The inputs to ask the user.
        A UserTextInput is automatically put into an ActionRow, a Label or a
        TextDisplay is used as is. A UserTextInput without a label must be
        wrapped in a Label.
    """

    def __init__(
        self,
        title: str,
        custom_id: str,
        components: list[UserTextInput | Label | TextDisplay],
    ):
        if len(components) == 0:
            raise ValueError("Components list cannot be empty.")

        built = []
        for comp in components:
            if isinstance(comp, (Label, TextDisplay)):
                built.append(comp.to_dict())
                continue
            if isinstance(comp, UserTextInput) and "label" not in comp.dict:
                raise errors.ComponentsV2Error(
                    "UserTextInput without a label must be wrapped in a Label"
                )
            built.append(ActionRow([comp]).to_dict())

        if any(isinstance(comp, (Label, TextDisplay)) for comp in components):
            if not 1 <= len(components) <= 5:
                raise errors.ComponentsV2Error(
                    f"Modal accepts 1 to 5 components, got {len(components)}"
                )
            if len(title) > 45:
                raise errors.ComponentsV2Error(
                    f"Modal title is limited to 45 characters, got {len(title)}"
                )
            _check_text_total("Modal", iter_components(components))

        self.dict = {
            "title": title,
            "custom_id": custom_id,
            "components": built,
        }

    def to_dict(self) -> dict:
        return self.dict


# ---------------------------------------------------------------- Components V2


class ComponentTypes:
    """Numeric component types."""

    ACTION_ROW = 1
    BUTTON = 2
    STRING_SELECT = 3
    TEXT_INPUT = 4
    USER_SELECT = 5
    ROLE_SELECT = 6
    MENTIONABLE_SELECT = 7
    CHANNEL_SELECT = 8
    SECTION = 9
    TEXT_DISPLAY = 10
    THUMBNAIL = 11
    MEDIA_GALLERY = 12
    FILE = 13
    SEPARATOR = 14
    CONTAINER = 17
    LABEL = 18


class SeparatorSpacing:
    SMALL = 1
    LARGE = 2


#: Prefix of the urls that point at an attachment uploaded with the message.
ATTACHMENT_PREFIX = "attachment://"


def _fail(message: str):
    raise errors.ComponentsV2Error(message)


def _check_id(owner: str, id: int | None) -> None:
    if id is not None and (isinstance(id, bool) or not isinstance(id, int)):
        _fail(f"{owner} id must be an int, got {type(id).__name__}")


def _check_value_counts(owner: str, min_values: int | None, max_values: int | None) -> None:
    if min_values is not None and not 0 <= min_values <= 25:
        _fail(f"{owner} min_values must be between 0 and 25, got {min_values}")
    if max_values is not None and not 1 <= max_values <= 25:
        _fail(f"{owner} max_values must be between 1 and 25, got {max_values}")


def _check_media(owner: str, source: str | Attachment) -> str | Attachment:
    """Validate a media source (a URL or an Attachment), returning it unchanged."""
    if isinstance(source, Attachment):
        if not source.filename:
            _fail(f"{owner} media attachment has no filename")
    elif not isinstance(source, str) or not source:
        _fail(f"{owner} media must be a non-empty URL or an Attachment")
    return source


def _media_dict(source: str | Attachment) -> dict:
    """An unfurled media item; an Attachment is resolved by its current filename."""
    if isinstance(source, Attachment):
        return {"url": ATTACHMENT_PREFIX + source.filename}
    return {"url": source}


def _check_description(owner: str, description: str | None) -> None:
    if description is not None and len(description) > 1024:
        _fail(f"{owner} description is limited to 1024 characters, got {len(description)}")


def _check_text_total(owner: str, walked: Iterable) -> None:
    total = sum(len(c.content) for c in walked if isinstance(c, TextDisplay))
    if total > 4000:
        _fail(f"{owner} TextDisplay content totals {total} characters, the limit is 4000")


class TextDisplay:
    """
    Represents a text display component (Components V2).

    Parameters
    ----------
    content : str
        Markdown text, 1 to 4000 characters. The text of all TextDisplays in a
        message or modal is limited to 4000 characters in total.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(self, content: str, *, id: int | None = None):
        if not isinstance(content, str) or not content:
            _fail("TextDisplay content must be a non-empty string")
        if len(content) > 4000:
            _fail(f"TextDisplay content is limited to 4000 characters, got {len(content)}")
        _check_id("TextDisplay", id)
        self.content = content
        self.id = id

    def to_dict(self) -> dict:
        data = {"type": ComponentTypes.TEXT_DISPLAY, "content": self.content}
        if self.id is not None:
            data["id"] = self.id
        return data


class Thumbnail:
    """
    Represents a thumbnail component (Components V2). Only valid as the
    accessory of a Section.

    Parameters
    ----------
    media : str | Attachment
        A URL, or an Attachment (referenced as ``attachment://<filename>``).
    description : str | None
        Alt text, up to 1024 characters.
    spoiler : bool
        Hide the thumbnail behind a spoiler.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(
        self,
        media: str | Attachment,
        *,
        description: str | None = None,
        spoiler: bool = False,
        id: int | None = None,
    ):
        self._source = _check_media("Thumbnail", media)
        _check_description("Thumbnail", description)
        _check_id("Thumbnail", id)
        self.description = description
        self.spoiler = spoiler
        self.id = id

    @property
    def media(self) -> dict:
        """The unfurled media item, ``{"url": ...}``, resolved when read."""
        return _media_dict(self._source)

    def to_dict(self) -> dict:
        data: dict = {"type": ComponentTypes.THUMBNAIL, "media": self.media}
        if self.description is not None:
            data["description"] = self.description
        if self.spoiler:
            data["spoiler"] = True
        if self.id is not None:
            data["id"] = self.id
        return data


class MediaGalleryItem:
    """
    An item of a MediaGallery.

    Parameters
    ----------
    media : str | Attachment
        A URL, or an Attachment (referenced as ``attachment://<filename>``).
    description : str | None
        Alt text, up to 1024 characters.
    spoiler : bool
        Hide the item behind a spoiler.
    """

    def __init__(
        self,
        media: str | Attachment,
        *,
        description: str | None = None,
        spoiler: bool = False,
    ):
        self._source = _check_media("MediaGalleryItem", media)
        _check_description("MediaGalleryItem", description)
        self.description = description
        self.spoiler = spoiler

    @property
    def media(self) -> dict:
        """The unfurled media item, ``{"url": ...}``, resolved when read."""
        return _media_dict(self._source)

    def to_dict(self) -> dict:
        data: dict = {"media": self.media}
        if self.description is not None:
            data["description"] = self.description
        if self.spoiler:
            data["spoiler"] = True
        return data


class MediaGallery:
    """
    Represents a media gallery component (Components V2).

    Parameters
    ----------
    items : list[MediaGalleryItem | str | Attachment] | MediaGalleryItem | str | Attachment
        1 to 10 items. A bare URL or Attachment is wrapped in a MediaGalleryItem.
        A single item may be passed without a list.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(
        self,
        items: list[MediaGalleryItem | str | Attachment] | MediaGalleryItem | str | Attachment,
        *,
        id: int | None = None,
    ):
        if isinstance(items, (str, Attachment, MediaGalleryItem)):
            items = [items]
        built = [
            item if isinstance(item, MediaGalleryItem) else MediaGalleryItem(item)
            for item in items
        ]
        if not 1 <= len(built) <= 10:
            _fail(f"MediaGallery accepts 1 to 10 items, got {len(built)}")
        _check_id("MediaGallery", id)
        self.items = built
        self.id = id

    def _children(self) -> list:
        return list(self.items)

    def to_dict(self) -> dict:
        data: dict = {
            "type": ComponentTypes.MEDIA_GALLERY,
            "items": [item.to_dict() for item in self.items],
        }
        if self.id is not None:
            data["id"] = self.id
        return data


class File:
    """
    Represents a file component (Components V2). Only attachments of the same
    message can be displayed.

    Parameters
    ----------
    file : str | Attachment
        An Attachment, or the filename of one (``attachment://`` is added when missing).
    spoiler : bool
        Hide the file behind a spoiler.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(self, file: str | Attachment, *, spoiler: bool = False, id: int | None = None):
        attachment = None
        if isinstance(file, Attachment):
            attachment = file
            name = file.filename
        elif isinstance(file, str):
            if file.startswith(ATTACHMENT_PREFIX):
                name = file[len(ATTACHMENT_PREFIX) :]
            elif "://" in file:
                _fail("File only supports attachment:// urls")
            else:
                name = file
        else:
            _fail(f"File expects a filename or an Attachment, got {type(file).__name__}")
        if not name:
            _fail("File filename must not be empty")
        _check_id("File", id)
        self._attachment = attachment
        self._name = name
        self.spoiler = spoiler
        self.id = id

    @property
    def file(self) -> dict:
        """The unfurled file item, ``{"url": "attachment://<filename>"}``, resolved when read."""
        name = self._attachment.filename if self._attachment is not None else self._name
        return {"url": ATTACHMENT_PREFIX + name}

    def to_dict(self) -> dict:
        data: dict = {"type": ComponentTypes.FILE, "file": self.file}
        if self.spoiler:
            data["spoiler"] = True
        if self.id is not None:
            data["id"] = self.id
        return data


class Separator:
    """
    Represents a separator component (Components V2).

    Parameters
    ----------
    divider : bool
        Show a visual divider line. Defaults to True.
    spacing : int
        SeparatorSpacing.SMALL (1) or SeparatorSpacing.LARGE (2).
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(
        self,
        *,
        divider: bool = True,
        spacing: int = SeparatorSpacing.SMALL,
        id: int | None = None,
    ):
        if spacing not in (SeparatorSpacing.SMALL, SeparatorSpacing.LARGE):
            _fail(f"Separator spacing must be 1 or 2, got {spacing}")
        _check_id("Separator", id)
        self.divider = divider
        self.spacing = int(spacing)
        self.id = id

    def to_dict(self) -> dict:
        data: dict = {
            "type": ComponentTypes.SEPARATOR,
            "divider": self.divider,
            "spacing": self.spacing,
        }
        if self.id is not None:
            data["id"] = self.id
        return data


class Section:
    """
    Represents a section component (Components V2): text next to an accessory.

    Parameters
    ----------
    components : list[TextDisplay | str] | TextDisplay | str
        1 to 3 TextDisplays. A bare str is wrapped in a TextDisplay.
    accessory : Button | Thumbnail
        The accessory shown beside the text. Required.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(
        self,
        components: list[TextDisplay | str] | TextDisplay | str,
        accessory: Button | Thumbnail,
        *,
        id: int | None = None,
    ):
        if isinstance(components, (str, TextDisplay)):
            components = [components]
        built = []
        for comp in components:
            if isinstance(comp, str):
                comp = TextDisplay(comp)
            if not isinstance(comp, TextDisplay):
                _fail(f"Section accepts only TextDisplay components, got {type(comp).__name__}")
            built.append(comp)
        if not 1 <= len(built) <= 3:
            _fail(f"Section accepts 1 to 3 TextDisplay components, got {len(built)}")
        if not isinstance(accessory, (Button, Thumbnail)):
            _fail(
                "Section accessory must be a Button or a Thumbnail, "
                f"got {type(accessory).__name__}"
            )
        _check_id("Section", id)
        self.components = built
        self.accessory = accessory
        self.id = id

    def _children(self) -> list:
        return [*self.components, self.accessory]

    def to_dict(self) -> dict:
        data: dict = {
            "type": ComponentTypes.SECTION,
            "components": [comp.to_dict() for comp in self.components],
            "accessory": self.accessory.to_dict(),
        }
        if self.id is not None:
            data["id"] = self.id
        return data


class Container:
    """
    Represents a container component (Components V2).

    Parameters
    ----------
    components : list[ActionRow | TextDisplay | Section | MediaGallery | Separator | File | str]
        The children (a single child may be passed without a list). A bare str is
        wrapped in a TextDisplay.
    accent_color : int | None
        Color of the left border, 0x000000 to 0xFFFFFF.
    spoiler : bool
        Hide the container behind a spoiler.
    id : int | None
        Optional component id, unique within the message.
    """

    def __init__(
        self,
        components: list,
        *,
        accent_color: int | None = None,
        spoiler: bool = False,
        id: int | None = None,
    ):
        if isinstance(components, (str, bytes)) or not isinstance(components, Iterable):
            components = [components]
        built = []
        for comp in components:
            if isinstance(comp, str):
                comp = TextDisplay(comp)
            if isinstance(comp, Thumbnail):
                _fail("Thumbnail can only be used as a Section accessory")
            if isinstance(comp, Label):
                _fail("Label can only be used in a modal")
            if not isinstance(
                comp, (ActionRow, TextDisplay, Section, MediaGallery, Separator, File)
            ):
                _fail(f"Container does not accept {type(comp).__name__} as a child")
            built.append(comp)
        if not 1 <= len(built) <= 40:
            # Discord: "Must be between 1 and 40 in length" (verified live, not in its docs).
            _fail(f"Container accepts 1 to 40 components, got {len(built)}")
        if accent_color is not None and (
            isinstance(accent_color, bool)
            or not isinstance(accent_color, int)
            or not 0 <= accent_color <= 0xFFFFFF
        ):
            _fail(f"Container accent_color must be an int from 0 to 0xFFFFFF, got {accent_color!r}")
        _check_id("Container", id)
        self.components = built
        self.accent_color = accent_color
        self.spoiler = spoiler
        self.id = id

    def _children(self) -> list:
        return list(self.components)

    def to_dict(self) -> dict:
        data: dict = {
            "type": ComponentTypes.CONTAINER,
            "components": [comp.to_dict() for comp in self.components],
        }
        if self.accent_color is not None:
            data["accent_color"] = self.accent_color
        if self.spoiler:
            data["spoiler"] = True
        if self.id is not None:
            data["id"] = self.id
        return data


class SelectDefaultValue:
    """
    A default value of a user, role, mentionable or channel select.

    Parameters
    ----------
    id : int | str
        Snowflake of the user, role or channel.
    type : str
        ``"user"``, ``"role"`` or ``"channel"``.
    """

    TYPES = ("user", "role", "channel")

    def __init__(self, id: int | str, type: str):
        if type not in self.TYPES:
            _fail(f"SelectDefaultValue type must be one of {', '.join(self.TYPES)}, got {type!r}")
        self.id = str(id)
        self.type = type

    def to_dict(self) -> dict:
        return {"id": self.id, "type": self.type}


class _AutoSelect:
    """Base of the select menus whose options are users, roles, mentionables or channels."""

    _type: int
    _default_type: str | None = None
    _name: str

    def __init__(
        self,
        custom_id: str,
        *,
        placeholder: str | None = None,
        default_values: list[SelectDefaultValue | int | str] | None = None,
        min_values: int | None = None,
        max_values: int | None = None,
        disabled: bool = False,
        required: bool | None = None,
        id: int | None = None,
    ):
        name = self._name
        if not isinstance(custom_id, str) or not 1 <= len(custom_id) <= 100:
            _fail(f"{name} custom_id must be 1 to 100 characters")
        if placeholder is not None and len(placeholder) > 150:
            _fail(f"{name} placeholder is limited to 150 characters, got {len(placeholder)}")
        _check_value_counts(name, min_values, max_values)
        low = 1 if min_values is None else min_values
        high = 1 if max_values is None else max_values
        if low > high:
            _fail(f"{name} min_values ({low}) must not exceed max_values ({high})")

        defaults = None
        if default_values is not None:
            defaults = []
            for value in default_values:
                if not isinstance(value, SelectDefaultValue):
                    if self._default_type is None:
                        _fail(
                            f"{name} default_values must be SelectDefaultValue objects "
                            "because the type can't be inferred"
                        )
                    value = SelectDefaultValue(value, self._default_type)
                defaults.append(value)
            if not low <= len(defaults) <= high:
                _fail(
                    f"{name} default_values count must be between min_values ({low}) "
                    f"and max_values ({high}), got {len(defaults)}"
                )
        _check_id(name, id)

        self.custom_id = custom_id
        self.placeholder = placeholder
        self.default_values = defaults
        self.min_values = min_values
        self.max_values = max_values
        self.disabled = disabled
        self.required = required
        self.id = id

    def _extra(self, data: dict) -> None:
        """Hook for subclasses to add fields before ``id``."""

    def to_dict(self) -> dict:
        data: dict = {"type": self._type, "custom_id": self.custom_id}
        if self.placeholder is not None:
            data["placeholder"] = self.placeholder
        if self.default_values is not None:
            data["default_values"] = [value.to_dict() for value in self.default_values]
        if self.min_values is not None:
            data["min_values"] = self.min_values
        if self.max_values is not None:
            data["max_values"] = self.max_values
        if self.required is not None:
            data["required"] = self.required
        self._extra(data)
        if self.id is not None:
            data["id"] = self.id
        if self.disabled:
            data["disabled"] = True
        return data


class UserSelect(_AutoSelect):
    """
    Represents a user select menu.

    Parameters
    ----------
    custom_id : str
        The custom id of the component, 1 to 100 characters.
    placeholder : str | None
        Placeholder text, up to 150 characters.
    default_values : list[SelectDefaultValue | int | str] | None
        Preselected users. A bare snowflake becomes a user default.
        The count must be within min_values and max_values.
    min_values : int | None
        Minimum number of selections (0 to 25, Discord default 1).
    max_values : int | None
        Maximum number of selections (1 to 25, Discord default 1).
    disabled : bool
        Is the select disabled (messages only).
    required : bool | None
        Is a selection required (modals only).
    id : int | None
        Optional component id, unique within the message.
    """

    _type = ComponentTypes.USER_SELECT
    _default_type = "user"
    _name = "UserSelect"


class RoleSelect(_AutoSelect):
    """Represents a role select menu. Takes the same parameters as UserSelect."""

    _type = ComponentTypes.ROLE_SELECT
    _default_type = "role"
    _name = "RoleSelect"


class MentionableSelect(_AutoSelect):
    """
    Represents a mentionable (user and role) select menu. Takes the same parameters as
    UserSelect, but default_values must be SelectDefaultValue objects.
    """

    _type = ComponentTypes.MENTIONABLE_SELECT
    _default_type = None
    _name = "MentionableSelect"


class ChannelSelect(_AutoSelect):
    """
    Represents a channel select menu. Takes the same parameters as UserSelect, plus
    ``channel_types`` (list of channel type numbers the select is limited to).
    """

    _type = ComponentTypes.CHANNEL_SELECT
    _default_type = "channel"
    _name = "ChannelSelect"

    def __init__(
        self,
        custom_id: str,
        *,
        placeholder: str | None = None,
        default_values: list[SelectDefaultValue | int | str] | None = None,
        min_values: int | None = None,
        max_values: int | None = None,
        disabled: bool = False,
        required: bool | None = None,
        channel_types: list[int] | None = None,
        id: int | None = None,
    ):
        super().__init__(
            custom_id,
            placeholder=placeholder,
            default_values=default_values,
            min_values=min_values,
            max_values=max_values,
            disabled=disabled,
            required=required,
            id=id,
        )
        self.channel_types = None if channel_types is None else [int(t) for t in channel_types]

    def _extra(self, data: dict) -> None:
        if self.channel_types is not None:
            data["channel_types"] = list(self.channel_types)


class Label:
    """
    Represents a label component (Components V2, modals only), wrapping one input.

    Parameters
    ----------
    label : str
        The text of the label, 1 to 45 characters.
    component : UserTextInput | SelectMenu | UserSelect | RoleSelect | MentionableSelect | ChannelSelect
        The wrapped input. A UserTextInput's own label is dropped and a select must not be
        disabled.
    description : str | None
        Description below the label, up to 100 characters.
    id : int | None
        Optional component id, unique within the modal.
    """  # noqa: E501

    def __init__(
        self,
        label: str,
        component: UserTextInput | SelectMenu | _AutoSelect,
        *,
        description: str | None = None,
        id: int | None = None,
    ):
        if not isinstance(label, str) or not 1 <= len(label) <= 45:
            _fail("Label label must be 1 to 45 characters")
        if description is not None and len(description) > 100:
            _fail(f"Label description is limited to 100 characters, got {len(description)}")
        if not isinstance(component, (UserTextInput, SelectMenu, _AutoSelect)):
            _fail(f"Label can't wrap a {type(component).__name__}")
        _check_id("Label", id)
        self.label = label
        self.component = component
        self.description = description
        self.id = id
        self._component_dict()  # validate now

    def _component_dict(self) -> dict:
        data = dict(self.component.to_dict())
        if isinstance(self.component, UserTextInput):
            data.pop("label", None)
        else:
            if data.get("disabled"):
                _fail("Label can't wrap a disabled select, Discord rejects it in modals")
            data.pop("disabled", None)
        return data

    def _children(self) -> list:
        return [self.component]

    def to_dict(self) -> dict:
        data: dict = {"type": ComponentTypes.LABEL, "label": self.label}
        if self.description is not None:
            data["description"] = self.description
        data["component"] = self._component_dict()
        if self.id is not None:
            data["id"] = self.id
        return data


def iter_components(objs: Iterable) -> Iterator:
    """
    Yield every component object in a tree, parents before children.

    The children of an ActionRow are yielded as the plain dicts it stores; the
    other legacy components are leaves.
    """
    for obj in objs:
        yield obj
        if isinstance(obj, ActionRow):
            yield from obj.dict["components"]
        elif hasattr(obj, "_children"):
            yield from iter_components(obj._children())
