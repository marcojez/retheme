import shutil
import subprocess

import pytest

from retheme.kconfig import KFile, write_atomic

SAMPLE = """\
# a comment
[Colors:Header][Inactive]
BackgroundNormal=1,2,3

[DirSelect Dialog]
History Items[$e]=file:$HOME/src
Name[it]=Brezza
Name=Breeze

[General]
font=Noto Sans,10,-1
"""


def test_untouched_text_is_kept():
    assert KFile(SAMPLE).text() == SAMPLE


def test_get_ignores_options_but_not_languages():
    f = KFile(SAMPLE)
    assert f.get("DirSelect Dialog", "History Items") == "file:$HOME/src"
    assert f.get("DirSelect Dialog", "Name") == "Breeze"
    assert f.get("Colors:Header][Inactive", "BackgroundNormal") == "1,2,3"
    assert f.get("General", "missing") is None


def test_set_changes_one_line():
    f = KFile(SAMPLE)
    f.set("General", "font", "Go,11")
    assert f.text() == SAMPLE.replace("Noto Sans,10,-1", "Go,11")


def test_set_adds_keys_and_groups():
    f = KFile(SAMPLE)
    f.set("Colors:Header][Inactive", "New", "1")
    f.set("Icons", "Theme", "breeze")
    text = f.text()
    assert "BackgroundNormal=1,2,3\nNew=1\n\n[DirSelect" in text
    assert text.endswith("\n\n[Icons]\nTheme=breeze\n")


def test_set_replaces_a_key_with_other_options():
    f = KFile(SAMPLE)
    f.set("DirSelect Dialog", "History Items", "plain")
    assert "History Items=plain\n" in f.text()
    assert "[$e]" not in f.text()


def test_remove():
    f = KFile(SAMPLE)
    f.set("General", "font", None)
    f.drop_empty("General")
    assert "[General]" not in f.text()
    f.set("Nowhere", "key", None)
    assert "Nowhere" not in f.text()


def test_write_keeps_permissions_and_symlinks(tmp_path):
    real = tmp_path / "real"
    real.write_text("old")
    real.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(real)
    write_atomic(link, b"new")
    assert link.is_symlink()
    assert real.read_text() == "new"
    assert real.stat().st_mode & 0o777 == 0o600
    assert sorted(p.name for p in tmp_path.iterdir()) == ["link", "real"]


@pytest.mark.skipif(not shutil.which("kwriteconfig6"), reason="needs KDE's tools")
def test_agrees_with_kde(tmp_path):
    ours, theirs = tmp_path / "ours", tmp_path / "theirs"
    # without the translated name: KDE rewrites its language code
    sample = SAMPLE.replace("Name[it]=Brezza\n", "")
    for path in (ours, theirs):
        path.write_text(sample)
    f = KFile.read(ours)
    edits = (
        (("General",), "font", "Go,11"),
        (("Colors:Header", "Inactive"), "BackgroundNormal", "9,9,9"),
        (("Icons",), "Theme", "breeze"),
    )
    for groups, key, value in edits:
        f.set("][".join(groups), key, value)
        where = [a for g in groups for a in ("--group", g)]
        subprocess.run(["kwriteconfig6", "--file", str(theirs), *where, "--key", key, value],
                       check=True)  # fmt: skip
    f.write(ours)
    for groups, key, value in edits:
        where = [a for g in groups for a in ("--group", g)]
        for path in (ours, theirs):
            read = subprocess.run(["kreadconfig6", "--file", str(path), *where, "--key", key],
                                  capture_output=True, text=True, check=True)  # fmt: skip
            assert read.stdout.strip() == value
    a, b = KFile.read(ours), KFile.read(theirs)
    assert {g: a.items(g) for g in a.groups()} == {g: b.items(g) for g in b.groups()}
