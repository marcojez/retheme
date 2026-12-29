# Working on retheme

Bug reports and ideas are welcome as [issues](https://github.com/marcojez/retheme/issues). For
changes, start with [how it works](docs/design.md). The default themes are in
[another repository](https://github.com/marcojez/retheme-default-themes).

## Branches

- **`main` always works.** Small fixes may go straight to it.
- Anything larger gets a short-lived branch, named `fix/…` or `feature/…`, and a pull
  request to `main`. It is merged as one commit (*Squash and merge*), and the branch is deleted.
- `main` is never force-pushed.
- There is no `develop`: people install [releases](#releases), not `main`.

## Before merging

- `python3 -m pytest` passes. GitHub runs it too, on every pull request and on `main`.
- **If it changes how something looks, it was looked at**, in a session of its own and never on a
  real desktop: `tools/nested.sh`. GitHub cannot do this.
- If it changes how versions are stored or hashed, the default themes must keep their hashes:
  `tools/build.py --check` in their repository, with this one in `PYTHONPATH`.
- If users will notice it, it has a line in [CHANGELOG.md](CHANGELOG.md), under `## Next` at the top.

## Versions

The number is in `src/retheme/__init__.py` and nowhere else. It changes when there is a release, not
with every change.

| | When | Example |
|---|---|---|
| 0.1.**1** | only fixes and small touch-ups | a wrong message |
| 0.**2**.0 | a new command or part, or anything that breaks something | themes from the web |
| **1**.0.0 | from here on, nothing below breaks without a new first number | |

These count as breaking:

- a saved desktop or an exported file no longer loads
- a command or option is renamed, removed or does something else
- a pack or an `index.json` that worked can no longer be installed

Until 1.0 they may happen in a 0.**x**.0, and the changelog says so first.

## Releases

When there is something worth telling users; there is no schedule.

1. On a branch: set the number in `src/retheme/__init__.py`, and turn `## Next` in the changelog into
   it. Merge that.
2. On an up-to-date `main`:

   ```sh
   tools/release.sh              # checks, and shows what would be published
   tools/release.sh --publish    # makes the tag and the release on GitHub
   ```

The README's install command always fetches the newest release's `retheme.tar.gz`, so that name must
stay. A release that is out is not changed: mistakes are fixed in the next one.
