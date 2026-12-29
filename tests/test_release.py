import os
import subprocess
import sys
from pathlib import Path

from retheme import __version__, install
from retheme.theme import themes

ROOT = Path(__file__).parents[1]


def test_the_changelog_knows_this_version():
    headings = [line[3:] for line in (ROOT / "CHANGELOG.md").read_text().splitlines()
                if line.startswith("## ")]  # fmt: skip
    assert __version__ in headings[:2]  # only what comes next may be above it
    assert headings[0] in (__version__, "Next")


def test_the_install_command_fetches_what_a_release_has():
    url = "https://github.com/marcojez/retheme/releases/latest/download/retheme.tar.gz"
    assert url in (ROOT / "README.md").read_text()
    assert "dist/retheme.tar.gz" in (ROOT / "tools/release.sh").read_text()


def test_the_themes_are_recorded_as_they_are_built_now(home):
    """Otherwise run tools/record_versions.py (at the very end: each change makes a version)."""
    run = subprocess.run([sys.executable, ROOT / "tools/record_versions.py", "--show"],
                         capture_output=True, text=True, check=True, env=dict(os.environ))  # fmt: skip
    built = dict(line.split() for line in run.stdout.splitlines())
    record = install.record()
    assert set(built) == set(record) == set(themes())
    changed = [name for name, digest in built.items() if list(record[name])[-1] != digest]
    assert not changed
    assert all(release in ("next", *_releases()) for past in record.values() for release in past.values())


def _releases():
    lines = (ROOT / "CHANGELOG.md").read_text().splitlines()
    return [line[3:] for line in lines if line.startswith("## ")]
