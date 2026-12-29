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


@pytest.fixture
def quick_wallpapers(monkeypatch):
    """Tiny stand-ins: drawing the real ones takes seconds."""
    from retheme import install
    from retheme.build import wallpaper

    monkeypatch.setattr(install, "JOBS", 1)  # other processes would not know of this
    monkeypatch.setattr(wallpaper, "build", lambda t: {"metadata.json": b"{}\n"})


@pytest.fixture
def complete(monkeypatch):
    """Act as if everything a theme needs was installed."""
    from retheme import store

    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
