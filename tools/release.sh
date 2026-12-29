#!/usr/bin/env bash
# Publish this commit as a release on GitHub, under the version in src/retheme/__init__.py.
#
#   tools/release.sh              check, and leave what would be published in dist/
#   tools/release.sh --publish    publish it
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1-}" in "" | --publish) ;; *) sed -n '2,5s/^# \?//p' "$0" >&2; exit 2 ;; esac

repo=marcojez/retheme
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' src/retheme/__init__.py)
tag=v$version
commit=$(git rev-parse HEAD)

# The README's install command relies on this file name.
mkdir -p dist
git archive --format=tar.gz --prefix="retheme-$version/" -o dist/retheme.tar.gz "$commit"
awk -v heading="## $version" '/^## /{on = $0 == heading; next} on' CHANGELOG.md \
  | sed -e '/./,$!d' > dist/notes.md

problems=()
git fetch -q origin main
[ -z "$(git status --porcelain)" ] || problems+=("there are changes that are not committed")
[ "$commit" = "$(git rev-parse origin/main)" ] || problems+=("this is not GitHub's main")
[ -s dist/notes.md ] || problems+=("CHANGELOG.md has nothing under \"## $version\"")
! grep -q '^## Next' CHANGELOG.md || problems+=("CHANGELOG.md still has a \"## Next\"")
! grep -q '"next"' src/retheme/data/versions.json \
  || problems+=("the themes' versions are still recorded as \"next\": tools/record_versions.py --release")
[ -z "$(git ls-remote origin "refs/tags/$tag")" ] || problems+=("$tag is already on GitHub")
tests=$(gh run list -R "$repo" --workflow tests.yml --branch main --commit "$commit" --limit 1 \
  --json conclusion --jq '.[0].conclusion // ""' || true)
[ "$tests" = success ] || problems+=("GitHub's tests have not passed for this commit")

echo "retheme $version, commit ${commit:0:7}, dist/retheme.tar.gz ($(du -h dist/retheme.tar.gz | cut -f1))"
echo
cat dist/notes.md
echo
if [ ${#problems[@]} -gt 0 ]; then
  printf 'Not ready: %s\n' "${problems[@]}" >&2
  exit 1
fi
if [ "${1-}" != --publish ]; then
  echo "Ready: tools/release.sh --publish"
  exit
fi
gh release create "$tag" dist/retheme.tar.gz -R "$repo" --target "$commit" \
  --title "retheme $version" --notes-file dist/notes.md
