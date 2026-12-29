# Working on retheme

Bug reports and ideas are welcome as [issues](https://github.com/marcojez/retheme/issues). For
changes, start with [how it works](docs/design.md); there are also notes on
[adding a theme](docs/themes.md) and on [the fonts](docs/fonts.md), whose licences differ.

## Branches

- **`main` always works.** Small fixes may go straight to it.
- Anything larger gets a short-lived branch, named `fix/…`, `theme/…` or `feature/…`, and a pull
  request to `main`. It is merged as one commit (*Squash and merge*), and the branch is deleted.
- `main` is never force-pushed.
- There is no `develop`: people install [releases](#releases), not `main`.

## Before merging

- `python3 -m pytest` passes. GitHub runs it too, on every pull request and on `main`.
- **If it changes how something looks, it was looked at**, in a session of its own and never on a
  real desktop: `tools/nested.sh`, or `tools/previews.sh NAME`, which also makes the preview
  picture. GitHub cannot do this.
- If it changes a built-in theme's files or settings, run `tools/record_versions.py` last. It notes
  the hash of each theme's new version; a test compares them.
- If users will notice it, it has a line in [CHANGELOG.md](CHANGELOG.md), under `## Next` at the top.

## Versions

The number is in `src/retheme/__init__.py` and nowhere else. It changes when there is a release, not
with every change.

| | When | Example |
|---|---|---|
| 0.1.**1** | only fixes and small touch-ups | a blurry button |
| 0.**2**.0 | a new theme or command, a new look for a theme, or anything that breaks something | taller title bars |
| **1**.0.0 | from here on, nothing below breaks without a new first number | |

These count as breaking:

- a saved desktop or an exported file no longer loads
- a command or option is renamed, removed or does something else
- a theme is renamed or removed

Until 1.0 they may happen in a 0.**x**.0, and the changelog says so first.

## Releases

When there is something worth telling users; there is no schedule.

1. On a branch: set the number in `src/retheme/__init__.py`, turn `## Next` in the changelog into it,
   and run `tools/record_versions.py --release`. Merge that.
2. On an up-to-date `main`:

   ```sh
   tools/release.sh              # checks, and shows what would be published
   tools/release.sh --publish    # makes the tag and the release on GitHub
   ```

The README's install command always fetches the newest release's `retheme.tar.gz`, so that name must
stay. A release that is out is not changed: mistakes are fixed in the next one.
