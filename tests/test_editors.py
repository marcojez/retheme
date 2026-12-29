"""Kate and VS Code: their colours, and settings files with comments."""

import json
import re
import time
from types import SimpleNamespace

import pytest

from retheme import cli, install, jsonc, paths, store, switch
from retheme.build import editors
from retheme.colour import contrast
from retheme.jsonc import JsonError, JsonFile, plain
from retheme.kconfig import KFile
from retheme.theme import themes

THEMES = list(themes().values())
each = pytest.mark.parametrize("t", THEMES, ids=lambda t: t.id)

SETTINGS = """\
// my settings
{
    "editor.minimap.enabled": false, // no map
    /* colours */
    "workbench.colorTheme": "Dracula",
    "workbench.colorCustomizations": {
        // darker
        "editor.background": "#101010", "a": ["}", "//no"],
    },
    "files.exclude": {"**/.git": true},
    "editor.fontFamily": "Mine, monospace" /* last */
}
"""

# ------------------------------------------------------------------ the file


def test_only_what_is_asked_changes():
    f = JsonFile(SETTINGS)
    assert list(f.items("")) == ["editor.minimap.enabled", "workbench.colorTheme",
                                 "workbench.colorCustomizations", "files.exclude",
                                 "editor.fontFamily"]  # fmt: skip
    f.set("", "workbench.colorTheme", '"Monokai"')
    assert f.text() == SETTINGS.replace("Dracula", "Monokai")
    f.set("", "editor.fontSize", "14")
    assert f.text().endswith('"Mine, monospace",\n    "editor.fontSize": 14 /* last */\n}\n')
    f.set("", "editor.fontSize", None)
    assert f.text() == SETTINGS.replace("Dracula", "Monokai")


@pytest.mark.parametrize("key", list(JsonFile(SETTINGS).items("")))
def test_a_key_can_go_and_come_back(key):
    f = JsonFile(SETTINGS)
    before = f.items("")
    f.set("", key, None)
    left = json.loads(plain(f.text()))
    assert key not in left and len(left) == 4
    for comment in ("// my settings", "/* colours */", "/* last */"):
        assert comment in f.text()
    f.set("", key, before[key])
    assert json.loads(plain(f.text())) == json.loads(plain(SETTINGS))
    assert f.get("", key) == before[key], "with its comments"


@pytest.mark.parametrize("text", ["", "\n", "{}", "{}\n", "{ }", "// x\n{\n}\n", '{\n  "a": 1,\n}\n'])
def test_the_first_and_the_last_one(text):
    f = JsonFile(text)
    had = f.items("")
    f.set("", "b", '{"c":[1,"2"]}')
    assert json.loads(plain(f.text())) == {**{k: 1 for k in had}, "b": {"c": [1, "2"]}}
    f.set("", "b", None)
    for key in had:
        f.set("", key, None)
    assert json.loads(plain(f.text())) == {}


@pytest.mark.parametrize("text", ["[1]", "{", '{"a"}', '{"a": }', '{"a": 1 "b": 2}', '{"a": tru}',
                                  '{"a": "x', "nonsense"])  # fmt: skip
def test_a_damaged_file(text, tmp_path):
    with pytest.raises(JsonError):
        JsonFile(text)
    (tmp_path / "x.json").write_text(text)
    assert jsonc.read(tmp_path / "x.json") is None


def test_values_that_mean_the_same():
    assert JsonFile.same('{"a": 1, /* x */ "b": [2,]}', '{"b":[2],"a":1}')
    assert not JsonFile.same("1", None) and JsonFile.same(None, None) and not JsonFile.same("1", '"1"')


# ------------------------------------------------------------------ colours


@each
def test_code_is_readable(t):
    ink = editors.syntax(t)
    for name, i in ink.items():
        assert contrast(i.colour, t.view) >= 4.5, name
    data = json.loads(editors.kate(t))
    back, over = editors.selection(t)
    assert contrast(over, back) >= 4.5
    colours = data["editor-colors"]
    # how Kate finds it by itself: the desktop's own two colours
    assert (colours["BackgroundColor"], colours["TextSelection"]) == (t.view, t.highlight)
    assert contrast(colours["LineNumbers"], t.view) >= 3
    assert len(data["text-styles"]) == 31 and data["metadata"]["name"] == t.asset
    for text in re.findall(r'"#[^"]*"', editors.kate(t)):
        assert re.fullmatch(r'"#[0-9a-f]{6}"', text)


@each
def test_vs_code_is_readable(t):
    settings = {k: json.loads(v) for k, v in editors.code(t).items()}
    (name, ui), = settings["workbench.colorCustomizations"].items()
    assert name == f"[{settings['workbench.colorTheme']}]"
    for key, value in ui.items():
        assert re.fullmatch(r"#[0-9a-f]{6}([0-9a-f]{2})?", value), key
        front = next((key.replace(b, f) for b, f in (
            ("Background", "Foreground"), ("background", "foreground")) if b in key), None)
        if front in ui and len(value) == 7:
            assert contrast(ui[front], value) >= 3, key
    rules, = settings["editor.tokenColorCustomizations"].values()
    scopes = [s for r in rules["textMateRules"] for s in r["scope"]]
    assert len(set(scopes)) == len(scopes)


# ------------------------------------------------------------------ loading


@pytest.fixture
def desktop(home, complete, quick_wallpapers):
    folder = home / ".config"
    (folder / "Code/User").mkdir(parents=True)
    (folder / "Code/User/settings.json").write_text(SETTINGS)
    (folder / "katerc").write_text(
        "[General]\nA=1\n\n[KTextEditor Renderer]\nAuto Color Theme Selection=false\n"
        "Color Theme=Dracula\nText Font=Mine,10\nWord Wrap Marker=true\n")  # fmt: skip
    install.install(themes()["amiga"])
    return folder


def test_editors_get_a_themes_colours_and_undo_brings_back_their_own(desktop):
    kate = (desktop / "katerc").read_text()
    cli.main(["amiga"])
    text = (desktop / "Code/User/settings.json").read_text()
    data = json.loads(plain(text))
    assert data["workbench.colorTheme"] == "Visual Studio Dark" and data["editor.fontSize"] == 16
    assert data["files.exclude"] == {"**/.git": True} and "// no map" in text
    v = store.newest("amiga")
    f = KFile.read(desktop / "katerc")
    assert f.items("KTextEditor Renderer") == {
        "Auto Color Theme Selection": "true", "Color Theme": f"Retheme-amiga-{v.hash[:7]}",
        "Word Wrap Marker": "true"}  # fmt: skip
    folder = paths.data() / "org.kde.syntax-highlighting/themes"
    data = json.loads((folder / f"Retheme-amiga-{v.hash[:7]}.theme").read_text())
    assert data["metadata"]["name"] == f"Retheme-amiga-{v.hash[:7]}"
    assert not (desktop / "kwriterc").exists() and not (desktop / "VSCodium").exists()
    assert switch.changed(v) == {}
    cli.main(["undo"])
    after = (desktop / "Code/User/settings.json").read_text()
    assert json.loads(plain(after)) == json.loads(plain(SETTINGS))
    assert "// darker" in after and "// my settings" in after
    assert KFile.read(desktop / "katerc").items("KTextEditor Renderer") == KFile(kate).items(
        "KTextEditor Renderer")  # fmt: skip


def test_a_settings_file_that_is_damaged_is_left_alone(desktop, capsys):
    (desktop / "Code/User/settings.json").write_text('{"a": ')
    cli.main(["amiga"])
    assert (desktop / "Code/User/settings.json").read_text() == '{"a": '
    cli.main(["save", "mine:look"])
    assert "look.apps.vscode" not in store.newest("mine").parts


def test_a_theme_has_nothing_for_programs_that_were_not_there(desktop):
    cli.main(["save", "with:look.apps"])
    assert {"look.apps.kate", "look.apps.vscode"} <= set(store.newest("with").parts)
    (desktop / "Code/User/settings.json").unlink()
    (desktop / "Code/User").rmdir(), (desktop / "katerc").unlink()
    cli.main(["save", "without:look"])
    assert not {"look.apps.kate", "look.apps.vscode"} & set(store.newest("without").parts)
    cli.main(["with"])
    assert not (desktop / "katerc").exists() and not (desktop / "Code/User").exists()


def test_own_colours_for_kate_are_packed(desktop, tmp_path, monkeypatch):
    folder = paths.data() / "org.kde.syntax-highlighting/themes"
    (folder / "any.theme").write_text('{"metadata": {"name": "Dracula"}}')
    (folder / "bad.theme").write_text("{")
    cli.main(["save", "mine:look.apps.kate"])
    cli.main(["export", "mine", str(tmp_path / "x.retheme")])
    import tarfile

    with tarfile.open(tmp_path / "x.retheme") as tar:
        assert "assets/data/org.kde.syntax-highlighting/themes/any.theme" in tar.getnames()


@pytest.mark.parametrize("late", [False, True])
def test_an_open_kate_writes_its_old_font_back(desktop, monkeypatch, late):
    """``late``: only when retheme has stopped waiting for it."""
    v, group = store.newest("amiga").only(["look.apps.kate"]), "KTextEditor Renderer"
    writes = []

    def kate(*_):
        if len(writes) < 2:
            writes.append(1)
            f = KFile.read(desktop / "katerc")
            f.set(group, "Text Font", "Old,10")
            f.write(desktop / "katerc")
        return True

    monkeypatch.setattr(switch.live, "editors", lambda: True)
    if late:
        monkeypatch.setattr(switch, "_kate", lambda *_: [] if kate() else [])
    else:
        clock = [0.0]
        monkeypatch.setattr(switch, "time", SimpleNamespace(
            monotonic=lambda: clock[0], time_ns=time.time_ns,
            sleep=lambda s: (kate(), clock.__setitem__(0, clock[0] + s))))  # fmt: skip
    result = switch.load(v, force=True)
    assert result.warnings.count(switch.KATE_FONT) == 1 and writes
    assert KFile.read(desktop / "katerc").get(group, "Text Font") is None
    assert switch.changed(v) == {}


def test_what_kate_means_by_its_settings(desktop):
    cli.main(["amiga"])
    v, group = store.newest("amiga"), "KTextEditor Renderer"

    def write(**keys):
        f = KFile.read(desktop / "katerc")
        for key, value in keys.items():
            f.set(group, key.replace("_", " "), value)
        f.write(desktop / "katerc")
        return [c.key for c in switch.changed(v).get("look.apps.kate", [])]

    fixed = KFile.read(desktop / "kdeglobals").get("General", "fixed")
    # the defaults are left out, and what it found by itself is noted
    assert write(Auto_Color_Theme_Selection=None, Color_Theme=None) == []
    assert write(Color_Theme="Breeze Dark", Text_Font=fixed + ",,0,0", Text_Font_Features="") == []
    assert write(Text_Font="Old,10") == ["Text Font"]
    assert write(Text_Font=None, Auto_Color_Theme_Selection="false") == [
        "Auto Color Theme Selection", "Color Theme"]  # fmt: skip
