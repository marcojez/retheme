# How it works

## Themes, parts and versions

What a theme is, and the rules, are in [layers.md](layers.md). In the code:

| Module | What it does |
|---|---|
| `parts.py` | the table of which KDE setting belongs to which part, with descriptions |
| `layers.py` | a theme (`Layer`) as a table of parts; reads the desktop into one (`capture`), and finds what loading would change (`plan`) |
| `store.py` | keeps the versions, puts their files where KDE looks, follows pointers, finds what is missing |
| `choose.py`, `config.py` | which parts of which themes, from the command line and the configuration |
| `tweaks.py`, `panels.py` | the small themes that are built into retheme; the panel layouts among them |
| `switch.py`, `live.py` | writes it, and tells the running desktop |
| `layout.py`, `personal.py`, `favourites.py` | inside the panel layout: panels, menus, pinned programs, the menu's favourites |
| `clock.py` | the size of the clock in a panel, in pixels for each screen |
| `snaps.py` | the theme's icons for programs installed as snaps, which name a picture instead of an icon |
| `zoom.py` | the size of icons in Dolphin: how that part is stored, and read from themes from before it was one |
| `kconfig.py`, `jsonc.py` | edit KDE's and VS Code's settings files |
| `assets.py`, `archive.py` | what a theme needs; packing and unpacking it |
| `source.py`, `fetch.py` | origins, the index of the repository, downloads; `install` and `update` |
| `bake.py` | copies what a theme takes from others into it |
| `program.py` | updates retheme itself, with pipx |
| `compare.py`, `show.py`, `cli.py` | differences, problems, and what is printed |
| `migrate.py` | takes over what 0.1 and 0.2 kept |

Settings that `parts.py` does not list are never read, written or removed. The first part whose rule
matches a key owns it. Files that are not KDE settings (Kate's tools, extra paths) are copied into the
theme's `files` folder and compared by checksum. Loading never deletes a file a theme does not mention;
only an undo step knows which files were not there before, and removes those.

A file of a version is stored with `@VERSION@` in its name and text, and gets the hash when it is put in
place. `placed.json` lists what is in place, and for which versions; `store.py` refuses to replace a
file that is not in it.

## Loading

1. `store.missing`: are all the themes, icons and fonts there? If not, stop.
2. Keep the parts it is about to change for `undo` (or for `redo`, if this is an undo).
3. Switch off *accent colour from wallpaper*. While it is on, Plasma answers a new wallpaper
   by rewriting the colours that were just set. If the look wants it, it goes on last.
4. Edit the files, line by line: comments, order and unknown keys stay as they are
   (`kconfig.py`). Files are replaced atomically.
5. Tell KWin, Plasma and running applications over D-Bus (`live.py`).
6. Read everything back.

**Snaps**: their menu entries get a copy in the user's folder that names an icon, if the icons are from a theme that
has it. This is not a setting of a theme, so it is neither saved nor compared: `snaps.follow` works it out again each time
icons are loaded or undone. KDE's own services notice changed entries by themselves.

**Panels**: Plasma writes its layout file when it stops and reads it only when it starts, so
it is stopped before the undo state is taken and started once everything is written, even if
writing fails. The layout file also names a wallpaper; the one that belongs to the look (or
the present one, if only panels were asked for) is set again afterwards. Four parts share that file and
are put together first (`layers._planned`): panels, menus, desktop, and the user's own settings of
widgets. Plasma adds to it by itself, which does not count as a change (`switch._by_itself`).

**Panels**: Plasma writes their sizes up to ten seconds after a change, and new widgets as well while its edit mode is
on. Before retheme reads them, `live.write_layout` has them written.

**Shortcuts**: KWin holds them in memory and would overwrite an edited file. It is asked to
change them instead, all freed first so that two actions can swap keys, and writes the file
itself. Only actions KWin does not know are written directly, for the next login.

retheme writes the settings itself, `~/.config/kdedefaults` included, instead of calling
`plasma-apply-lookandfeel`: that tool cannot restore an earlier state exactly, and knows
nothing of fonts, Kvantum or Konsole.

## Packs

`archive.py` writes a gzipped tar: `retheme.json` (what is in it, and which themes it is about), a folder
for each version with its `theme.json` and files, and `assets/`. It also reads zip files. The format is in
[packs.md](packs.md). `assets.py` lists what a theme needs, for the check before loading and for packing.

- Links inside icon themes stay links; themes that a packed one links to come along (Papirus-Dark
  is mostly links into Papirus). Other links are replaced by what they point to.
- The home folder is written as `@HOME@` in settings and put back on arrival. Files of `apps`
  and `extra` are copied unchanged, so paths inside them are not adapted.
- A pack may only add to the folders in `PLACES`, and everything is unpacked aside and compared
  with its hashes first, so a damaged one leaves nothing behind.
- `assets.needs` has what a theme cannot do without, `extras` the rest, and `compiled` what no pack can bring. A lack of
  the first stops loading, of the last gives a warning.
- What the system has is not added. `brought.json` lists the ones that were, and which versions use
  them. Before one is removed, `store._take_back` looks for users again, in all versions, undo steps and the desktop: a
  theme that came later may use what was there already.

Downloads (`source.download`) follow redirections, but not from `https` to `http`, and stop at a size limit.
`index.json` of the repository is kept, so that retheme can say without the network that a theme exists but is
not installed.

## Seen while testing (Plasma 6.7)

How the default themes are drawn, and what that has to work around, is in
[their repository](https://github.com/marcojez/retheme-default-themes/blob/main/docs/drawing.md).

- The title bar plugin that most default themes use, `org.kde.kwin.aurorae.v2`, exists since Plasma 6.6.
- KWin and Plasma see a font only if it was installed before they started. After the first
  installation, log in again if a title bar or the clock shows the wrong font.
- plasmashell's own text ignores font changes until restarted, hence the restart.
- Konsole reads its profiles when it starts, lists all of them in its menus, and cannot hide any. So there is one
  for all themes, with changing content (`konsole.py`, [Files](layers.md#files)). Open tabs, windows (for new tabs)
  and the terminal panels of Dolphin and Kate are told over D-Bus, unless the user chose their profile
  (`switch._terminals`).
- Konsole keeps the colours of a profile as long as any tab has it. To have them read again, all tabs take its
  built-in profile for a moment, and only then the one they had. Its font is read once, when Konsole starts.
- Programs load a widget style again only if its name changes. Two Kvantum themes are both
  called `kvantum`, so the style is Fusion for half a second in between.
- When the Global Menu widget comes or goes, Plasma changes the list of modules that GTK programs load. They cannot
  unload the one for menus without crashing later, so once it is there, it stays (`gtk.py`).
- KWin shows the title bars of maximized windows at once if it is to, but hides them only the next time one is maximized.
- systemd refuses to start Plasma a fourth time within a minute; its count is cleared first.
- Plasma reports a wallpaper's colour as a number or text, depending on who set it, and takes
  back neither: colours go through its scripting interface.
- Plasma drops the `TabBox` entry of `kdedefaults/kwinrc` at login; undo cannot lose it.
- Kate writes all its settings again whenever the desktop's colours change, once or twice within a
  second, with the font it had. `switch._kate` waits for that and puts the theme's back.
- The menu's favourites are in the activity manager's database and in `kactivitymanagerd-statsrc`, for
  all menus together: a new layout does not lose them.
