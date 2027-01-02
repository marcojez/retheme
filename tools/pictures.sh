#!/bin/bash
# Take the README's pictures of what is built into retheme (docs/images/NAME.png) in private nested sessions.
#
#   tools/pictures.sh [NAME...]       (PICTURE_JOBS sessions at a time, 3 unless set)
#
# The themes in them are the published ones, which are downloaded. The windows are those of the default themes'
# previews: this needs a checkout of retheme-default-themes next to this one, or where THEMES says.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
scene=$(cd "${THEMES:-$repo/../retheme-default-themes}" && pwd)/tools/scene.sh
out=$repo/docs/images
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

# what is in a picture: a theme, and what goes on top of it
declare -A LAYOUTS=([classicpanel]=macintosh [kdepanel]=nord_light [dockpanel]=gruvbox)
declare -A TWEAKS=([topmenu]=nord_light [notitle]=nord_light [leftbuttons]=nord_light)

cat "$scene" - > "$tmp/layout.sh" <<'S'
set -- $ARGS
pin
retheme "$1" "$2"
windows
# the terminal in front, as it has menus
kwin_do 'for (const w of workspace.windowList()) if (w.resourceClass.toString().includes("konsole")) workspace.activeWindow = w;'
shot with
S

# The same window without the tweak and with it. It is opened anew, as menus only move in new windows.
cat "$scene" - > "$tmp/tweak.sh" <<'S'
set -- $ARGS
pin
echo 'PS1="retheme:~$ "' > ~/.bashrc  # not the name of whoever takes the pictures
window() {
  SHELL=/bin/bash konsole --show-menubar >/dev/null 2>&1 & local id=$!
  ready org.kde.konsole-$id; settle 2
  if [ "$1" = notitle ]; then how='w.setMaximize(true, true)'; else how='w.frameGeometry = {x: 30, y: 44, width: 580, height: 300}'; fi
  kwin_do "for (const w of workspace.windowList()) if (w.resourceClass.toString().includes('konsole')) { $how; workspace.activeWindow = w; }"
  shot "$2"
  kill $id; settle 1
}
retheme "$1"; window "$2" without
retheme "$1" "$2"; window "$2" with
S

for script in layout tweak; do
  # shellcheck disable=SC2016
  printf '%s\n' 'kwin_do() { echo "$1" > ~/.do.js; kwin loadScript ss ~/.do.js "do$RANDOM"; kwin start; settle 1.5; }' |
    cat - "$tmp/$script.sh" > "$tmp/$script" && mv "$tmp/$script" "$tmp/$script.sh"
done

one() {
  local name=$1 kind=$2 theme=$3 work=$tmp/$1
  mkdir -p "$work/home"
  env HOME="$work/home" XDG_CONFIG_HOME= XDG_DATA_HOME= XDG_STATE_HOME= PYTHONPATH="$repo/src" \
    python3 -m retheme install "$theme" --yes >/dev/null || { echo "$name: $theme is not installed"; return 1; }
  NESTED_SIZE=1366x800 "$repo/tools/nested.sh" "$work" "$tmp/$kind.sh" "$theme $name" || true
  [ -s "$work/with.png" ] || { echo "$name: no picture"; tail -n 5 "$work/session.log" "$work/kwin.log"; return 1; }
  python3 - "$work" "$out/$name.png" "$name" <<'P'
import sys
from pathlib import Path
from PIL import Image
work, out, name = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
im = Image.open(work / "with.png").convert("RGB")
if (before := work / "without.png").exists():
    # the corner of the screen where there is something to see: first as it is without the tweak, then with it
    wide, high, gap = 640, 170, 12
    left = im.width - wide if name == "notitle" else 0
    both = Image.new("RGBA", (wide, 2 * high + gap))
    for y, file in ((0, before), (high + gap, work / "with.png")):
        both.paste(Image.open(file).convert("RGB").crop((left, 0, left + wide, high)), (0, y))
    im = both
im.quantize(256, dither=Image.Dither.NONE).save(out, optimize=True)
P
  echo "$name: done"
}
export -f one; export repo out tmp
[ $# -gt 0 ] || set -- "${!LAYOUTS[@]}" "${!TWEAKS[@]}"
for name in "$@"; do
  if [ -n "${LAYOUTS[$name]:-}" ]; then echo "$name layout ${LAYOUTS[$name]}"; else echo "$name tweak ${TWEAKS[$name]:?no picture of that}"; fi
done | xargs -P "${PICTURE_JOBS:-3}" -L1 bash -c 'one "$@"' -
