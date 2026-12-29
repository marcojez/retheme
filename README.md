<h1 align="center">retheme</h1>

<p align="center">
  <b>One command and your KDE Plasma desktop is back in 1985. One more and it's as if nothing happened.</b>
</p>

<p align="center">
  <img alt="KDE Plasma 6" src="https://img.shields.io/badge/KDE%20Plasma-6-1d99f3?logo=kde&logoColor=white">
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white">
  <img alt="29 themes" src="https://img.shields.io/badge/themes-29-ff9900">
  <a href="#licence-and-sharing"><img alt="Code licence: MIT" src="https://img.shields.io/badge/code-MIT-2ea44f"></a>
  <img alt="Fully vibe-coded" src="https://img.shields.io/badge/vibe--coded-100%25-c678dd">
</p>

<p align="center">
  <a href="docs/gallery.md"><img alt="One desktop cut into eight slices, each in a different theme" src="docs/images/banner.png"></a>
</p>

<p align="center">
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
- ↩️ **Takes it back:** `retheme undo` returns to what you had, up to ten steps.
- 💾 **Saves your own:** your desktop becomes a theme like the others, and keeps its older versions.
- 🧩 **Mixes:** put themes on top of each other, or take just the icons from one.
- 📦 **Packs it to go:** export a theme to one file, with all it needs, for another computer.
- 📌 **Leaves what's yours alone:** the programs you pinned, your shortcuts and your window rules stay.

<p align="center">
  <img alt="Typing retheme macintosh, amiga, c64, win95, lcars and grid, then undo; the desktop follows each time" src="docs/images/switching.gif">
</p>

## Themes

<table>
  <tr>
    <td align="center" width="33%"><img alt="Starship console" src="src/retheme/data/previews/lcars.png"><br><code>retheme lcars</code></td>
    <td align="center" width="33%"><img alt="Workbench 1.3-inspired" src="src/retheme/data/previews/amiga.png"><br><code>retheme amiga</code></td>
    <td align="center" width="33%"><img alt="Windows XP-inspired" src="src/retheme/data/previews/winxp.png"><br><code>retheme winxp</code></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="Grid" src="src/retheme/data/previews/grid.png"><br><code>retheme grid</code></td>
    <td align="center" width="33%"><img alt="System 7-inspired" src="src/retheme/data/previews/macintosh.png"><br><code>retheme macintosh</code></td>
    <td align="center" width="33%"><img alt="Commodore 64-inspired" src="src/retheme/data/previews/c64.png"><br><code>retheme c64</code></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="ZX Spectrum-inspired" src="src/retheme/data/previews/zx_spectrum.png"><br><code>retheme zx_spectrum</code></td>
    <td align="center" width="33%"><img alt="Norton Commander-inspired" src="src/retheme/data/previews/norton.png"><br><code>retheme norton</code></td>
    <td align="center" width="33%"><img alt="CDE Savannah-inspired" src="src/retheme/data/previews/cde_savannah.png"><br><code>retheme cde_savannah</code></td>
  </tr>
</table>

**[See all 29 in the gallery →](docs/gallery.md)**

<details>
<summary>All theme names</summary>

| Inspired by | Themes |
|---|---|
| Films and series | `grid` `digital_rain` `lcars` |
| Home computers | `amiga` `apple2` `apple2_amber` `atari_st` `c64` `macintosh` `zx81` `zx_spectrum` |
| Windows and BeOS | `win31` `win95` `winxp` `winvista` `win7` `beos` |
| DOS programs | `dosshell` `norton` `symantec` `turbo_pascal` |
| Terminals | `amber` `ibm3270` |
| Unix workstations (CDE) | `cde_solaris` `cde_broica` `cde_savannah` `cde_desert` `cde_orchid` `cde_grass` |

</details>

## Install

You need **Plasma 6**, **Python 3.11** or newer, **pipx** and the **Kvantum** style for Qt 6. On Debian,
Ubuntu and their relatives:

```sh
sudo apt install pipx qt6-style-kvantum
```

Elsewhere, look for a package called `kvantum`. Then:

```sh
pipx install https://github.com/marcojez/retheme/releases/latest/download/retheme.tar.gz
retheme install     # builds the themes, but does not switch to any
```

If the terminal answers `retheme: command not found`, run `pipx ensurepath`, open a new terminal and
carry on with `retheme install`.

**Log out and back in once**, so that Plasma notices the new fonts. That's it:

```sh
retheme c64
```

**To update**, fetch the latest version and build the themes again, then load yours once more.
[What's new?](CHANGELOG.md)

```sh
pipx upgrade retheme
retheme install
```

<details>
<summary><b>Some themes need an icon set or font that isn't included</b></summary>

If something is missing, retheme names it and changes nothing.

| For | You also need |
|---|---|
| `win31` `win95` `winxp` `winvista` `win7` | the [We10X](https://github.com/yeyushengfan258/We10X-icon-theme) icons, and the *KDE Classic* pointer (Debian, Ubuntu: `kde-style-oxygen-qt6`) |
| `grid` `digital_rain` `lcars` `winvista` `win7` | the *IosevkaTerm* font from [Nerd Fonts](https://www.nerdfonts.com/font-downloads) |
| `ibm3270` | the [IBM 3270](https://github.com/rbanffy/3270font) font (Debian, Ubuntu: `fonts-3270`) |
| `beos` `winxp` and all `cde_…` | the *DejaVu* fonts, which most systems have |

The other themes only need Plasma's own Breeze icons. In a hurry? `retheme win95 --force` switches
anyway, with whatever is there.

</details>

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
| `retheme` | lists all themes; `*` marks the one in use |
| `retheme NAME` | switches to it |
| `retheme undo` | goes back; works several times in a row |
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
retheme save topmenu:menubar      # a small theme with only the menus' place…
retheme win95 topmenu             # …to put on top of others
```

### Make it yours

`~/.config/retheme/config.toml` says what a plain `retheme NAME` or `retheme save NAME` does. It's there
after the first `retheme install`, with every setting explained. For example, to keep your own panels,
and one of your themes on top of everything:

```toml
always = ["myfonts"]

[[load]]
origin = "builtin"
exclude = ["panels", "menubar"]
```

### Older versions, and what needs what

Saving under the same name again makes a new version, and so does an update of retheme. The older ones
stay, and you can use any of them:

```sh
retheme versions mine             # lists them, with what changed in each
retheme mine@-1                   # the one before the newest
retheme mine@4b7d                 # a certain one, by the start of its name
retheme clean                     # deletes those that nothing needs, after asking
```

A theme you save on top of another one refers to it instead of copying it. retheme therefore won't
remove what another theme or an undo step still needs, unless you insist with `--force`.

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
retheme import mine.retheme       # on the other computer
retheme mine
```

The file includes the themes that `mine` builds on, and the icons, fonts and wallpaper it uses from your
home folder. What came with your system is only listed. Importing adds what isn't there yet.

> [!WARNING]
> Only import files from people you trust: themes and panel widgets can contain programs. Before
> you share one of yours, remember that `widgets`, `launchers`, `apps` and `extra` hold personal
> settings. They are only in it if you asked for them when saving.

## Good to know

<details>
<summary>Things that may surprise you</summary>

- **Themes bring their own panels**, on the first screen; those on other screens go. Your pinned programs
  move to the new taskbar, and `retheme undo` puts your panels back. To keep yours for good, see
  [Make it yours](#make-it-yours).
- **Panels vanish for a moment** when they or the fonts change, because Plasma's shell restarts. Your
  windows stay. If only fonts change, `--keep-shell` avoids it, but the panels' text keeps the old font
  until you log in again.
- **Menus at the top of the screen** (`macintosh`, `amiga`, `atari_st` and the DOS themes) need programs
  that support it. KDE's do, but those already open keep their menus in the window until they are opened
  again. Others always keep them there.
- **System Settings shows the themes too**, but use `retheme` to switch: a Global Theme can't set
  fonts, the widget theme, the terminal's colours or the wallpaper.
- **Some windows need reopening.** Most follow at once, but bits of text can keep the old font, as do
  Kate's documents. Konsole windows opened before a theme was installed keep their colours.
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
| Undo steps (the last 10) | `~/.local/state/retheme` |
| Copies for KDE of the themes' files | the usual KDE folders, named `Retheme-*` or `org.retheme.*` |

Load a look of your own first, then:

```sh
retheme remove --builtin  # removes retheme's own themes; those you saved stay
pipx uninstall retheme
```

</details>

<details>
<summary>Looking inside, or changing something</summary>

- [How it works](docs/design.md), [adding a theme](docs/themes.md) and [the fonts](docs/fonts.md)
- [How changes and releases are made](CONTRIBUTING.md)
- `git clone https://github.com/marcojez/retheme.git`, then `pipx install --editable .` in that folder,
  runs it straight from there.
- `pip install -e '.[dev]'` in a virtual environment, then `python3 -m pytest`, runs the tests. They
  never touch your desktop.
- The fonts are ready to use. To change one, edit and run `tools/build_fonts.py`; its sources are in
  [`tools/fonts`](tools/fonts/README.md).

</details>

## Licence and sharing

**The code, the themes and their wallpapers are [MIT](LICENSE):** use, change, share or sell them, as
long as you keep the licence notice. **The fonts belong to their authors** and keep their own
licences:

| Fonts | Licence | Share | Change | Sell |
|---|---|:---:|:---:|:---:|
| W95FA, Topaz, C64, ZX81, Antonio, VT323, Sans | [OFL 1.1](src/retheme/data/fonts/LICENSE-OFL-1.1.txt) | ✅ | ✅ under the same licence | only together with software |
| VGA | [CC BY-SA 4.0](src/retheme/data/fonts/LICENSE-CC-BY-SA-4.0.txt) | ✅ | ✅ under the same licence | ✅ |
| Atari, Go | BSD 3-clause ([1](src/retheme/data/fonts/LICENSE-Atarist.txt), [2](src/retheme/data/fonts/LICENSE-Go-fonts.txt)) | ✅ | ✅ | ✅ |
| Spectrum, Chicago | public domain ([1](src/retheme/data/fonts/LICENSE-Unlicense.txt), [2](src/retheme/data/fonts/LICENSE-ChicagoFLF.txt)) | ✅ | ✅ | ✅ |
| **PR Number 3** | [Kreative Free Use](src/retheme/data/fonts/LICENSE-Kreative-FreeUse.txt) | ✅ free of charge | ❌ | ❌ |

In practice:

- **Passing all of this on for free?** Go ahead. Just leave the licence and credit files where they are.
- **Taking a single font?** Take its licence and [credits](src/retheme/data/fonts/README.md) along.
- **Selling something made from this?** Take out `PRNumber3.ttf` first, from `src/retheme/data/fonts`
  and `tools/fonts`. The two Apple II themes and the ZX81 theme's terminal use it.
- **Sharing a file made with `retheme export`?** It can contain icons, fonts and pictures from your own
  computer, and their licences apply.

This is a summary; the licence texts are what counts.

**Not affiliated.** This project has no connection with, or endorsement from, the companies, films or
series that inspired the themes. Their names are trademarks of their owners and are only used to say
what a theme is a nod to.
