#!/bin/bash
# Run a script inside a private Plasma session, off-screen: its own home, D-Bus and Wayland
# display, so the real desktop is never touched.
#
#   tools/nested.sh WORKDIR SCRIPT [ARGS...]
#
# The user's home is mounted read-only for it. NESTED_LINK=1 links the user's themes, icons and
# fonts into the private home; NESTED_SHORTCUTS=1 has KWin handle global shortcuts.
# NESTED_SIZE=1920x1200 changes the size of the screen, NESTED_SCREENS=2 their number.
# In the script: $HOME is WORKDIR/home; `shot NAME` saves WORKDIR/NAME.png; `retheme` runs
# this checkout; `ready SERVICE` waits for a D-Bus name; `settle` waits for things to redraw.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(realpath "$1"); script=$(realpath "$2"); shift 2
home=$work/home; run=$work/run
mkdir -p "$home/.local/share/fonts" "$home/.config" "$run"; chmod 700 "$run"
# the user's own Iosevka and icons, which some themes expect on the system
if [ -n "${NESTED_LINK:-}" ]; then
  rmdir "$home/.local/share/fonts" 2>/dev/null || true
  for d in fonts icons aurorae kwin plasma color-schemes konsole wallpapers; do
    [ -e "$home/.local/share/$d" ] || ln -s "$HOME/.local/share/$d" "$home/.local/share/$d"
  done
fi
[ -L "$home/.local/share/fonts" ] || [ -e "$home/.local/share/fonts/system-i" ] || ln -s "$HOME/.local/share/fonts/i" "$home/.local/share/fonts/system-i"
[ -e "$home/.local/share/icons" ] || mkdir -p "$home/.local/share/icons"
size=${NESTED_SIZE:-1366x800}
mkdir -p "$home/.config/fontconfig"
# System Settings' font smoothing, which applies to every font
[ ! -e "$HOME/.config/fontconfig/fonts.conf" ] || cp "$HOME/.config/fontconfig/fonts.conf" "$home/.config/fontconfig/"
[ -e "$home/.local/share/icons/We10X" ] || ln -s "$HOME/.local/share/icons/We10X" "$home/.local/share/icons/We10X"
cat > "$work/session.sh" <<S
#!/bin/bash
exec > "$work/session.log" 2>&1
repo="$repo"
retheme() { PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$repo/src" python3 -m retheme "\$@"; }
ready() { local i; for i in \$(seq 100); do busctl --user status "\$1" >/dev/null 2>&1 && return; sleep .1; done; echo "no \$1"; }
settle() { sleep "\${1:-1.5}"; }
shot() { local i; spectacle -b -n -f -o "$work/\$1.png" >/dev/null 2>&1; for i in \$(seq 50); do [ -s "$work/\$1.png" ] && return; sleep .1; done; echo "no screenshot \$1"; }
kbuildsycoca6 >/dev/null 2>&1
plasmashell --no-respawn >"$work/plasmashell.log" 2>&1 &
ready org.kde.plasmashell; settle 3
. "$script"
S
chmod +x "$work/session.sh"
cd "$home"
[ -n "${NESTED_SHORTCUTS:-}" ] && keys= || keys=--no-global-shortcuts
# only the graphics chip the computer started with: waking up a laptop's second one from here
# has hung its driver (nouveau) until the next restart
gpu=(--tmpfs /dev/dri)
for d in /sys/class/drm/card[0-9] /sys/class/drm/renderD*; do
  if [ "$(cat "$d/device/boot_vga" 2>/dev/null)" = 1 ]; then
    gpu+=(--dev-bind "/dev/dri/${d##*/}" "/dev/dri/${d##*/}")
  else
    gpu+=(--tmpfs "$(realpath "$d/device")")
  fi
done
# sound and the system's services can wake it up as well; without them, obex restarts forever
gpu+=(--tmpfs /dev/snd --tmpfs /run/dbus)
obex=/usr/share/dbus-1/services/org.bluez.obex.service
[ ! -e "$obex" ] || gpu+=(--ro-bind /dev/null "$obex")
exec bwrap --dev-bind / / "${gpu[@]}" --ro-bind "$HOME" "$HOME" --bind "$work" "$work" --die-with-parent \
  timeout "${NESTED_TIMEOUT:-55}" env -i HOME="$home" USER="$USER" PATH=/usr/bin:/bin LANG="${NESTED_LANG:-en_US.UTF-8}" \
  XDG_RUNTIME_DIR="$run" XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 \
  XDG_CONFIG_DIRS="$home/.config/kdedefaults:/etc/xdg" XDG_DATA_DIRS=/usr/share XDG_SESSION_TYPE=wayland \
  QT_QPA_PLATFORM=wayland KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 ARGS="$*" \
  dbus-run-session -- kwin_wayland --virtual --width "${size%x*}" --height "${size#*x}" --output-count "${NESTED_SCREENS:-1}" --no-lockscreen \
  $keys --exit-with-session "$work/session.sh" >"$work/kwin.log" 2>&1
