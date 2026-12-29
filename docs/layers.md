# Themes in layers

A design, not built yet. It replaces the split between themes and snapshots.

## In short

- There are only **themes**. Each says where it came from: `builtin`, `snapshot` or `imported`.
- A theme is a table of **parts** (`look.icons`, `menubar`, …). Loading it leaves the parts it does not
  have as they are.
- Themes are **layered**: `retheme macintosh globalmenu win95:look.icons`. For each part, the last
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
| `look.panelstyle` | Plasma style |
| `look.icons` | |
| `look.pointer.theme`, `.size` | |
| `look.fonts.interface`, `.fixed`, `.titles` | |
| `look.wallpaper`, `look.splash`, `look.lockscreen` | |
| `look.breeze`, `look.gtk`, `look.daynight` | options of Breeze; GTK programs; changing between light and dark |
| `look.apps.konsole`, `.kate`, `.vscode` | colours and fonts inside programs |
| `menubar` | at the top of the screen, or in each window |
| `panels` | which panels, where, with which widgets: one part, as its entries refer to each other |
| `launchers.taskbar`, `.menu` | the programs pinned to the taskbar; the menu's favourites |
| `widgets` | the personal settings of widgets: the weather's place, time zones, hidden tray icons |
| `windows.focus`, `.effects`, `.desktops`, `.switcher`, `.rules`, `.other` | how windows behave |
| `shortcuts.windows`, `.programs` | |
| `apps.dolphin`, `.kate`, `.konsole`, … | how programs behave, not how they look: `retheme help parts apps` |
| `extra` | the user's own paths |

- **A part is replaced whole.** Settings a theme's part does not mention are removed, so nothing is
  left over from the theme before. This replaces `complete`, which is for a whole snapshot.
- What should survive a change of theme needs a part of its own. That is why the pointer's size,
  which built-in themes leave alone today, is not in the same part as its theme.
- Values in `kdedefaults` belong to the part they are the default for. The Global Theme that Plasma
  shows is that of the theme `look.colors` came from.

## Launchers and personal settings

Which programs someone pins says nothing about a theme. So `launchers` and `widgets` are parts that
built-in themes never have and that `save` leaves out unless asked. Like any part a theme does not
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

`retheme a b` ends the same as `retheme a` and then `retheme b`, except that `always` (below) goes on
top each time. There will be a test for that.

Any mix may be loaded, but only whole themes are checked for readable text. `amiga` with the colours
of `win95` is at the user's own risk.

## Configuration

`~/.config/retheme/config.toml`:

```toml
# always goes on top
always = ["globalmenu"]

# paths for the part "extra" (the file extra-paths is still read)
extra = ["~/.config/starship.toml"]

# which parts a plain "retheme NAME" loads; without a rule, all of them
[[load]]
themes = "marco.*"
exclude = ["shortcuts", "windows", "apps"]

[[load]]
themes = ".*"
origin = "builtin"
exclude = ["look.pointer", "look.fonts.fixed"]

# which parts "retheme save NAME" stores; without a rule, look, panels and menubar
[[save]]
themes = "backup.*"
include = ["all"]
```

- `themes` is a regular expression for the whole name: `marco1` does not match `marco10`. `origin` is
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
retheme save globalmenu:menubar     # a partial theme, to put on top of others
```

A part that is still as a loaded theme set it is stored as a pointer to that theme's version, any
other with its content. So a saved theme takes little space, and what it depends on is known.

Built-in themes are read-only: their names cannot be saved to. Saving over any other theme makes a
new version and needs no `--force`.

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

**Built-in themes.** retheme can only build the version it was made for; older ones are kept as built
files, about 1 MB each (31 MB for all 29). Their hashes are recorded in the repository, for every
release. A test fails if a theme's files change and its hash does not. The record also tells whether
an imported file that claims to be a built-in theme is one.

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

## Looking into themes

| Command | Shows |
|---|---|
| `list` | all themes: origin, colours, number of versions, which are in use, which have problems |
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
mydesk @4b7d2f0   snapshot · 2 Jan 2027, 18:04 · newest of 3 versions
██ ██ ██ ██ ██ ██

look
├─ colors       amiga @9c41e07
├─ controls     amiga @9c41e07
├─ icons        Breeze Dark                       own
├─ fonts
│  ├─ interface Topaz 12                          own, font from amiga @9c41e07
│  └─ fixed     Iosevka Term 11                   own   ✗ font not installed
└─ wallpaper    macintosh @77ab310                ! version gone, @c02e9d4 is used
menubar         global                            own

1 error, 1 warning: retheme check mydesk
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
- `show --picture` could show the preview in terminals that can display pictures. An extra, for later.

## Files

`~/.local/share/retheme/themes/NAME/HASH/` holds `theme.json` and the files.

The newest version of each theme is also in KDE's folders all the time, as now. Older versions are put
there when they are loaded, and taken away when nothing uses them. Fonts stay: Plasma only knows
those that were there when it started.

**Konsole's two files have no version in their names**, and get the content of the version that is
loaded. Open windows only know the profiles that were there when they started, so with a new name they
would stop following a theme after each update. Tested with Konsole 26.08:

- Changing to a known profile from another one reads its colours from the file again, but not its font.
- So open windows get an updated theme's colours. If the update changed the terminal's font, they keep
  the old one until reopened.
- If the profile is in use already, retheme sets another one for a moment.

## Exporting and importing

An export has the theme, the versions it depends on, and the icons and fonts from elsewhere, as now.
Fonts bring their licences.

On import, every hash is checked against the content. Then, for each theme in the file:

| Here already | Then |
|---|---|
| this version | nothing to do |
| other versions of the same theme | it is added, in its place by date |
| a different theme of that name | stop, and ask for another name (`--name`) |

To tell the last two apart, a theme gets a random number when it is first saved, and keeps it in every
version and export.

Themes can contain programs (QML title bars, panel widgets, Kate's tools), so the warning to import
only from people one trusts stays.

## Menu bar

Plasma has no setting for this: the menu is at the top if a panel has the *Global Menu* widget.

- **Global**: if no panel has it, retheme adds a thin panel at the top with nothing else in it.
- **In each window**: retheme removes the widget from any panel, and the panel if it was retheme's.
- Nothing else in the panels changes, and undo puts everything back where it was.

`macintosh`, `amiga` and `atari_st` get the global one, as the originals had; the other built-in themes
get menus in windows. As now, all built-in themes have the same parts, so none leaves traces in the
next. Programs that do not support a global menu keep their own.

## Programs

Each program needs code of its own to read, write and tell it about changes.

- **Kate** (and KWrite): a colour theme file and a few settings.
- **VS Code**: its `settings.json` belongs to the user, so only our keys in it are edited. Colours have
  to come as an extension. To find out: does it notice a new one without a restart?
- Not Vim and Emacs: their configuration is often a program. In a terminal they can use its colours.

## Commands

| Now | Then |
|---|---|
| `load X --only look` | `X:look` |
| `load X --all` | `X:all` |
| `load X --panels Y` | `X Y:panels` |
| `delete`, `uninstall` | `remove` |
| `save X --force` | `save X` |
| | `config`, `help`, `status`, `show`, `deps`, `versions`, `diff`, `check`, `clean` |

`list`, `undo`, `install`, `export` and `import` stay. A theme that has the name of a new command can
still be loaded with `retheme load NAME`.

## In the code

`switch.load` treats panels, shortcuts and wallpaper as special cases. Instead, each part gets a
handler that can read, compare, write and tell the desktop. Most parts share the one for KDE's
settings files; panels, menu bar, shortcuts, wallpaper and VS Code have their own.

## Coming from 0.1

- Snapshots become themes with one version, and undo steps keep working.
- They load the same parts as before: retheme adds a `[[load]]` rule for them that leaves out
  `shortcuts`, `windows`, `apps` and `extra`, and says so. New: their pinned programs become the part
  `launchers`, which it leaves out as well.
- Themes installed by 0.1 keep their files until no snapshot or undo step uses them.

## Steps

Each is a pull request that works by itself.

1. Parts, handlers, layers, the configuration, launchers, and one list of themes, with `list`, `status`,
   `show`, `config` and `help`. Existing snapshots move over.
2. Versions, dependencies and problems, with `deps`, `versions`, `diff`, `check`, `remove` and `clean`.
3. Exporting and importing.
4. The menu bar, and built-in themes that have it.
5. Kate, then VS Code.
