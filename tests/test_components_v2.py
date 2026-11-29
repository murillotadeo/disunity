import pytest

from disunity import Attachment, errors
from disunity.models import (
    ActionRow,
    Button,
    ChannelSelect,
    ComponentTypes,
    Container,
    File,
    Label,
    MediaGallery,
    MediaGalleryItem,
    MentionableSelect,
    MenuOption,
    Modal,
    RoleSelect,
    Section,
    SelectDefaultValue,
    SelectMenu,
    SelectMenuOption,
    Separator,
    SeparatorSpacing,
    TextDisplay,
    Thumbnail,
    UserSelect,
    UserTextInput,
)
from disunity.models.components import iter_components
from disunity.utils import MessageFlags

V2Error = errors.ComponentsV2Error


def btn():
    return Button("b-1", "B")


def test_error_is_value_error():
    assert issubclass(V2Error, ValueError)
    assert issubclass(V2Error, errors.DisunityError)


def test_flag_and_types():
    assert MessageFlags.IS_COMPONENTS_V2 == 32768
    assert ComponentTypes.CONTAINER == 17
    assert ComponentTypes.LABEL == 18
    assert SeparatorSpacing.LARGE == 2


# ------------------------------------------------------------------ TextDisplay


def test_text_display():
    assert TextDisplay("hi").to_dict() == {"type": 10, "content": "hi"}
    assert TextDisplay("hi", id=3).to_dict() == {"type": 10, "content": "hi", "id": 3}


def test_text_display_errors():
    with pytest.raises(V2Error):
        TextDisplay("")
    with pytest.raises(V2Error):
        TextDisplay("x" * 4001)
    assert TextDisplay("x" * 4000)


# -------------------------------------------------------------------- Thumbnail


def test_thumbnail():
    assert Thumbnail("https://x/y.png").to_dict() == {
        "type": 11,
        "media": {"url": "https://x/y.png"},
    }
    full = Thumbnail("https://x/y.png", description="d", spoiler=True, id=2)
    assert full.to_dict() == {
        "type": 11,
        "media": {"url": "https://x/y.png"},
        "description": "d",
        "spoiler": True,
        "id": 2,
    }


def test_thumbnail_attachment():
    att = Attachment("a.png", b"x")
    assert Thumbnail(att).to_dict()["media"] == {"url": "attachment://a.png"}


def test_thumbnail_errors():
    with pytest.raises(V2Error):
        Thumbnail("")
    with pytest.raises(V2Error):
        Thumbnail("u", description="d" * 1025)


# ----------------------------------------------------------------- MediaGallery


def test_media_gallery_item():
    assert MediaGalleryItem("u").to_dict() == {"media": {"url": "u"}}
    assert MediaGalleryItem("u", description="d", spoiler=True).to_dict() == {
        "media": {"url": "u"},
        "description": "d",
        "spoiler": True,
    }
    with pytest.raises(V2Error):
        MediaGalleryItem("u", description="d" * 1025)


def test_media_gallery_wraps_bare_items():
    att = Attachment("a.png", b"x")
    gallery = MediaGallery(["https://x/1.png", att, MediaGalleryItem("u", spoiler=True)], id=4)
    assert gallery.to_dict() == {
        "type": 12,
        "items": [
            {"media": {"url": "https://x/1.png"}},
            {"media": {"url": "attachment://a.png"}},
            {"media": {"url": "u"}, "spoiler": True},
        ],
        "id": 4,
    }


def test_media_gallery_count_errors():
    with pytest.raises(V2Error):
        MediaGallery([])
    with pytest.raises(V2Error):
        MediaGallery(["u"] * 11)
    assert MediaGallery(["u"] * 10)


# ------------------------------------------------------------------------- File


def test_file():
    assert File("a.txt").to_dict() == {"type": 13, "file": {"url": "attachment://a.txt"}}
    assert File("attachment://a.txt", spoiler=True, id=1).to_dict() == {
        "type": 13,
        "file": {"url": "attachment://a.txt"},
        "spoiler": True,
        "id": 1,
    }
    assert File(Attachment("b.txt", b"")).to_dict()["file"] == {"url": "attachment://b.txt"}


def test_file_errors():
    with pytest.raises(V2Error, match="attachment://"):
        File("https://x/a.txt")
    with pytest.raises(V2Error):
        File("")
    with pytest.raises(V2Error):
        File("attachment://")


# -------------------------------------------------------------------- Separator


def test_separator():
    assert Separator().to_dict() == {"type": 14, "divider": True, "spacing": 1}
    assert Separator(divider=False, spacing=SeparatorSpacing.LARGE, id=9).to_dict() == {
        "type": 14,
        "divider": False,
        "spacing": 2,
        "id": 9,
    }


def test_separator_spacing_error():
    with pytest.raises(V2Error):
        Separator(spacing=3)


# --------------------------------------------------------------------- Section


def test_section_with_button_and_thumbnail():
    section = Section([TextDisplay("a"), "b"], btn(), id=1)
    assert section.to_dict() == {
        "type": 9,
        "components": [{"type": 10, "content": "a"}, {"type": 10, "content": "b"}],
        "accessory": btn().to_dict(),
        "id": 1,
    }
    thumb = Thumbnail("u")
    assert Section("only", thumb).to_dict() == {
        "type": 9,
        "components": [{"type": 10, "content": "only"}],
        "accessory": thumb.to_dict(),
    }
    assert Section(TextDisplay("x"), thumb).to_dict()["components"] == [
        {"type": 10, "content": "x"}
    ]


def test_section_errors():
    with pytest.raises(V2Error, match="1 to 3 TextDisplay components, got 4"):
        Section(["a", "b", "c", "d"], btn())
    with pytest.raises(V2Error):
        Section([], btn())
    with pytest.raises(V2Error):
        Section(["a"], TextDisplay("x"))
    with pytest.raises(V2Error):
        Section(["a"], None)
    with pytest.raises(V2Error):
        Section([Separator()], btn())


# ------------------------------------------------------------------- Container


def test_container():
    row = ActionRow([btn()])
    container = Container(
        [
            "text",
            Section("s", btn()),
            MediaGallery(["u"]),
            Separator(),
            File("a.txt"),
            row,
        ],
        accent_color=0xFF0000,
        spoiler=True,
        id=5,
    )
    assert container.to_dict() == {
        "type": 17,
        "components": [
            {"type": 10, "content": "text"},
            Section("s", btn()).to_dict(),
            MediaGallery(["u"]).to_dict(),
            Separator().to_dict(),
            File("a.txt").to_dict(),
            row.to_dict(),
        ],
        "accent_color": 0xFF0000,
        "spoiler": True,
        "id": 5,
    }
    assert Container([TextDisplay("x")]).to_dict() == {
        "type": 17,
        "components": [{"type": 10, "content": "x"}],
    }
    assert Container(["x"], accent_color=0).to_dict()["accent_color"] == 0


def test_container_errors():
    with pytest.raises(V2Error, match="Thumbnail can only be used as a Section accessory"):
        Container([Thumbnail("u")])
    with pytest.raises(V2Error, match="Container"):
        Container([Container([])])
    with pytest.raises(V2Error):
        Container([Label("l", UserTextInput("c"))])
    with pytest.raises(V2Error):
        Container([btn()])
    for bad in (-1, 0x1000000, True, 1.5):
        with pytest.raises(V2Error):
            Container([], accent_color=bad)


# ------------------------------------------------------- SelectDefaultValue/selects


def test_select_default_value():
    assert SelectDefaultValue(5, "user").to_dict() == {"id": "5", "type": "user"}
    with pytest.raises(V2Error):
        SelectDefaultValue(5, "emoji")


def test_user_role_selects():
    assert UserSelect("u").to_dict() == {"type": 5, "custom_id": "u"}
    assert RoleSelect("r").to_dict() == {"type": 6, "custom_id": "r"}
    select = UserSelect(
        "u",
        placeholder="p",
        default_values=[1, "2", SelectDefaultValue(3, "user")],
        min_values=0,
        max_values=5,
        disabled=True,
        required=False,
        id=7,
    )
    assert select.to_dict() == {
        "type": 5,
        "custom_id": "u",
        "placeholder": "p",
        "default_values": [
            {"id": "1", "type": "user"},
            {"id": "2", "type": "user"},
            {"id": "3", "type": "user"},
        ],
        "min_values": 0,
        "max_values": 5,
        "required": False,
        "id": 7,
        "disabled": True,
    }
    assert RoleSelect("r", default_values=[9]).to_dict()["default_values"] == [
        {"id": "9", "type": "role"}
    ]


def test_mentionable_select():
    assert MentionableSelect("m").to_dict() == {"type": 7, "custom_id": "m"}
    select = MentionableSelect("m", default_values=[SelectDefaultValue(1, "role")])
    assert select.to_dict()["default_values"] == [{"id": "1", "type": "role"}]
    with pytest.raises(V2Error):
        MentionableSelect("m", default_values=[1])


def test_channel_select():
    assert ChannelSelect("c").to_dict() == {"type": 8, "custom_id": "c"}
    select = ChannelSelect("c", channel_types=[0, 2], default_values=[5], id=2)
    assert select.to_dict() == {
        "type": 8,
        "custom_id": "c",
        "default_values": [{"id": "5", "type": "channel"}],
        "channel_types": [0, 2],
        "id": 2,
    }


def test_select_errors():
    with pytest.raises(V2Error):
        UserSelect("")
    with pytest.raises(V2Error):
        UserSelect("x" * 101)
    assert UserSelect("x" * 100)
    with pytest.raises(V2Error):
        UserSelect("u", placeholder="p" * 151)
    with pytest.raises(V2Error):
        UserSelect("u", min_values=-1)
    with pytest.raises(V2Error):
        UserSelect("u", min_values=26)
    with pytest.raises(V2Error):
        UserSelect("u", max_values=0)
    with pytest.raises(V2Error):
        UserSelect("u", max_values=26)
    with pytest.raises(V2Error):
        UserSelect("u", min_values=3, max_values=2)
    # default min is 1, so min_values=2 with the default max of 1 is invalid
    with pytest.raises(V2Error):
        UserSelect("u", min_values=2)
    with pytest.raises(V2Error):
        UserSelect("u", default_values=[1, 2])
    with pytest.raises(V2Error):
        UserSelect("u", default_values=[], min_values=1)
    assert UserSelect("u", default_values=[], min_values=0)
    with pytest.raises(V2Error):
        UserSelect("u", id=True)


# ------------------------------------------------------------------------ Label


def test_label_text_input_drops_label():
    inp = UserTextInput("t", "Old label", 2)
    label = Label("New", inp, description="desc", id=1)
    expected_input = dict(inp.to_dict())
    expected_input.pop("label")
    assert label.to_dict() == {
        "type": 18,
        "label": "New",
        "description": "desc",
        "component": expected_input,
        "id": 1,
    }
    assert "label" in inp.to_dict()  # the child is not mutated


def test_label_select_drops_disabled():
    menu = SelectMenu("m", [SelectMenuOption("a", 1)])
    data = Label("L", menu).to_dict()
    assert "disabled" not in data["component"]
    assert menu.to_dict()["disabled"] is False
    assert Label("L", UserSelect("u")).to_dict() == {
        "type": 18,
        "label": "L",
        "component": {"type": 5, "custom_id": "u"},
    }


def test_label_errors():
    with pytest.raises(V2Error):
        Label("", UserSelect("u"))
    with pytest.raises(V2Error):
        Label("x" * 46, UserSelect("u"))
    with pytest.raises(V2Error):
        Label("L", UserSelect("u"), description="d" * 101)
    with pytest.raises(V2Error, match="disabled"):
        Label("L", UserSelect("u", disabled=True))
    with pytest.raises(V2Error, match="disabled"):
        Label("L", SelectMenu("m", [], disabled=True))
    with pytest.raises(V2Error):
        Label("L", btn())


# --------------------------------------------------------------- Modal and legacy


def test_modal_with_labels_and_text_display():
    modal = Modal(
        "Title",
        "modal-1",
        [
            TextDisplay("intro"),
            Label("Name", UserTextInput("name", style=1)),
            Label("Pick", RoleSelect("role", required=True)),
        ],
    )
    assert modal.to_dict() == {
        "title": "Title",
        "custom_id": "modal-1",
        "components": [
            {"type": 10, "content": "intro"},
            {
                "type": 18,
                "label": "Name",
                "component": {
                    "type": 4,
                    "custom_id": "name",
                    "style": 1,
                    "required": False,
                    "max_length": 4000,
                },
            },
            {
                "type": 18,
                "label": "Pick",
                "component": {"type": 6, "custom_id": "role", "required": True},
            },
        ],
    }


def test_modal_mixes_legacy_inputs_with_labels():
    modal = Modal("T", "m", [UserTextInput("a", "A"), Label("B", UserTextInput("b"))])
    comps = modal.to_dict()["components"]
    assert comps[0] == ActionRow([UserTextInput("a", "A")]).to_dict()
    assert comps[1]["type"] == 18


def test_modal_legacy_payload_unchanged():
    modal = Modal("T", "m", [UserTextInput("a", "A", 2, 1, 10, True, "v", "p")])
    assert modal.to_dict() == {
        "title": "T",
        "custom_id": "m",
        "components": [
            {
                "type": 1,
                "components": [
                    {
                        "type": 4,
                        "custom_id": "a",
                        "style": 2,
                        "label": "A",
                        "required": True,
                        "max_length": 10,
                        "value": "v",
                        "placeholder": "p",
                        "min_length": 1,
                    }
                ],
            }
        ],
    }


def test_modal_legacy_has_no_new_checks():
    long_title = "t" * 60
    assert Modal(long_title, "m", [UserTextInput("a", "A")] * 6).to_dict()["title"] == long_title
    with pytest.raises(ValueError):
        Modal("T", "m", [])


def test_modal_unlabelled_input_in_action_row_errors():
    with pytest.raises(V2Error, match="wrapped in a Label"):
        Modal("T", "m", [UserTextInput("a")])


def test_modal_v2_rules():
    with pytest.raises(V2Error):
        Modal("T", "m", [TextDisplay("x")] * 6)
    with pytest.raises(V2Error):
        Modal("t" * 46, "m", [TextDisplay("x")])
    with pytest.raises(V2Error):
        Modal("T", "m", [TextDisplay("x" * 3000), TextDisplay("y" * 1001)])
    assert Modal("T", "m", [TextDisplay("x" * 3000), TextDisplay("y" * 1000)])


# ------------------------------------------------ changes to existing classes


def test_user_text_input_label_optional_and_positional_compat():
    assert UserTextInput("id", "Label", 2).to_dict() == {
        "type": 4,
        "custom_id": "id",
        "style": 2,
        "label": "Label",
        "required": False,
        "max_length": 4000,
    }
    assert "label" not in UserTextInput("id").to_dict()
    assert list(UserTextInput("id", "L").to_dict()) == [
        "type",
        "custom_id",
        "style",
        "label",
        "required",
        "max_length",
    ]


def test_select_menu_new_args():
    base = SelectMenu("m", [SelectMenuOption("a", 1)], "ph", True).to_dict()
    assert base == {
        "type": 3,
        "custom_id": "m",
        "options": [{"label": "a", "value": "1"}],
        "disabled": True,
        "placeholder": "ph",
    }
    full = SelectMenu(
        "m", [], min_values=0, max_values=3, required=False
    ).to_dict()
    assert full["min_values"] == 0
    assert full["max_values"] == 3
    assert full["required"] is False
    with pytest.raises(V2Error):
        SelectMenu("m", [], min_values=26)
    with pytest.raises(V2Error):
        SelectMenu("m", [], max_values=0)
    with pytest.raises(ValueError):
        SelectMenu("m", [SelectMenuOption("a", 1)] * 26)


def test_option_default():
    assert SelectMenuOption("a", 1).to_dict() == {"label": "a", "value": "1"}
    assert SelectMenuOption("a", 1, default=True).to_dict() == {
        "label": "a",
        "value": "1",
        "default": True,
    }
    assert MenuOption("a", 1, "d", None, True).to_dict() == {
        "label": "a",
        "value": "1",
        "description": "d",
        "default": True,
    }
    assert "default" not in MenuOption("a", 1).to_dict()


# ------------------------------------------------------------------- walking


def test_iter_components():
    thumb = Thumbnail("u")
    section = Section("s", thumb)
    row = ActionRow([btn(), btn()])
    container = Container([section, row, "t"])
    walked = list(iter_components([container]))
    assert walked[0] is container
    assert section in walked
    assert thumb in walked
    assert row in walked
    assert sum(isinstance(w, dict) for w in walked) == 2
    assert sum(isinstance(w, TextDisplay) for w in walked) == 2


def test_container_child_count():
    assert len(Container([TextDisplay("x")] * 40).to_dict()["components"]) == 40
    with pytest.raises(errors.ComponentsV2Error, match="1 to 40"):
        Container([TextDisplay("x")] * 41)
    with pytest.raises(errors.ComponentsV2Error, match="1 to 40"):
        Container([])


# ------------------------------------------------------------- review follow-ups


def test_container_accepts_single_child():
    assert Container("Hello").to_dict()["components"] == [TextDisplay("Hello").to_dict()]
    assert len(Container(TextDisplay("x")).components) == 1
    assert len(Container(Section("a", Thumbnail("u"))).components) == 1
    assert len(Container(Separator()).components) == 1
    assert len(Container(ActionRow([Button("a", "b")])).components) == 1
    assert len(Container(["a", "b"]).components) == 2


def test_media_gallery_accepts_single_item():
    assert MediaGallery("a.png").to_dict()["items"] == [{"media": {"url": "a.png"}}]
    assert len(MediaGallery(Attachment("a.png", b"")).items) == 1
    assert len(MediaGallery(MediaGalleryItem("a.png")).items) == 1
    assert len(MediaGallery(["a.png", "b.png"]).items) == 2


def test_attachment_media_follows_renames():
    from disunity.models._v2 import attachment_refs

    att = Attachment("old.png", b"")
    file = File(att)
    item = MediaGalleryItem(att)
    thumb = Thumbnail(att)
    att.filename = "new.png"
    assert file.file == {"url": "attachment://new.png"}
    assert file.to_dict()["file"] == {"url": "attachment://new.png"}
    assert item.media == {"url": "attachment://new.png"}
    assert item.to_dict()["media"] == {"url": "attachment://new.png"}
    assert thumb.media == {"url": "attachment://new.png"}
    assert attachment_refs([file, MediaGallery([item]), Section("t", thumb)]) == {"new.png"}


def test_string_media_unchanged():
    assert File("doc.txt").file == {"url": "attachment://doc.txt"}
    assert File("attachment://doc.txt").file == {"url": "attachment://doc.txt"}
    assert Thumbnail("https://x/y.png").media == {"url": "https://x/y.png"}
    with pytest.raises(errors.ComponentsV2Error):
        MediaGalleryItem(Attachment("", b""))
