# retheme

Python tool that switches, saves and restores KDE Plasma looks. Its default themes are in another
repository, retheme-default-themes (usually next to this folder). Start with README.md, docs/layers.md
(what a theme is, and the rules), docs/packs.md (how themes are installed) and docs/design.md (how the
code does it); docs/plan.md says what is next.

- Branches, versions and releases: CONTRIBUTING.md. Merge, push or release only when asked.
- Tests: `python3 -m pytest` (a minute). They run in a temporary home without a session bus, with
  a few packed themes from `tests/packs`; no network.
- **Never try a look on the real desktop.** Live checks go through `tools/nested.sh`, which
  has its own home, D-Bus and display, and mounts the real home read-only. Look at its
  screenshots; several can run at once.
- Installed with `--editable`, `retheme` runs from this folder: do larger changes in a git
  worktree.
- `docs/images`: the diagrams are drawn by `tools/diagram.py`, the screenshots taken by `tools/pictures.sh`. Change these, and run them.
- A new setting belongs in `parts.py` (which part it is in) and, for the default themes, in their
  `draw/package.py`.
- How a version is hashed must not change: saved themes and packs name versions by their hash.
- The default themes are published for everybody who has retheme 0.3 or newer, so the format of packs and
  `index.json` has to stay readable.
- Only files retheme wrote itself may be replaced or removed (`store.py`: `placed.json`, `brought.json`).
