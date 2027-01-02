<h1 align="center">retheme</h1>

<p align="center">
  <b>One command and your KDE Plasma desktop is back in 1985. One more and it's as if nothing happened.</b>
</p>

<p align="center">
  <img alt="KDE Plasma 6.6 or newer" src="https://img.shields.io/badge/KDE%20Plasma-6.6%2B-1d99f3?logo=kde&logoColor=white">
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white">
  <img alt="The number of themes" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcojez%2Fretheme-default-themes%2Fmain%2Fsrc%2Fdefault_themes%2Fdata%2Fthemes.json&query=%24.length&label=themes&color=ff9900">
  <a href="#licence-and-sharing"><img alt="Code licence: MIT" src="https://img.shields.io/badge/code-MIT-2ea44f"></a>
  <img alt="Fully vibe-coded" src="https://img.shields.io/badge/vibe--coded-100%25-c678dd">
</p>

<p align="center">
  <a href="https://github.com/marcojez/retheme-default-themes#readme"><img alt="One desktop cut into eight slices, each in a different theme" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/docs/images/banner.png"></a>
</p>

<p align="center">
  <a href="#isnt-that-what-global-themes-do">Compared to Global Themes</a> ·
  <a href="#install">Install</a> ·
  <a href="#themes">Themes</a> ·
  <a href="#use">Use</a> ·
  <a href="#good-to-know">Good to know</a> ·
  <a href="#licence-and-sharing">Licence and sharing</a>
</p>

> [!IMPORTANT]
> **This is a fully vibe-coded tool, made for personal use.** An AI wrote it, from a human's wishes and
> complaints. It has tests and looks after your settings, but it comes as is, without any promises.
>
> **The themes are tributes, not replicas.** They borrow colours, lettering and mood from old
> systems and films. They don't try to reproduce exactly how those looked or felt.

## What it does

- 🎨 **Changes the whole desktop at once:** colours, widgets, title bars, icons, fonts, wallpaper and
  terminal, and panels to match: a taskbar with a Start button for `win95`, the menus along the top for
  `macintosh`. Kate and VS Code follow, too.
- ↩️ **Takes it back:** `retheme undo` returns to what you had, up to ten steps, and `retheme redo` goes forward again.
- 💾 **Saves your own:** your desktop becomes a theme like the others, and keeps its older versions.
- 🧩 **Mixes:** put themes on top of each other, or take just the icons from one. Small ones for that are
  [built in](#tweaks-and-panel-layouts): other panels, menus at the top, no title bars.
- 📦 **Shares:** pack themes into one file with all they need, and install such packs from the web.
- 📌 **Leaves what's yours alone:** the programs you pinned, your shortcuts and your window rules stay.

<p align="center">
  <img alt="Typing retheme macintosh, amiga and win95, and the desktop follows each time. Then macintosh with the wallpaper of winxp, a dock added by hand, and retheme save mine. After retheme lcars, retheme mine brings all of that back, and retheme undo returns to lcars" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/docs/images/switching.gif">
</p>

## Isn't that what Global Themes do?

Partly. Plasma's *System Settings > Global Theme* also switches the whole look, and since Plasma 6.6 it can save
yours. It is built in, needs no terminal, has many themes in the KDE Store and can switch between a light and a
dark one by itself. If that is all you need, you don't need retheme.

| | Global Themes | retheme |
|---|---|---|
| **Covers** | colours, widget style, title bars, icons, pointer, splash screen, panels | those, and fonts, title bar buttons, Kvantum, the terminal, Kate and VS Code; if you ask, also shortcuts, window rules and settings of programs |
| **Saving yours** | notes the names of the styles in use | keeps the settings, and refers to the exact version of the themes they came from |
| **Going back** | no undo; a new panel layout deletes your panels and their widgets | `retheme undo` brings everything back, panels included, up to ten times |
| **Applying a part** | the look, the layout, or both | any part, and several themes on top of each other |
| **Older versions** | no | yes |
| **On another computer** | the styles it names have to be there | `retheme export` packs everything but compiled programs |

They get along: most themes of retheme contain a Global Theme, and what you set in System Settings is saved by
`retheme save` like everything else.

## Themes

They live in a repository of their own, [retheme-default-themes](https://github.com/marcojez/retheme-default-themes), and
`retheme install --all` fetches them. You can also install [themes that others made](#themes-from-elsewhere).

<table>
  <tr>
    <td align="center" width="33%"><img alt="Starship console" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/lcars.png"><br><code>retheme lcars</code></td>
    <td align="center" width="33%"><img alt="Workbench 1.3-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/amiga.png"><br><code>retheme amiga</code></td>
    <td align="center" width="33%"><img alt="Windows XP-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/winxp.png"><br><code>retheme winxp</code></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="Grid" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/grid.png"><br><code>retheme grid</code></td>
    <td align="center" width="33%"><img alt="System 7-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/macintosh.png"><br><code>retheme macintosh</code></td>
    <td align="center" width="33%"><img alt="Commodore 64-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/c64.png"><br><code>retheme c64</code></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="ZX Spectrum-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/zx_spectrum.png"><br><code>retheme zx_spectrum</code></td>
    <td align="center" width="33%"><img alt="Norton Commander-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/norton.png"><br><code>retheme norton</code></td>
    <td align="center" width="33%"><img alt="CDE Savannah-inspired" src="https://raw.githubusercontent.com/marcojez/retheme-default-themes/main/src/default_themes/data/previews/cde_savannah.png"><br><code>retheme cde_savannah</code></td>
  </tr>
</table>

**[See all of them in the gallery →](https://github.com/marcojez/retheme-default-themes/blob/main/docs/gallery.md)**

<details>
<summary>All theme names</summary>

| Inspired by | Themes |
|---|---|
| Films and series | `grid` `digital_rain` `lcars` `mother` `magi` `wopr` `wopr_light` |
| Modern | `gruvbox` `gruvbox_light` `nord` `nord_light` `solarized` `solarized_light` `catppuccin` `catppuccin_latte` `epaper` `high_contrast` `high_contrast_light` |
| Synthwave | `synthwave` `synthwave_sunset` `synthwave_night` `synthwave_cga` `vaporwave` |
| Retro systems with a graphical desktop | Macintosh, Apple II, Amiga and Atari ST: `macintosh` `macos9` `apple2_mousedesk` `apple2_mousedesk_amber` `apple2_mousedesk_inv` `apple2_mousedesk_amber_inv` `amiga` `atari_st`<br>GEOS: `c64_geos` `apple2_geos` `pc_geos`<br>Windows, OS/2 and BeOS: `win31` `win95` `winxp` `winvista` `win7` `os2_warp` `beos`<br>Workstations: `xerox_star` `smalltalk` `nextstep` `riscos`<br>IRIX: `irix` `irix_lavender` `irix_teal` `irix_green` `irix_plum`<br>CDE: `cde_solaris` `cde_broica` `cde_savannah` `cde_desert` `cde_orchid` `cde_grass`<br>New computers of the old kind: `veranda` `veranda_dark` |
| Retro systems with text only | Home computers: `c64` `zx81` `zx_spectrum` `msx` `amstrad_cpc` `apple2` `apple2_amber`<br>DOS and its programs: `msdos` `ibm5151` `dosshell` `norton` `symantec` `turbo_pascal`<br>Terminals and television: `amber` `ibm3270` `teletext` `minitel` |

</details>

## Install

retheme has been tested on **Kubuntu, Fedora, Manjaro and EndeavourOS**, each in its latest version as of January 2027.

You need **Plasma 6.6** or newer, **Python 3.11** or newer, **pipx** and the **Kvantum** style for Qt 6. (Before
Plasma 6.6, most themes' title bars don't work.) To get pipx and Kvantum, run the line for your distribution:

```sh
sudo apt install pipx qt6-style-kvantum    # Kubuntu, and others based on Ubuntu or Debian
sudo dnf install pipx kvantum              # Fedora
sudo pacman -S python-pipx kvantum         # Manjaro, EndeavourOS, and others based on Arch
```

Elsewhere, look for packages with similar names. Then:

```sh
pipx install https://github.com/marcojez/retheme/releases/latest/download/retheme.tar.gz
retheme install --all          # downloads all themes (190 MB), but does not switch to any
```

For just one or two, name them: `retheme install c64 amiga`. Icons and fonts they need come along.
`retheme install --list` shows what there is, and `retheme install --load c64` switches to it at once.

If the terminal answers `retheme: command not found`, run `pipx ensurepath`, open a new terminal and
carry on with `retheme install --all`.

**Log out and back in once**, so that Plasma notices the new fonts. That's it:

```sh
retheme c64
```

**To update** the program and the themes ([what's new?](CHANGELOG.md)):

```sh
retheme update                 # says which themes to load again
```

`--app` or `--themes` updates only one of the two, and `retheme update c64` only that theme. Version 0.3 can't update
itself yet: run `pipx upgrade retheme` first.

## Use

### Try a few, then go back

```console
$ retheme save mine
Saved the desktop as mine@4b7d2f0: look, panels, menubar, desktop

$ retheme c64
Loaded Commodore 64-inspired (187 settings changed). Back: retheme undo

$ retheme undo
```

| Command | What it does |
|---|---|
| `retheme` | lists your themes by where they are from, then by category; `*` marks the one in use |
| `retheme NAME` | switches to it |
| `retheme undo` | goes back; works several times in a row |
| `retheme redo` | goes forward again after `undo`, until you load another theme |
| `retheme save NAME` | saves the desktop as it is now |
| `retheme NAME -n` | only shows what would change |
| `retheme help` | explains the rest |

### Mix and match

A theme is made of **parts**, and loading it changes only the parts it has. Name several themes and
they go on top of each other: for each part, the last one that has it wins.

```sh
retheme macintosh win95:icons     # System 7 with the icons of Windows 95
retheme win95 mine:panels         # a theme, but with your own panels
retheme amiga:-wallpaper,-fonts   # without its wallpaper and its fonts
```

You can stack as many as you like. Here, one part of another theme, a small theme with only your fonts and a
[tweak](#tweaks-and-panel-layouts) go on top of `nord`:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/layers-dark.svg">
    <img alt="retheme nord win95:icons myfonts topmenu, drawn as rows from top to bottom, below your desktop as it is now. Of each part you get the last one: the colours, title bars, wallpaper and panels of nord, the icons of win95, the fonts of myfonts and the menus of topmenu. The other parts of win95 are left out. Your shortcuts stay as they were, as none of the themes has any" src="docs/images/layers-light.svg">
  </picture>
</p>

Read it from top to bottom, in the order of the command: each theme covers the same parts of those before it, and
what none of them has stays as it is.

| Part | What's in it | `save` keeps it |
|---|---|---|
| `look` | colours, widgets, title bars, icons, fonts, wallpaper… | ✅ |
| `panels` | which panels, where, with which widgets | ✅ |
| `menubar` | menus at the top of the screen, or in each window | ✅ |
| `desktop` | widgets on the desktop, and where its icons are | ✅ |
| `launchers` | the programs you pinned to the taskbar and the menu | if you ask |
| `widgets` | your settings of panel widgets: the weather's place, time zones… | if you ask |
| `windows` | focus, virtual desktops, tiling, window rules | if you ask |
| `shortcuts` | global shortcuts | if you ask |
| `apps` | settings of Dolphin, Kate, Konsole, KRunner, the screen locker and others | if you ask |
| `extra` | files and folders you choose | if you ask |

Most of them have smaller parts inside, such as `look.fonts.titles`: `retheme help parts` draws the
whole tree. To ask for more or less when saving, name the parts:

```sh
retheme save backup:all           # everything
retheme save myfonts:look.fonts   # a small theme with only your fonts…
retheme win95 myfonts             # …to put on top of others
```

### Tweaks and panel layouts

Some small themes are built into retheme. There is nothing to install, they go on top of any theme, and by themselves
they change only what they are for: `retheme kdepanel` keeps the theme you have.

**Panel layouts** give a theme other panels:

<table>
  <tr>
    <td align="center" width="33%"><img alt="The black and white desktop of macintosh with a bar at the bottom: menu, pinned programs, two open windows with their titles, tray and clock" src="docs/images/classicpanel.png"><br><code>retheme macintosh classicpanel</code></td>
    <td align="center" width="33%"><img alt="The desktop of nord_light with KDE's floating bar at the bottom, in which programs are icons only" src="docs/images/kdepanel.png"><br><code>retheme nord_light kdepanel</code></td>
    <td align="center" width="33%"><img alt="The desktop of gruvbox with the menus of the terminal in a bar at the top, and a short dock with icons in the middle of the lower edge" src="docs/images/dockpanel.png"><br><code>retheme gruvbox dockpanel</code></td>
  </tr>
</table>

| Panel layout | What you get | Goes along with it |
|---|---|---|
| `classicpanel` | a bar at the bottom: menu, desktops, windows with their titles, tray and clock | `windowmenu` `title` |
| `kdepanel` | KDE's own panel, as it comes with Plasma 6.7: floating, with programs as icons | `windowmenu` `title` |
| `dockpanel` | a bar at the top with the program's name and menus, tray and clock, and a dock that makes way for windows | `topmenu` `notitle` |

The programs you pinned move to the new panel. What goes along is only a suggestion: a tweak after it wins, as in
`retheme gruvbox dockpanel title`, and so does one that you always have on top.

**Tweaks** change one thing each. Here, the upper half is without the tweak and the lower half with it:

<table>
  <tr>
    <td align="center" width="33%"><img alt="Above, a terminal with its menus below the title bar. Below, they are at the top of the screen" src="docs/images/topmenu.png"><br><code>retheme nord_light topmenu</code></td>
    <td align="center" width="33%"><img alt="Above, a maximized window with a title bar and buttons. Below, it starts with its tool bar" src="docs/images/notitle.png"><br><code>retheme nord_light notitle</code></td>
    <td align="center" width="33%"><img alt="Above, a window with its buttons on the right. Below, they are on the left" src="docs/images/leftbuttons.png"><br><code>retheme nord_light leftbuttons</code></td>
  </tr>
</table>

| Tweak | Its opposite | What it changes |
|---|---|---|
| `topmenu` | `windowmenu` | programs' menus are at the top of the screen, or in their windows |
| `notitle` | `title` | maximized windows have no title bar, or have one |
| `leftbuttons` | `rightbuttons` | close, minimize and maximize are on the left, or on the right |

They add up: `retheme win95 topmenu notitle`. To have a tweak or a panel layout with every theme, add it to `always`
([below](#make-it-yours)). If you saved a theme with one of these names, the name stays yours.

Without a title bar, a maximized window has no buttons either: `Meta+PgUp` makes it smaller again, and `Alt+F4` closes it.

### Make it yours

`~/.config/retheme/config.toml` says what a plain `retheme NAME` or `retheme save NAME` does. It's there
after the first theme you install, with every setting explained. For example, to keep your own panels
with the default themes, and one of your themes and a tweak on top of everything:

```toml
always = ["myfonts", "notitle"]

[[load]]
origin = "default"
exclude = ["panels", "menubar"]
```

Themes also say how large icons are in Dolphin, in place of a size you chose there. That's a part, too:
`retheme gruvbox:-look.apps.dolphin` leaves your size alone, and so does an `exclude` for all themes. To have your
size on top of every theme, save it under a name for `always`: `retheme save mysize:look.apps.dolphin`.

### Older versions, and what needs what

Saving under the same name again makes a new version, and `retheme update` fetches new ones. The older ones
stay, and you can use any of them:

```sh
retheme versions mine             # lists them, with what changed in each
retheme mine@-1                   # the one before the newest
retheme mine@4b7d                 # a certain one, by the start of its name
retheme clean                     # deletes those that nothing needs, after asking
retheme clean --undo              # the steps of undo and redo, too, and what only they needed
```

A theme you save on top of another one refers to it instead of copying it. retheme therefore won't
remove what another theme or an undo step still needs, unless you insist with `--force`. To make your theme
independent, bake it:

```sh
retheme bake mine                 # a new version with its own copy of what it took from others
retheme bake mine:fonts           # only the fonts; the rest still refers to them
```

It looks the same as before. Icon themes and fonts from elsewhere are too big to copy into each theme: they are
shared, and stay as long as any theme uses them.

| Command | What it shows |
|---|---|
| `retheme status` | which part of your desktop came from which theme, and what you changed since |
| `retheme show NAME` | what is in a theme |
| `retheme deps NAME` | what it depends on; with `--reverse`, what depends on it |
| `retheme diff NAME [NAME]` | how two themes differ, or a theme and your desktop |
| `retheme check` | all problems, and what to do about them |

### Take it with you

```sh
retheme export mine               # writes mine.retheme
retheme export mine:look          # only the look
retheme export mine --slim        # without what comes from your system's packages
retheme import mine.retheme       # on the other computer
retheme mine
```

The file has everything `mine` uses: the themes it builds on, icons, fonts, pointers, wallpapers, splash screen,
panel widgets and so on, whether they are from KDE's *Get New…*, from your system's packages or your own. Importing
adds what isn't there yet.

**This works between distributions.** Only compiled programs can't come along, such as the Kvantum style: `export`
names them, and `import` says if one is missing. Everything else is packed, except what is part of Plasma itself.

### Themes from elsewhere

`install` and `import` are the same command. Both take names, files and addresses:

```sh
retheme install https://example.org/cool_themes.zip
```

To publish your own, put one or more into a pack, and that on any web server or GitHub release:

```sh
retheme export mine other --file cool_themes.tar.gz
```

- **Themes from elsewhere load only `look`, `panels`, `menubar` and `desktop`** by themselves. What else is
  in them, such as shortcuts, needs `retheme cool:all` or a rule for their `origin` in the configuration.
- **Themes you installed can't be changed.** Save your version under a name of your own; it refers to
  theirs.
- `retheme update` looks at the same address again. [How packs work](docs/packs.md)

> [!WARNING]
> Only install files from people you trust: themes and panel widgets can contain programs. retheme lists
> those and asks first. Before you share one of yours, remember that `widgets`, `launchers`, `apps` and
> `extra` hold personal settings. They are only in it if you asked for them when saving.

## Good to know

<details>
<summary>Things that may surprise you</summary>

- **Themes bring their own panels**, on the first screen; those on other screens go. Your pinned programs
  move to the new taskbar, and `retheme undo` puts your panels back. To keep yours for good, see
  [Make it yours](#make-it-yours); for other ones, see [panel layouts](#tweaks-and-panel-layouts).
- **Panels vanish for a moment** when they or the fonts change, because Plasma's shell restarts. Your
  windows stay. If only fonts change, `--keep-shell` avoids it, but the panels' text keeps the old font
  until you log in again.
- **Menus at the top of the screen** (`macintosh`, `amiga`, `atari_st` and the DOS themes) need programs
  that support it. KDE's do, but those already open keep their menus in the window until they are opened
  again. Others always keep them there.
- **System Settings shows the themes too**, but use `retheme` to switch: a Global Theme can't set
  fonts, the widget theme, the terminal's colours or the wallpaper.
- **Some windows need reopening.** Most follow at once, but bits of text can keep the old font, as do
  Kate's documents and open terminals, which do get the new colours.
- **Konsole has one profile for all themes**, called *Retheme*. It is rewritten with each theme, so make changes in
  a profile of your own. Konsole windows that were open before you loaded your first theme don't know it, and keep
  their look until you open them again.
- **VS Code** gets its colours and font through your `settings.json`, where only those entries change.
  Its built-in *Visual Studio* themes carry them, so choosing another theme there still works. VSCodium
  is included.
- **GTK applications only get the colours**, and browsers follow little of it.
- **On `macintosh`, `amiga` and `atari_st`, GTK applications with a title bar of their own show no
  window buttons.** KDE cannot make pictures of these themes' buttons for them. They still work if
  you click where they should be.
- **Some of `windows` and `apps`** only shows after logging in again.
- **On `macintosh`, `atari_st`, `amiga` and `beos`** windows close on the left, as they did.

</details>

<details>
<summary>Where it keeps things, and how to remove it</summary>

| What | Where |
|---|---|
| All themes, with their versions | `~/.local/share/retheme` |
| The configuration | `~/.config/retheme/config.toml` |
| Steps of undo and redo (the last 10) | `~/.local/state/retheme` |
| Copies for KDE of the themes' files | the usual KDE folders, named `Retheme-*` or `org.retheme.*` |
| Icons and fonts that came with themes | `~/.local/share/icons` and `fonts`; they go when no theme uses them any more |
| Menu entries of snaps, with the theme's icon | `~/.local/share/applications`; they go with the theme's icons. Each says in its first line that it is from retheme |

Load a look of your own first, then:

```sh
retheme remove --default  # removes the default themes; those you saved stay
pipx uninstall retheme
```

</details>

<details>
<summary>Looking inside, or changing something</summary>

- [How it works](docs/design.md), [what a theme is](docs/layers.md) and [packs](docs/packs.md)
- [Changing or adding a default theme](https://github.com/marcojez/retheme-default-themes/blob/main/docs/themes.md)
- [How changes and releases are made](CONTRIBUTING.md)
- `git clone https://github.com/marcojez/retheme.git`, then `pipx install --editable .` in that folder,
  runs it straight from there.
- `pip install -e '.[dev]'` in a virtual environment, then `python3 -m pytest`, runs the tests. They
  never touch your desktop.

</details>

## Licence and sharing

**The program is [MIT](LICENSE):** use, change, share or sell it, as long as you keep the licence notice.

**The themes have licences of their own.** The default ones are MIT too, but the fonts and icons in them
belong to their authors; [the list](https://github.com/marcojez/retheme-default-themes#licences-and-sharing) says what you
may do with each. One font may not be sold or changed.

**Sharing a file made with `retheme export`?** It can contain icons, fonts and pictures from your own
computer, and their licences apply. Those of your system's packages are packed as well, and `export` names what has
none.

**Not affiliated.** This project has no connection with, or endorsement from, the companies, films or
series that inspired the themes. Their names are trademarks of their owners and are only used to say
what a theme is a nod to.
