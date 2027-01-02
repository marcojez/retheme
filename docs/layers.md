# Themes in layers

What a theme is, and the rules for loading, saving, versions and exchange. How the code does it is in
[design.md](design.md).

## In short

- There are only **themes**. Each says where it came from: `snapshot`, or the address or file it was
  [installed from](packs.md). A few are built into retheme: [tweaks](#tweaks), some of which are panel layouts.
- A theme is a table of **parts** (`look.icons`, `menubar`, …). Loading it leaves the parts it does not
  have as they are.
- Themes are **layered**: `retheme macintosh topmenu win95:look.icons`. For each part, the last
  theme that has it wins.
- Themes have **versions**, named by a hash. A version never changes; saving makes a new one.
- A part holds its own content, or **points to** that part in a version of another theme.

## Naming themes and parts

```
THEME[@VERSION][:PART,PART,…]
```

| | |
|---|---|
| `mydesk` | the newest version, with the parts the [configuration](#configuration) allows |
| `mydesk@9c41e07` | that version; any beginning that fits only one will do, from 4 characters |
| `mydesk@-1` | the version before the newest |
| `mydesk:look` | only `look`, with everything below it |
| `mydesk:look,-look.fonts` | the same without the fonts; what is excluded always wins |
| `mydesk:-panels` | everything but the panels |
| `mydesk:all` | everything, whatever the configuration says |

The end of a part's name is enough if only one part has it: `icons` is `look.icons`. `kate` could be
two parts, so retheme names both and stops. There are no brackets because shells treat them as
wildcards.

## Parts

Only the ends of the tree have content; the others are names for a group.

| Part | What it holds |
|---|---|
| `look.colors` | colour scheme, accent colour |
| `look.controls` | widget style, Kvantum |
| `look.titlebars.style`, `.buttons` | title bar theme and borders; which buttons, on which side |
| `look.titlebars.maximized` | whether maximized windows have a title bar, too |
| `look.panelstyle` | Plasma style |
| `look.icons` | also those of programs installed as snaps, if the theme has one for them |
| `look.pointer.theme`, `.size` | |
| `look.fonts.interface`, `.fixed`, `.titles` | |
| `look.wallpaper`, `look.splash`, `look.lockscreen` | |
| `look.switcher` | how Alt+Tab looks |
| `look.breeze`, `look.gtk`, `look.daynight` | options of Breeze; GTK programs; changing between light and dark |
| `look.apps.konsole`, `.kate`, `.vscode` | colours and fonts inside programs |
| `look.apps.dolphin` | how large icons are in Dolphin's views and its list of places |
| `menubar` | at the top of the screen, or in each window |
| `panels` | which panels, where, with which widgets: one part, as its entries refer to each other |
| `desktop` | the widgets on the desktop, its icons and mouse actions |
| `launchers.taskbar`, `.menu` | the programs pinned to the taskbar; the menu's favourites |
| `widgets` | the personal settings of widgets: the weather's place, time zones, hidden tray icons |
| `windows.focus`, `.effects`, `.desktops`, `.switcher`, `.rules`, `.other` | how windows behave |
| `shortcuts.windows`, `.programs` | |
| `apps.dolphin`, `.kate`, `.konsole`, … | how programs behave, not how they look: `retheme help parts apps` |
| `extra` | the user's own paths |

- **A part is replaced whole.** Settings a theme's part does not mention are removed, so nothing is
  left over from the theme before. This replaces `complete`, which is for a whole snapshot.
- What should survive a change of theme needs a part of its own. That is why the pointer's size,
  which the default themes leave alone, is not in the same part as its theme.
- Values in `kdedefaults` belong to the part they are the default for. The Global Theme that Plasma
  shows is that of the theme `look.colors` came from.
- `look.apps.dolphin` has both the sizes in `kdedefaults`, which is how the default themes say how large icons
  are, and those the user chose in Dolphin, which win over them. So loading it takes the user's away, as with any
  other part, and undoing brings them back. A size changed in a window that is still open is saved when it
  closes, after the theme was loaded: retheme says so if Dolphin is open.
- That part is new in 0.7. Before, `look.colors` and `apps.dolphin` had its settings, and themes are still stored
  that way where that means the same (`zoom.py`): the default themes and their hashes did not change, and older
  versions of retheme can load them. A whole look from before 0.7 without any size has the part, but is
  *silent*: the last theme's size goes, the user's own stays. A new theme with colours but without that part has
  `"lacks": ["look.apps.dolphin"]`, or it would be taken for one from before.
- `look.titlebars.maximized` is new in 0.8. Before, `windows.other` had its only setting, and themes with that part are
  still stored that way (`maximized.py`), so their hashes did not change. Older versions of retheme can't load a theme that
  has the part without `windows.other`, as the default themes do: their settings have to be where they expect them.
- A theme has no `look.apps.kate` or `.vscode` if the program was not there when it was saved, and
  loading one never creates a program's settings.

## Launchers and personal settings

Which programs someone pins says nothing about a theme. So `launchers` and `widgets` are parts that
the default themes never have and that `save` leaves out unless asked. Like any part a theme does not
have, they stay as they are.

Plasma keeps most of them inside the panel layout, though: `launchers` of the task managers,
`launcherUrls` of Quicklaunch. When a theme brings another layout, retheme therefore

1. reads them from the present panels,
2. puts them into the new ones: by screen, and the main list into any taskbar that is left over,
3. keeps them in `~/.local/share/retheme/personal.json`, for layouts that have no taskbar. The next
   one that does gets them back.

- The favourites of the application menu are not in the layout: which they are is in the activity
  manager's database, and their order in `kactivitymanagerd-statsrc`. Another layout does not change
  them, whatever number its menu has (tested with Plasma 6.7). `favourites.py` reads both; it asks the
  activity manager to change them, and writes the order while Plasma is stopped.
- `parts.py` lists which settings of which widgets are personal. What is not in the list belongs to the
  layout.
- Undo leaves them alone too, unless loading had changed them: a program pinned since then stays pinned.
- `retheme save work:launchers` makes a set of launchers to switch to.
- An icon of a single program placed right on a panel is a widget, and stays part of the layout. `show`
  points them out.

## Loading

1. Find each theme's version, choose its parts, and follow pointers to the content.
2. Merge: for each part, the last theme wins. This is only a table; the desktop is untouched.
3. Check that everything it needs is there. If not, stop, unless `--force`.
4. Take one undo step, write, tell the desktop, read back. Plasma restarts once at most.

**Undo and redo** are loads, too, of a step in place of themes. A step has the parts that a load was about to change, as they
were, and where each was from. Undo turns its step into one of redo with the desktop as it is by then, and redo the other way.
So both bring back changes made by hand, and there are never more than ten of them together. Loading a theme deletes the steps
of redo, once it is sure that nothing is missing; saving one does not. If going back fails, its step stays, to try again.

`retheme a b` ends the same as `retheme a` and then `retheme b`, except that `always` (below) goes on
top each time. There is a test for that.

Any mix may be loaded, but only whole themes are checked for readable text. `amiga` with the colours
of `win95` is at the user's own risk.

## Configuration

`~/.config/retheme/config.toml`; for example:

```toml
# always goes on top
always = ["topmenu", "myfonts"]

# paths for the part "extra" (0.1's file extra-paths is still read)
extra = ["~/.config/starship.toml"]

# which parts a plain "retheme NAME" loads; without a rule, all of them
[[load]]
themes = "work.*"
exclude = ["shortcuts", "windows", "apps"]

[[load]]
origin = "default"
exclude = ["panels", "menubar"]

# which parts "retheme save NAME" stores; without a rule, look, panels, menubar and desktop
[[save]]
themes = "backup.*"
include = ["all"]
```

- `themes` is a regular expression for the whole name: `work1` does not match `work10`. `origin` is
  optional.
- All rules that match apply, from top to bottom. `include` chooses these parts instead of the ones so
  far, `exclude` takes parts away.
- Parts named on the command line replace the rules for that theme, and also win over `always`.
- A bad expression or an unknown part stops retheme before it changes anything.
- `--dry-run` says which rule left out what.

**The file teaches its own syntax.** `retheme install` writes it if there is none, and so does the first
command that needs it. Every setting is in it with its default, commented out, and explained with
examples of what can be combined. An existing file is never touched; `retheme config --default` prints
the current one, to see what a new version added. `retheme config` says where the file is, checks it,
and lists which rules apply to which of the installed themes.

The two do different things: `exclude = ["look.fonts"]` keeps the fonts that are there, whatever they
are; `always = ["myfonts"]` brings back particular ones.

## Saving

```sh
retheme save mydesk                 # the parts in the configuration
retheme save mydesk:all             # everything, as a backup
retheme save myfonts:look.fonts     # a partial theme, to put on top of others
```

A part that is still as a loaded theme set it is stored as a pointer to that theme's version, any
other with its content. So a saved theme takes little space, and what it depends on is known.

Themes you installed are read-only: their names cannot be saved to. Saving over any other theme makes
a new version and needs no `--force`.

## Versions

A version's name is the start of a SHA-256 of its parts: settings, files and pointers. The theme's
name, title and date are not in it.

- The same content has the same hash on every computer. Importing and depending rely on that.
- Hashes have no order, so each version has a date; the newest is used. `retheme versions mydesk`
  lists them with date and changed parts.
- Saving what is already the newest version does nothing. If it equals an older one, that one becomes
  the newest again.
- The home folder is replaced by `@HOME@` before hashing, as in exported files now.
- KDE finds a theme's files by name, so their names contain the version: `Retheme-amiga-9c41e07`
  (except [Konsole's](#files)). The files mention these names themselves, so the hash is taken with a
  placeholder in their place.
- A new name also makes KWin and Kvantum read the files again. Loading another theme and then the
  updated one is no longer needed.

**Installed themes.** `retheme update` adds the newer version next to the one you have, which stays
until `retheme clean`. The default repository keeps all versions it published, so `retheme install
amiga@7c05` gets an older one again.

## Tweaks

A tweak is a theme that changes one small thing and is meant to go on top of a full theme. That says what it is for, and
nothing about where it is from: a repository can have a category of that name, too.

These are built into retheme: `notitle` and `title`, `topmenu` and `windowmenu`, `leftbuttons` and `rightbuttons`. They
make sense with any theme. They are in `tweaks.py`, in pairs, so that each can be taken back without loading the
theme again. Only settings belong there: what needs files or is a matter of taste is a theme.

**Panel layouts** are tweaks, too: `classicpanel`, `kdepanel` and `dockpanel`, in `panels.py`. They have the part `panels`, and
with it `menubar` and `look.titlebars.maximized`, as a layout is made for menus and title bars in certain places.

- They take these two from the other tweaks when retheme makes them, and do not depend on them: somebody may have a theme
  of their own called `notitle`.
- They name only widgets that come with Plasma, and no files, not even a picture for the menu's button.
- `kdepanel` is a copy of what KDE's template makes (`org.kde.plasma.desktop.defaultPanel`), not what the system has:
  distributions change it, and a version has the same hash everywhere. Another default in Plasma is a new version here.

- They are themes like the others, with the origin `retheme`. Loading or exporting one stores it, so undo steps,
  saved themes and packs can depend on its version. Looking at one does not.
- Naming a tweak is like naming the part it is for: rules in the configuration do not take it away, and it wins over
  `always`. So with `always = ["notitle"]`, `retheme win95 title` is an exception. Of a panel layout, this goes for the
  panels only: nobody said anything about title bars with `retheme win95 kdepanel`, so `notitle` stays.
- They cannot be changed or removed. A theme the user saved under the name of one takes its place, unless it has the
  same hash: then it is the tweak.
- A theme in a pack is a tweak only if its hash says so. Another with the name of one gets a new name, or is refused.

## Dependencies

A theme depends on the versions its parts point to, and on themes whose files its own content uses
(a font, say).

- `retheme remove NAME[@VERSION]` refuses if another theme, `always` or an undo step needs it, and says
  which. `--force` removes it anyway.
- If a version is gone, the newest one of that theme is used, with a warning. Saving afterwards stores
  the new pointers, which makes a new version.
- If the whole theme is gone, loading stops; `--force` goes on and leaves those parts as they are.
- `retheme clean` removes the versions nothing needs. It keeps the newest of each theme, those in use,
  in the configuration or in undo steps, and all that these depend on. It lists the rest and asks.
- `retheme clean --undo` deletes the steps of undo and redo, too, and what only they needed. It shows them with their dates
  first: a step can be the only copy of a desktop that was never saved.

**Baking** makes a theme independent. `retheme bake mine` replaces its pointers by their content, with a copy of
the files this names, and stores that as a new version.

- With parts (`mine:fonts`), only these are baked. Several themes are baked one by one, not into one.
- The files keep their names, except for the version in them, so the look is the same. Konsole's have no version in
  their names, so they get the start of the theme's own number: `Retheme-win95-4bd36f8e`.
- Copied are files that belong to a theme's version, small fonts included, with their licences. Icon themes, pointers
  and fonts that came along with a pack or are the system's stay shared: they are big, the same for many
  themes, and kept as long as anything uses them.
- Installed themes are read-only, and an older version would become the newest one: both need `--name`.
- `theme.json` notes in `baked` where each part was from. This is not part of the hash.
- The older version of the theme and undo steps still need the others. `bake` ends with what is in the way of
  removing them.
- Saving a baked theme again points to the baked version for what did not change.

## Looking into themes

| Command | Shows |
|---|---|
| `list` | the themes that are here, by origin and then by category: number of versions, which are in use, which have problems. `--by` groups them otherwise: `category,origin`, `origin`, `category` or `none` |
| `status` | the desktop now: its layers, which part came from which, and what was changed since |
| `show THEME` | one theme: origin, date, its parts with their values in words, and problems |
| `deps THEME` | what it depends on, as a tree; `--reverse`: what depends on it |
| `versions THEME` | its versions, with date and changed parts |
| `diff THEME [THEME]` | the parts and settings in which two differ; with one, it and the desktop |
| `help [TOPIC]` | explanations, see below |
| `check [THEME]` | only the problems, in all themes and the configuration, and what to do about each |

They change nothing, and take the same `THEME@VERSION:PARTS` as loading does.

```
$ retheme show mydesk
mydesk @fb1e23e  saved here · 29 Dec 2026, 20:23 · newest of 2 versions
parts
├── look
│   ├── colors              RethemeAmiga   from amiga@7d15e92
│   ├── icons               We10X   from win95@09e9337   ✗ icon theme “We10X” is not installed
│   ├── fonts
│   │   ├── interface       Retheme W95FA 12   from win95@09e9337
…
├── panels                  1 panel: top   from amiga@7d15e92
├── menubar                 at the top of the screen   from amiga@7d15e92
└── desktop                 nothing set: as it comes with Plasma
1 error: retheme check mydesk
```

**Help** is in the program, so nobody needs this page:

- `help` lists the topics, `help COMMAND` explains a command.
- `help parts` draws the whole tree of parts with a description of each; `help parts look.fonts` also
  names the settings and files behind it.
- `help names` explains how to write themes, versions and parts; `help config` the configuration.

The tree, this help and the comments in the configuration are made from the descriptions in `parts.py`,
so they cannot disagree.

**Problems** come in three kinds:

- **✗ error**: loading would stop. A theme, font or icon set is missing, or a file is damaged (its hash
  is wrong).
- **! warning**: loading works, but differently. A version is gone and a newer one is used, or a rule in
  the configuration names a part that no theme has.
- **· note**: something could be done. A newer version of a dependency exists, or `clean` would remove
  something.

**On the screen**

- Colour, tree lines and a strip of the theme's own colours, but nothing is said by colour alone: every
  problem also has a sign and words.
- Plain text if the output goes to a file or another program, or if `NO_COLOR` is set. It fits the
  width of the window.
- `--json` gives the same facts to scripts. `check` ends with 1 if there are errors.
- Drawn with the library [rich](https://github.com/Textualize/rich), which knows about widths, trees and
  terminals. It is loaded only for these commands, so switching does not get slower.

## Files

`~/.local/share/retheme/themes/NAME/HASH/` holds `theme.json` and the files.

The newest version of each theme is also in KDE's folders all the time, as now. Older versions are put
there when they are loaded, and taken away when nothing uses them. Fonts stay: Plasma only knows
those that were there when it started.

**Konsole has one profile for all themes**, `Retheme.profile`, with its colours in `Retheme.colorscheme`. Both get the
content of the theme that is loaded (`store.share_profile`). Konsole lists every profile in its menus, and open
windows only know those that were there when they started, so one for each theme would fill the menus and still miss
what is installed later. Tested with Konsole 26.08:

- Changing to a known profile from another one reads its colours from the file again, but not its font. So open
  terminals follow with their colours, and get the font once they are opened again. retheme says so.
- A theme still brings a profile with a name of its own, such as `Retheme-win95.profile`, and that name is in its
  settings. It stays in the theme's folder. `capture` and `plan` show it in place of the shared one's, which notes
  whose copy it is (`[Retheme] Profile=`). So packs, saved themes and undo steps are as they were.
- The colours of each theme are in Konsole's folder as well, for profiles of one's own. They have no version in their
  names: the newest wins.
- Until 0.11, each installed theme had its profile there. The first command of a newer version takes them out
  (`migrate._one_profile`), except one that a profile of the user's is made from.

## Exporting and importing

An export has the theme, the versions it depends on, and all that these use from elsewhere, so that it works on
another distribution, too. What is packed, and what cannot be, is in [packs.md](packs.md#what-export-packs).

On import, every hash is checked against the content. Then, for each theme in the file:

| Here already | Then |
|---|---|
| this version | nothing to do |
| other versions of the same theme | it is added, in its place by date |
| a different theme of that name | stop, and ask for another name (`--name`) |

To tell the last two apart, a theme gets a random number when it is first saved, and keeps it in every
version and export.

The default themes have a fixed one, `retheme`. A version of one that comes from elsewhere takes its
place below the one you have, so that a plain `amiga` stays what it was.

Installing from the web, and what is different for themes by others, is in [packs.md](packs.md).

## Menu bar

Plasma has no setting for this: the menu is at the top if a panel has the *Global Menu* widget.

- **Global**: if no panel has it, retheme adds a thin panel at the top with nothing else in it.
- **In each window**: retheme removes the widget from any panel, and the panel if it was retheme's.
- Nothing else in the panels changes, and undo puts everything back where it was.

`macintosh`, `amiga`, `atari_st` and the DOS themes get the global one, as the originals had; the other
default themes get menus in windows. All of them have the same parts, so none leaves traces in the next. Programs that do not support a global menu keep their own.

## Programs

Each program needs code of its own to read, write and tell it about changes.

- **Kate** (and KWrite): a colour theme file and two settings. Kate is left to choose by itself, which is
  the theme with the desktop's own background and selection, as then open windows follow. Two themes with
  the same two colours (`win31` and `win95`; `macintosh`, `atari_st` and `zx81`) share the colours of the
  first. The font is the desktop's one for code.
- **VS Code** and its free builds: its `settings.json` belongs to the user, so only our keys in it are
  edited, comments and order stay, and a file that is damaged is left alone. It takes colours there
  directly, for one of its own themes at a time, so no extension is needed and open windows follow.
- Not Vim and Emacs: their configuration is often a program. In a terminal they can use its colours.

## The default themes' panels

They follow what the originals had, with Plasma's widgets: a taskbar with a start
button for Windows, a menu bar for `macintosh`, `amiga` and `atari_st`, the Deskbar for `beos`, a centred
dock for CDE, a bar on the left for `lcars`, menus at the top and tasks at the bottom for the DOS
programs, and a thin line at the bottom for terminals and home computers. They are on the first screen.
Pinned programs come from the user (see [above](#launchers-and-personal-settings)).

Their clocks are as large as the text around them. Plasma counts the clock's points by how fine the screen is, unlike all
other text, so a theme says how many pixels it wants, `rethemePixels` next to the clock's own `fontSize`. Loading writes the points
that come closest on that panel's screen and notes them in `rethemePoints`; `diff` does not count that as a change, and `save`
stores what the theme had. A size chosen in the clock's settings since then is a change, and is stored without these two keys. Older versions of retheme
use the points in the theme.

A layout that goes with any theme, as `classicpanel`, has `rethemePixels=text`: as many as the letters in menus have, and as bold. This is the
one thing in the panels that changes with another part, `look.fonts.interface`. So loading only fonts restarts Plasma's shell for
such a clock, even with `--keep-shell`, and `retheme a b` still ends the same as `a` and then `b`.

## Coming from 0.1

- Snapshots become themes with one version, and undo steps keep working. The old folder is kept aside
  (`old-snapshots`) until `retheme clean`.
- They load the same parts as before: retheme adds a `[[load]]` rule for them, and says so. New: their
  pinned programs become the part `launchers`, which is not loaded.
- 0.1 left Kate, VS Code and the look of Alt+Tab alone. How they look at the time is added to the
  snapshots, or what a new theme does to them would stay.
- Themes installed by 0.1 keep their files until no theme or undo step uses them.
- `--only`, `--all` and `--panels`, and `delete` and `uninstall`, say what to use instead.
- Files exported by 0.1 can be imported.
