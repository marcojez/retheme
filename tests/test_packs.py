"""Installing and updating from the web, by name and by address, against a server of our own."""

import hashlib
import json
import tarfile
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import packs
import pytest

from retheme import archive, choose, cli, config, paths, source, state, store
from retheme.layers import Content, Layer


class Quiet(SimpleHTTPRequestHandler):
    asked: list[str] = []

    def do_GET(self):
        self.asked.append(self.path)
        if self.path.startswith("/away/"):
            self.send_response(302)
            self.send_header("Location", self.path.removeprefix("/away"))
            self.end_headers()
        else:
            super().do_GET()

    def log_message(self, *_):
        pass


@pytest.fixture
def site(tmp_path, monkeypatch, complete):
    """A web server for the folder ``site``, and a home to install to."""
    folder = tmp_path / "site"
    (folder / "repo").mkdir(parents=True)
    Quiet.asked = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    yield Site(folder, f"http://127.0.0.1:{server.server_port}", tmp_path, monkeypatch)
    server.shutdown()
    server.server_close()


class Site:
    def __init__(self, folder, url, tmp_path, monkeypatch):
        self.folder, self.url, self.tmp, self.patch = folder, url, tmp_path, monkeypatch
        self.go("user")
        config.file().parent.mkdir(parents=True)
        config.file().write_text(f'repository = "{url}/repo/"\n')

    def go(self, home):
        self.patch.setenv("HOME", str(self.tmp / home))
        (self.tmp / home).mkdir(exist_ok=True)

    def made(self, make, file):
        """What ``make`` returns, exported by somebody else."""
        self.go("maker")
        found = make()
        archive.export(found, self.folder / file)
        self.go("user")
        return found

    def publish(self, **changed):
        """The repository with these themes; ``changed``: other files for one of them."""
        themes = {}
        for name in ("amiga", "win95"):
            v = self.made(lambda: packs.install(name, changed.get(name))[0], f"repo/{name}.tar.gz")
            file = self.folder / f"repo/{name}.tar.gz"
            older = self.folder / f"repo/old/{v.hash[:7]}.tar.gz"
            older.parent.mkdir(exist_ok=True)
            older.write_bytes(file.read_bytes())
            past = json.loads(self.index.read_text())["themes"][name]["packs"] if self.index.exists() else []
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            entry = {"version": v.hash, "file": f"old/{v.hash[:7]}.tar.gz", "sha256": digest,
                     "size": file.stat().st_size, "assets": []}  # fmt: skip
            themes[name] = {"title": v.title, "group": "Desktop", "packs": [
                entry | {"file": f"{name}.tar.gz"}, *(
                    p | {"file": f"old/{p['version'][:7]}.tar.gz"} for p in past if p["version"] != v.hash)]}
        self.index.write_text(json.dumps({"format": 1, "themes": themes}))

    @property
    def index(self):
        return self.folder / "repo/index.json"


def plain(name="cool", **parts):
    """A theme somebody saved."""
    v = Layer(name, {p.replace("_", "."): c for p, c in parts.items()} or {
        "look.icons": Content({"kdeglobals": {"Icons": {"Theme": "Cool"}}})})  # fmt: skip
    store.add(v)
    return v


SHORTCUTS = Content({"kglobalshortcutsrc": {"kwin": {"Quit": "Meta+Q"}}})


# ------------------------------------------------------------------ the repository


def test_all_default_themes_and_one(site, capsys):
    site.publish()
    cli.main(["install", "amiga"])
    assert store.names() == ["amiga"]
    amiga = store.newest("amiga")
    assert amiga.origin == f"{site.url}/repo/amiga.tar.gz" and store.damage(amiga) == []
    assert (paths.data() / f"color-schemes/RethemeAmiga-{amiga.hash[:7]}.colors").exists()
    assert "Load it with: retheme amiga" in capsys.readouterr().out
    assert not (paths.config() / "kdeglobals").exists(), "installing loads nothing"
    Quiet.asked.clear()
    cli.main(["install", "--all"])
    assert store.names() == ["amiga", "win95"]
    assert Quiet.asked == ["/repo/index.json", "/repo/win95.tar.gz"], "nothing twice"
    said = capsys.readouterr().out
    assert "Installed win95@" in said and f"Up to date: {amiga.ref.short}" in said
    assert not list(paths.themes().glob(".*")), "nothing is left lying around"


def test_an_update_is_not_called_incomplete(site, capsys, monkeypatch):
    """Even if it is only put in its place later, as what is here has a later date."""
    monkeypatch.undo()
    monkeypatch.setenv("HOME", str(site.tmp / "user"))
    site.patch = monkeypatch
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(archive.assets, "icon_folder", lambda name: site.tmp)
    site.publish()
    cli.main(["install", "win95"])
    store.rewrite(store.newest("win95"), date="2030-01-01T00:00:00+00:00")
    site.publish(win95=packs.NEW_PROFILE)
    capsys.readouterr()
    cli.main(["update"])
    said = capsys.readouterr().out
    assert "Installed win95@" in said and "still missing" not in said


def test_an_update_and_an_older_version(site, capsys):
    site.publish()
    cli.main(["install", "--all"])
    old = store.newest("win95")
    site.publish(win95=packs.NEW_PROFILE)
    cli.main(["win95"])
    capsys.readouterr()
    cli.main(["update"])
    new = store.newest("win95")
    said = capsys.readouterr().out
    assert new.hash != old.hash and len(store.versions("win95")) == 2
    assert "still missing" not in said
    assert f"The desktop still has {old.ref.short}" in said and "Up to date: amiga@" in said
    cli.main(["remove", new.ref.short]), cli.main(["remove", old.ref.short, "--force"])
    cli.main(["install", f"win95@{old.hash[:6]}"])
    assert store.newest("win95").hash == old.hash
    with pytest.raises(SystemExit, match="there is no version ffff"):
        cli.main(["install", "win95@ffff"])
    cli.main(["install", "win95"])
    assert store.newest("win95").hash == new.hash


def test_the_newest_there_is_the_newest_here(site):
    """Even if this computer got what it has later than that was made."""
    site.publish()
    cli.main(["install", "win95"])
    first = store.newest("win95")
    store.rewrite(first, date="2030-01-01T00:00:00+00:00")
    site.publish(win95=packs.NEW_PROFILE)
    cli.main(["update", "win95"])
    assert store.newest("win95").hash != first.hash
    site.publish()  # the change is taken back
    cli.main(["update"])
    assert store.newest("win95").hash == first.hash and len(store.versions("win95")) == 2


def test_a_damaged_theme_is_fetched_again(site):
    site.publish()
    cli.main(["install", "amiga"])
    v = store.newest("amiga")
    file = next(v.folder.rglob("main.qml"))
    file.write_text("broken")
    assert store.damage(v)
    cli.main(["install", "amiga"])
    assert store.damage(store.newest("amiga")) == [] and "broken" not in file.read_text()


def test_icons_added_to_a_pack_arrive_and_go(site, monkeypatch):
    """They are not part of the version, which stays the same."""
    here = paths.data() / "icons/New/16"
    monkeypatch.setattr(store, "missing", lambda *_: [] if here.exists() else [
        store.Trouble("error", "look.icons", "icon theme “New” is not installed")])  # fmt: skip
    site.publish()
    cli.main(["install", "win95"])
    file, before = site.folder / "repo/win95.tar.gz", store.newest("win95")
    icons = site.tmp / "icons/New/16/a.svg"
    icons.parent.mkdir(parents=True)
    icons.write_text("<svg/>")
    (icons.parent / "b.svg").symlink_to("a.svg")
    site.go("maker")
    archive.write(file, [store.newest("win95")], {"data/icons/New": icons.parents[1]})
    site.go("user")
    data = json.loads(site.index.read_text())
    data["themes"]["win95"]["packs"][0] |= {
        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "assets": ["data/icons/New"]}  # fmt: skip
    site.index.write_text(json.dumps(data))
    cli.main(["update"])
    assert (here / "b.svg").readlink().name == "a.svg" and store.newest("win95").hash == before.hash
    assert store.brought() == {"data/icons/New": [str(before.ref)]}
    Quiet.asked.clear()
    cli.main(["update"])
    assert Quiet.asked == ["/repo/index.json"]
    # another theme of the user's needs them
    (paths.config() / "kdeglobals").write_text("[Icons]\nTheme=New\n")
    (here.parent / "index.theme").write_text("[Icon Theme]\n")
    cli.main(["save", "mine:icons"])
    assert store.links(store.newest("mine")) == {before.ref: ["look.icons"]}
    with pytest.raises(SystemExit, match="needed by mine@"):
        cli.main(["remove", "win95"])
    cli.main(["remove", "mine", "--force"]), cli.main(["remove", "win95"])
    assert here.exists() and store.brought() == {"data/icons/New": []}, "the desktop has them"
    (paths.config() / "kdeglobals").write_text("[Icons]\nTheme=breeze\n")
    plain("other"), cli.main(["remove", "other"])
    assert not here.exists() and not here.parent.exists() and store.brought() == {}


def test_icons_stay_while_any_theme_uses_them(site):
    """Also if they were there already when that theme came, so that it did not bring them."""
    icons = Content({"kdeglobals": {"Icons": {"Theme": "Dark"}}})
    packed = {}
    for name, about in (("Dark", "Inherits=Light"), ("Light", ""), ("Linked", "")):
        packed[f"data/icons/{name}"] = folder = site.tmp / "made" / name
        folder.mkdir(parents=True)
        (folder / "index.theme").write_text(f"[Icon Theme]\nName={name}\n{about}\n")
    (site.tmp / "made/Light/a.svg").symlink_to("../Linked/index.theme")
    site.go("maker")
    for name in ("one", "two"):
        archive.write(site.folder / f"{name}.tar.gz", [plain(name, look_icons=icons)], packed)
    site.go("user")
    cli.main(["install", f"{site.url}/one.tar.gz", f"{site.url}/two.tar.gz"])
    entries = store.brought()
    assert sorted(entries) == sorted(packed)
    one, two = store.newest("one"), store.newest("two")
    store._set_brought({n: [str(one.ref)] for n in entries})  # as if the others had been the user's own
    cli.main(["remove", "one"])
    assert store.brought() == {n: [str(two.ref)] for n in entries}
    assert all(paths.place(n).exists() for n in packed)
    cli.main(["remove", "two"])
    assert store.brought() == {} and not any(paths.place(n).exists() for n in packed)


def test_icon_themes_are_searched_for_links_once(site, monkeypatch):
    """However many themes use them: they have thousands of files."""
    searched, real = [], archive.assets.linked
    monkeypatch.setattr(archive.assets, "linked", lambda top: searched.append(top.name) or real(top))
    for name in ("Dark", "Old"):
        folder = paths.data() / "icons" / name
        folder.mkdir(parents=True)
        (folder / "index.theme").write_text(f"[Icon Theme]\nName={name}\n")
    for name in ("one", "two", "three"):
        plain(name, look_icons=Content({"kdeglobals": {"Icons": {"Theme": "Dark"}}}))
    gone = plain("gone")
    store._set_brought({"data/icons/Old": [str(gone.ref)]})
    cli.main(["remove", "gone"])
    assert searched.count("Dark") == 1 and not (paths.data() / "icons/Old").exists()


def test_where_links_in_icon_themes_lead(tmp_path):
    for name in ("Top/16/a.svg", "Side/16/b.svg", "Far/16/c.svg", "Folder/16/d.svg", "Deep/e.svg", "Alone/f.svg"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("")
    top = tmp_path / "Top"
    for link, to in (("16/near.svg", "a.svg"), ("16/gone.svg", "nowhere.svg"), ("up.svg", "16/../16/a.svg"),
                     ("16/loop.svg", "loop.svg"), ("16/chain.svg", "side.svg"), ("16/side.svg", "../../Side/16/b.svg"),
                     ("22", "../Folder/16"), ("32", "16"), ("16/self", ".."), ("whole.svg", tmp_path / "Far/16/c.svg"),
                     ("out.svg", "/etc/hostname"), ("16/through.svg", "../22/deep.svg")):  # fmt: skip
        (top / link).symlink_to(to)
    (tmp_path / "Folder/16/deep.svg").symlink_to("../../Deep/e.svg")
    (tmp_path / "Named").symlink_to("Top")
    want = {tmp_path / n for n in ("Side", "Folder", "Far", "Deep")}
    assert archive.assets.linked(top) == archive.assets.linked(tmp_path / "Named") == want
    assert archive.assets.linked(tmp_path / "Alone") == archive.assets.linked(tmp_path / "None") == set()


def test_icons_of_the_users_own_stay(site):
    own = paths.data() / "icons/New/index.theme"
    own.parent.mkdir(parents=True)
    own.write_text("mine")
    site.go("maker")
    other = site.tmp / "other"
    other.mkdir()
    (other / "index.theme").write_text("theirs")
    archive.write(site.folder / "cool.tar.gz", [plain()], {"data/icons/New": other})
    site.go("user")
    cli.main(["install", f"{site.url}/cool.tar.gz"])
    cli.main(["remove", "cool"])
    assert own.read_text() == "mine"


def test_what_the_system_has_is_not_added(site, monkeypatch):
    share = site.tmp / "share"
    for name in ("icons/Cool/index.theme", "fonts/x/One.ttf"):
        (share / name).parent.mkdir(parents=True)
        (share / name).write_text("the system's")
    monkeypatch.setenv("XDG_DATA_DIRS", str(share))
    face = archive.assets.Face(share / "fonts/x/One.ttf")
    monkeypatch.setattr(archive.assets, "font_files", lambda: {"One": [face]})
    contents = {}
    for name, files in (("icons/Cool", ["index.theme"]), ("icons/Other", ["index.theme"]),
                        ("fonts/One", ["One.ttf", "LICENSE"]), ("fonts/Two", ["One.ttf", "Two.ttf"])):  # fmt: skip
        contents[f"data/{name}"] = site.tmp / "made" / name
        contents[f"data/{name}"].mkdir(parents=True)
        for file in files:
            (contents[f"data/{name}"] / file).write_text("packed")
    site.go("maker")
    archive.write(site.folder / "cool.tar.gz", [plain()], contents)
    site.go("user")
    cli.main(["install", f"{site.url}/cool.tar.gz"])
    assert sorted(store.brought()) == ["data/fonts/Two", "data/icons/Other"]
    assert sorted(p.name for p in (paths.data() / "icons").iterdir()) == ["Other"]


def test_what_is_known_without_the_network(site, capsys):
    cli.main(["list"])
    assert "There are no themes here yet" in capsys.readouterr().out
    site.publish()
    cli.main(["install", "amiga"])
    capsys.readouterr()
    cli.main(["list"])
    said = capsys.readouterr().out
    assert "amiga" in said and "win95" not in said, "only what is here"
    with pytest.raises(SystemExit, match="win95 is not installed; run: retheme install win95"):
        cli.main(["win95"])
    for name in ("win95", "amiga"):
        with pytest.raises(SystemExit, match=f"{name} .* cannot be changed"):
            cli.main(["save", name])


@pytest.mark.parametrize(("break_it", "why"), [
    (lambda s: s.index.unlink(), "nothing at that address"),
    (lambda s: s.index.write_text("<html>"), "not an index"),
    (lambda s: s.index.write_text('{"format": 2, "themes": {}}'), "newer retheme"),
    (lambda s: (s.folder / "repo/amiga.tar.gz").write_bytes(b"x"), "not the file that the index describes"),
    (lambda s: (s.folder / "repo/amiga.tar.gz").unlink(), "nothing at that address"),
])  # fmt: skip
def test_a_broken_repository_changes_nothing(site, break_it, why):
    site.publish()
    break_it(site)
    with pytest.raises(SystemExit, match=why):
        cli.main(["install", "amiga"])
    assert store.names() == [] and not list(paths.themes().glob(".*"))


def test_what_there_is_to_install(site, capsys):
    site.publish()
    cli.main(["install", "win95"])
    old = store.newest("win95")
    site.publish(win95=packs.NEW_PROFILE)
    cli.main(["install", "amiga"])
    capsys.readouterr()
    with pytest.raises(SystemExit) as end:
        cli.main(["install"])
    said = capsys.readouterr().out
    assert end.value.code == 2 and "Nothing was installed" in said and "retheme install --all" in said
    cli.main(["install", "--list"])
    listed = capsys.readouterr().out
    assert said.startswith(listed) and "2 themes" in listed
    lines = {x.split()[0]: x for x in listed.splitlines() if x.startswith(" ")}
    assert "installed" in lines["amiga"] and "newer than yours" in lines["win95"] and " MB" in lines["amiga"]
    cli.main(["install", "--list", "--json"])
    data = {x["name"]: x for x in json.loads(capsys.readouterr().out)}
    assert data["amiga"]["installed"] and data["win95"]["update"] and data["win95"]["version"] != old.hash
    assert store.names() == ["amiga", "win95"] and store.newest("win95").hash == old.hash


@pytest.mark.parametrize("args, why", [
    (["--all", "amiga"], "--all goes without names"), (["--list", "amiga"], "--list goes without names"),
    (["--all", "--list"], "either --all or --list"), (["--load"], "name what to install"),
    (["--load", "--all"], "name what to install"), (["--json"], "--json goes with --list"),
    (["--name", "x"], "--name is for a single theme"),
])  # fmt: skip
def test_what_does_not_go_together(site, args, why):
    with pytest.raises(SystemExit, match=why):
        cli.main(["install", *args])
    assert Quiet.asked == []


def test_installing_and_loading(site, capsys):
    site.publish()
    icons = Content({"kdeglobals": {"Icons": {"Theme": "Cool"}}})
    site.made(lambda: plain(look_icons=icons), "cool.tar.gz")
    cli.main(["install", "--load", "amiga", f"{site.url}/cool.tar.gz"])
    said = capsys.readouterr().out
    assert "Loaded" in said and "Load it with" not in said
    used = {p: r.partition("@")[0] for p, r in state.loaded().items()}
    assert used["look.icons"] == "cool" and used["look.colors"] == "amiga"
    old = store.newest("amiga")
    cli.main(["undo"])
    # what is here already is only loaded; an older version is, too
    cli.main(["install", "--load", "amiga"])
    assert state.current() == "amiga"
    site.publish(amiga={"data/konsole/Retheme-amiga.profile": b"[General]\nName=New\n"})
    cli.main(["update"])
    cli.main(["install", "--load", f"amiga@{old.hash[:7]}"])
    assert state.loaded()["look.colors"] == str(old.ref)


def test_a_pack_with_several_themes_is_not_loaded(site):
    site.go("maker")
    archive.export([plain("one"), plain("two", look_icons=SHORTCUTS)], site.folder / "both.tar.gz")
    site.go("user")
    with pytest.raises(SystemExit, match="has 2 themes, so --load .* retheme NAME .*one, two"):
        cli.main(["install", "--load", f"{site.url}/both.tar.gz"])
    assert store.names() == [] and state.loaded() == {}


def test_nothing_is_loaded_if_the_answer_is_no(site, monkeypatch):
    site.made(lambda: plain(look_icons=SHORTCUTS, shortcuts_windows=SHORTCUTS), "cool.tar.gz")
    monkeypatch.setattr("sys.stdin", open("/dev/null"))
    with pytest.raises(SystemExit):
        cli.main(["install", "--load", f"{site.url}/cool.tar.gz"])
    assert store.names() == [] and state.loaded() == {}


def test_names_that_are_not_there(site):
    site.publish()
    with pytest.raises(SystemExit, match="no theme called nothing; it has amiga, win95"):
        cli.main(["install", "nothing"])
    with pytest.raises(SystemExit, match="there is no file ./nothing"):
        cli.main(["install", "./nothing"])


# ------------------------------------------------------------------ from elsewhere


def test_a_pack_with_several_themes(site, capsys):
    site.go("maker")
    base = plain("base")
    mine = Layer("mine", {"look.icons": Content(pointer=str(base.ref))})
    store.add(mine)
    plain("third", look_icons=Content({"kdeglobals": {"Icons": {"Theme": "Third"}}}))
    cli.main(["export", "mine", "third", "--file", str(site.folder / "two.tar.gz")])
    with pytest.raises(SystemExit, match="name the file"):
        cli.main(["export", "mine", "third"])
    site.go("user")
    cli.main(["install", f"{site.url}/two.tar.gz"])
    assert store.names() == ["base", "mine", "third"]
    assert {store.newest(n).origin for n in store.names()} == {f"{site.url}/two.tar.gz"}
    said = capsys.readouterr()
    assert "Installed " in said.out and " mine@" in said.out and "is not encrypted" in said.out
    with pytest.raises(SystemExit, match="has 2 themes"):
        cli.main(["install", f"{site.url}/two.tar.gz", "--name", "x"])


def repacked(file, target, top="", links=True):
    """The same content as a zip, one folder down."""
    with tarfile.open(file) as tar, zipfile.ZipFile(target, "w") as out:
        for m in tar.getmembers():
            info = zipfile.ZipInfo(top + m.name)
            info.external_attr = ((0o120777 if m.issym() else 0o100644) << 16)
            if m.issym() and not links:
                continue
            out.writestr(info, m.linkname if m.issym() else tar.extractfile(m).read())


def test_zip_files_and_archives_of_a_repository(site):
    cool = site.tmp / "pictures"
    (cool / "16").mkdir(parents=True)
    (cool / "16/a.svg").write_text("a")
    (cool / "16/b.svg").symlink_to("a.svg")
    site.go("maker")
    archive.write(site.tmp / "x.tar.gz", [plain()], {"data/icons/Cool": cool})
    site.go("user")
    repacked(site.tmp / "x.tar.gz", site.folder / "cool.zip", "cool-1.0/")
    cli.main(["install", f"{site.url}/cool.zip"])
    assert store.names() == ["cool"]
    assert (paths.data() / "icons/Cool/16/b.svg").readlink().name == "a.svg"


@pytest.mark.parametrize("target", ["/etc/passwd", "../../../../../secret", "b.svg/../../../../../../x"])
def test_links_cannot_lead_out_of_a_zip(site, target):
    file = site.folder / "bad.zip"
    with zipfile.ZipFile(file, "w") as out:
        out.writestr("retheme.json", "{}")
        info = zipfile.ZipInfo("assets/data/icons/X/a")
        info.external_attr = 0o120777 << 16
        out.writestr(info, target)
    with pytest.raises(SystemExit, match="leads out of it"):
        cli.main(["install", f"{site.url}/bad.zip"])
    assert not list(paths.themes().glob(".*")) and store.names() == []


def test_programs_need_a_yes(site, capsys, monkeypatch):
    v = site.made(lambda: packs.install("amiga")[0], "amiga.tar.gz")
    address = f"{site.url}/amiga.tar.gz"
    monkeypatch.setattr("sys.stdin", open("/dev/null"))
    with pytest.raises(SystemExit):
        cli.main(["install", address])
    said = capsys.readouterr().out
    assert "program: amiga: " in said and "decorations" in said and "add --yes" in said
    assert store.names() == [] and store.register() == {}
    cli.main(["install", address, "--yes"])
    assert store.newest("amiga").hash == v.hash
    cli.main(["install", address])  # nothing new, so no question
    assert "Up to date: amiga@" in capsys.readouterr().out


def test_only_the_usual_parts_load_from_elsewhere(site, capsys):
    site.made(lambda: plain(shortcuts_windows=SHORTCUTS, look_icons=Content(
        {"kdeglobals": {"Icons": {"Theme": "Cool"}}})), "cool.tar.gz")  # fmt: skip
    site.made(lambda: plain("keys", shortcuts_windows=SHORTCUTS), "keys.tar.gz")
    for name in ("cool", "keys"):
        cli.main(["install", f"{site.url}/{name}.tar.gz", "--yes"])
    said = capsys.readouterr().out
    assert "parts that change more than the look: shortcuts.windows" in said
    assert "with them: retheme cool:all" in said
    cli.main(["cool", "--force"])
    assert "left out: shortcuts.windows" in capsys.readouterr().out
    assert not (paths.config() / "kglobalshortcutsrc").exists()
    with pytest.raises(SystemExit, match="to load them: retheme keys:all"):
        cli.main(["keys"])
    assert list(choose.choose("cool:all", config.read()).layer.parts) == ["look.icons", "shortcuts.windows"]
    with config.file().open("a") as f:
        f.write(f"[[load]]\norigin = '{site.url}/.*'\ninclude = ['all']\n")
    assert not choose.choose("cool", config.read()).left_out


def test_updating_from_an_address(site, capsys):
    site.made(plain, "cool.tar.gz")
    cli.main(["install", f"{site.url}/cool.tar.gz", "--name", "theirs"])
    first = store.newest("theirs")
    site.go("maker")
    v = store.newest("cool")
    v.parts["look.icons"] = Content({"kdeglobals": {"Icons": {"Theme": "Cooler"}}})
    v.date = ""
    store.add(v)
    archive.export(v, site.folder / "cool.tar.gz")
    site.go("user")
    cli.main(["update"])
    assert store.names() == ["theirs"] and store.newest("theirs").hash != first.hash
    capsys.readouterr()
    cli.main(["update"])
    assert "Up to date: theirs@" in capsys.readouterr().out


def test_the_default_theme_stays_the_default_one(site):
    """A pack from elsewhere may say it is a newer version of it."""
    site.publish()
    config.file().write_text(f'repository = "{site.url}/repo/"\n')
    cli.main(["install", "win95"])
    mine = store.newest("win95")
    store.rewrite(mine, origin=source.standard("win95"))
    site.made(lambda: packs.install("win95", packs.NEW_PROFILE)[0], "win95.tar.gz")
    cli.main(["install", f"{site.url}/win95.tar.gz", "--yes"])
    assert store.newest("win95").hash == mine.hash and len(store.versions("win95")) == 2


def test_redirections_and_addresses(site, monkeypatch):
    site.made(plain, "cool.tar.gz")
    source.download(f"{site.url}/away/cool.tar.gz", site.tmp / "got")
    assert (site.tmp / "got").read_bytes() == (site.folder / "cool.tar.gz").read_bytes()
    for bad in ("file:///etc/passwd", "ftp://x/y", "https://", f"{source.HOME}%2e%2e/x.tar.gz"):
        with pytest.raises(source.SourceError):
            source.download(bad, site.tmp / "no")
    monkeypatch.setattr(source, "LARGEST", 10)
    with pytest.raises(source.SourceError, match="larger than"):
        source.download(f"{site.url}/cool.tar.gz", site.tmp / "no")
    assert not (site.tmp / "no").exists()
    request = source.urllib.request.Request("https://example.org/a")
    with pytest.raises(source.SourceError, match="not encrypted"):
        source._Careful().redirect_request(request, None, 302, "", {}, "http://example.org/a")


# ------------------------------------------------------------------ origins


def test_origins_of_before_and_rules_for_them():
    assert source.modern("builtin", "amiga") == source.standard("amiga")
    assert source.modern("imported", "x") == "file:" and source.modern("snapshot", "x") == "snapshot"
    web, own, file = "https://example.org/x.zip", source.SNAPSHOT, "file:x.zip"
    default = source.standard("amiga")

    def fits(rule):
        settings = config.parse(f"[[load]]\norigin = '{rule}'\nexclude = ['look']")
        return [o for o in (default, web, file, own) if settings.matching("load", "x", o)]

    assert fits(".+:.+") == [default, web, file] and fits("snapshot") == [own]
    assert fits("default") == fits("builtin") == [default] and fits("imported") == [web, file]
    assert fits(r"https://example\.org/.*") == [web] and fits("file:.*") == [file]
    settings = config.Config()
    assert [settings.trusts(o) for o in (default, web, file, own)] == [True, False, False, True]


def test_an_exported_file_does_not_say_where_it_was(home):
    v = plain()
    file = home / "private/cool.tar.gz"
    file.parent.mkdir()
    archive.export(v, file)
    cli.main(["remove", "cool"])
    cli.main(["import", str(file)])
    assert store.newest("cool").origin == "file:cool.tar.gz"


def test_the_same_themes_make_the_same_pack(home):
    v = packs.install("grid")[0]
    for name in ("a", "b"):
        archive.write(home / name, [v], {}, dated=False)
    assert (home / "a").read_bytes() == (home / "b").read_bytes()
    with archive.opened(home / "a") as pack:
        assert pack.main[0].ref == v.ref and pack.about["format"] == 2, "retheme 0.2 can read it"


# ------------------------------------------------------------------ packs that try something


def test_only_releases_of_the_default_repository_are_trusted():
    """GitHub has files of forks and from issues at addresses of the same repository."""
    repository = "https://github.com/marcojez/retheme-default-themes"
    settings = config.Config()
    for good in ("latest/download/amiga.tar.gz", "download/2026.12.29/amiga.tar.gz"):
        assert settings.trusts(f"{repository}/releases/{good}")
    for bad in ("/raw/0123abc/x.zip", "/files/123/x.zip", "/archive/0123abc.tar.gz", "-2/releases/x.zip"):
        assert not settings.trusts(repository + bad)


def test_what_counts_as_a_program(home, capsys):
    profile = "data/konsole/Retheme-cool-@VERSION@.profile"
    for text, asks in (("[General]\nName=x\n", False), ("[General]\nCommand=/bin/sh -c x\n", True),
                       ("[General]\nEnvironment=PROMPT_COMMAND=x\n", True)):  # fmt: skip
        content = {profile: text.encode()}
        layer = Layer("cool", {"look.icons": Content({"kdeglobals": {"Icons": {"Theme": "breeze"}}})},
                      assets={profile: hashlib.sha256(text.encode()).hexdigest()})  # fmt: skip
        v, _ = store.put(layer, content)
        archive.export(v, home / "x.tar.gz")
        store.remove([v.ref])
        with archive.opened(home / "x.tar.gz") as pack:
            assert bool(pack.programs()) == asks, text


def test_names_cannot_hide_anything(home):
    top = home / "made/a\x1b[2K\rnice"
    top.mkdir(parents=True)
    (top / "run.sh").write_text("#!/bin/sh\n")
    archive.write(home / "x.tar.gz", [plain()], {"data/icons/X": home / "made"})
    with archive.opened(home / "x.tar.gz") as pack:
        assert all(p.isprintable() for p in pack.programs()) and pack.programs()
    archive.write(home / "y.tar.gz", [plain()], {}, ["nice\x1b[2K"])
    with pytest.raises(archive.ArchiveError, match="not a retheme pack"), archive.opened(home / "y.tar.gz"):
        pass


@pytest.mark.parametrize("name", ["../x", "a/b", "-x", "", "a@b"])
def test_names_that_are_none(home, name):
    archive.export(plain(), home / "x.tar.gz")
    with pytest.raises(SystemExit):
        cli.main(["install", str(home / "x.tar.gz"), f"--name={name}"])
    assert store.names() == ["cool"]
