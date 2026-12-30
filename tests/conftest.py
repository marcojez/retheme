"""Every test runs in a home of its own, with no session bus to reach the real desktop."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    return tmp_path


@pytest.fixture(autouse=True)
def newest(monkeypatch):
    """No test asks GitHub which retheme is the newest."""
    from retheme import __version__, program

    monkeypatch.setattr(program, "newest", lambda: __version__)


@pytest.fixture(autouse=True)
def bare_system(monkeypatch):
    """What this computer has of Qt's plugins and packages does not matter."""
    from retheme import assets

    monkeypatch.setattr(assets, "plugins", list)
    monkeypatch.setattr(assets, "_OWNERS", ())


@pytest.fixture
def complete(monkeypatch):
    """Act as if everything a theme needs was installed."""
    from retheme import store

    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
