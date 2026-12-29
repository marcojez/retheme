from pathlib import Path

from retheme import __version__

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
