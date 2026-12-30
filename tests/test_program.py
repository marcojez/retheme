"""Updating retheme itself: what pipx is asked to do, without pipx and without the network."""

import json
import subprocess
import sys
from importlib import metadata

import pytest

from retheme import __version__, cli, program, source

NEXT = "99.0.0"


@pytest.fixture
def pipx(tmp_path, monkeypatch):
    """As installed by pipx from the newest release. Returns what was run."""
    kept = {"main_package": {"package_or_url": program.LATEST}}
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv/pipx_metadata.json").write_text(json.dumps(kept))
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    monkeypatch.setattr(metadata, "distribution", lambda _: Dist({"url": program.LATEST, "archive_info": {}}))
    monkeypatch.setattr(program.shutil, "which", lambda _: "/usr/bin/pipx")
    monkeypatch.setattr(program, "newest", lambda: NEXT)
    ran = Ran(monkeypatch)
    monkeypatch.setattr(program.subprocess, "run", ran)
    return ran


class Dist:
    def __init__(self, url):
        self.url = url

    def read_text(self, _):
        return json.dumps(self.url)


class Ran(list):
    code, version, themes = 0, NEXT, 0

    def __init__(self, monkeypatch):
        super().__init__()

    def __call__(self, args, **_):
        self.append([a for a in args if a not in (sys.executable, "-P", "-m")])
        if args[0] == "pipx":
            return subprocess.CompletedProcess(args, self.code, "", "no luck")
        out = f"{self.version}\n" if "--version" in args else ""
        return subprocess.CompletedProcess(args, self.themes if "update" in args else 0, out, "")


def test_the_new_version_updates_the_themes(pipx, capsys, monkeypatch):
    monkeypatch.setattr(cli, "_update_themes", lambda args: pytest.fail("the old one did it"))
    with pytest.raises(SystemExit) as end:
        cli.main(["update", "--yes"])
    assert end.value.code == 0
    assert pipx == [["pipx", "upgrade", "venv"], ["retheme", "--version"],
                    ["retheme", "update", "--themes", "--yes"]]  # fmt: skip
    assert f"retheme {__version__} is now {NEXT}" in capsys.readouterr().out


def test_only_one_of_both(pipx, capsys, monkeypatch):
    done = []
    monkeypatch.setattr(cli, "_update_themes", lambda args: done.append(args.names))
    cli.main(["update", "--app"])
    assert [r[0] for r in pipx] == ["pipx", "retheme"] and done == []
    pipx.clear()
    cli.main(["update", "--themes"]), cli.main(["update", "amiga"])
    assert pipx == [] and done == [[], ["amiga"]]
    for args, why in ((["--app", "--themes"], "one or the other"), (["--app", "amiga"], "without names")):
        with pytest.raises(SystemExit, match=why):
            cli.main(["update", *args])


@pytest.mark.parametrize("change, why", [
    (dict(code=1), "pipx could not update retheme to 99.0.0: no luck"),
    (dict(version=__version__), "pipx could not update"),
])  # fmt: skip
def test_the_themes_are_updated_even_if_that_fails(pipx, capsys, monkeypatch, change, why):
    done = []
    monkeypatch.setattr(cli, "_update_themes", lambda args: done.append(1))
    vars(pipx).update(change)
    with pytest.raises(SystemExit) as end:
        cli.main(["update"])
    assert end.value.code == 1 and done == [1] and why in capsys.readouterr().err


def test_other_ways_of_installing(pipx, tmp_path, monkeypatch):
    def refuses(why):
        pipx.clear()
        with pytest.raises(program.ProgramError, match=why):
            program.update()
        assert pipx == [], "nothing was run"

    folder = Dist({"url": "file:///home/x/my%20src/retheme", "dir_info": {"editable": True}})
    monkeypatch.setattr(metadata, "distribution", lambda _: folder)
    refuses("runs from /home/x/my src/retheme: update it there")
    monkeypatch.setattr(metadata, "distribution", lambda _: Dist({}))
    file = tmp_path / "venv/pipx_metadata.json"
    file.write_text(file.read_text().replace("latest/download", "download/v0.3.0"))
    refuses("pipx install --force https://.*/latest/download/retheme.tar.gz")
    file.unlink()
    refuses("not installed in the usual way")
    monkeypatch.setattr(program, "newest", lambda: __version__)
    assert program.update() == __version__


def test_which_version_is_newer(monkeypatch):
    assert program.older("0.9.1", "0.10.0") and not program.older("0.10.0", "0.10.0")
    assert not program.older("1.0", "0.10.2")


def test_the_newest_version(monkeypatch):
    monkeypatch.undo()  # the real function, but not the network
    to = f"{program.RELEASES}tag/v1.2.3"
    monkeypatch.setattr(source, "leads_to", lambda address: to if address.endswith("/latest") else "")
    assert program.newest() == "1.2.3"
    monkeypatch.setattr(source, "leads_to", lambda address: address)
    with pytest.raises(program.ProgramError, match="does not say"):
        program.newest()
