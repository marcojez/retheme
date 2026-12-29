# How it works

## Themes, parts and versions

What a theme is, and the rules, are in [layers.md](layers.md). In the code:

| Module | What it does |
|---|---|
| `parts.py` | the table of which KDE setting belongs to which part, with descriptions |
| `layers.py` | a theme (`Layer`) as a table of parts; reads the desktop into one (`capture`), and finds what loading would change (`plan`) |
| `store.py` | keeps the versions, puts their files where KDE looks, follows pointers, finds what is missing |
| `choose.py`, `config.py` | which parts of which themes, from the command line and the configuration |
| `switch.py`, `live.py` | writes it, and tells the running desktop |
| `layout.py`, `personal.py`, `favourites.py` | inside the panel layout: panels, menus, pinned programs, the menu's favourites |
| `kconfig.py`, `jsonc.py` | edit KDE's and VS Code's settings files |
| `assets.py`, `archive.py` | what a theme needs; packing and unpacking it |
| `compare.py`, `show.py`, `cli.py` | differences, problems, and what is printed |
| `install.py`, `build/`, `theme.py` | retheme's own themes |
| `migrate.py` | takes over what 0.1 kept |

Settings that `parts.py` does not list are never read, written or removed. The first part whose rule
matches a key owns it. Files that are not KDE settings (Kate's tools, extra paths) are copied into the
theme's `files` folder and compared by checksum. Loading never deletes a file a theme does not mention;
only an undo step knows which files were not there before, and removes those.

A file of a version is stored with `@VERSION@` in its name and text, and gets the hash when it is put in
place. `placed.json` lists what is in place, and for which versions; `store.py` refuses to replace a
file that is not in it.

## Loading

1. `store.missing`: are all the themes, icons and fonts there? If not, stop.
2. Keep the parts it is about to change for `undo`.
3. Switch off *accent colour from wallpaper*. While it is on, Plasma answers a new wallpaper
   by rewriting the colours that were just set. If the look wants it, it goes on last.
4. Edit the files, line by line: comments, order and unknown keys stay as they are
   (`kconfig.py`). Files are replaced atomically.
5. Tell KWin, Plasma and running applications over D-Bus (`live.py`).
6. Read everything back.

**Panels**: Plasma writes its layout file when it stops and reads it only when it starts, so
it is stopped before the undo state is taken and started once everything is written, even if
writing fails. The layout file also names a wallpaper; the one that belongs to the look (or
the present one, if only panels were asked for) is set again afterwards. Four parts share that file and
are put together first (`layers._planned`): panels, menus, desktop, and the user's own settings of
widgets. Plasma adds to it by itself, which does not count as a change (`switch._by_itself`).

**Shortcuts**: KWin holds them in memory and would overwrite an edited file. It is asked to
change them instead, all freed first so that two actions can swap keys, and writes the file
itself. Only actions KWin does not know are written directly, for the next login.

retheme writes the settings itself, `~/.config/kdedefaults` included, instead of calling
`plasma-apply-lookandfeel`: that tool cannot restore an earlier state exactly, and knows
nothing of fonts, Kvantum or Konsole.

## Archives

`archive.py` writes a gzipped tar: `retheme.json` (what is in it, and which theme it is about), a folder
for each version with its `theme.json` and files, and `assets/`. `assets.py` lists what a theme needs,
for the check before loading and for packing.

- Links inside icon themes stay links; themes that a packed one links to come along (Papirus-Dark
  is mostly links into Papirus). Other links are replaced by what they point to.
- The home folder is written as `@HOME@` in settings and put back on arrival. Files of `apps`
  and `extra` are copied unchanged, so paths inside them are not adapted.
- An archive may only add to the folders in `PLACES`, and everything is unpacked aside and compared
  with its hashes first, so a damaged one leaves nothing behind.

## Themes

`data/themes.json` holds the palettes, and the shades derived from them. A `Recipe` in
`theme.py` adds what a palette does not say. `build/skins.py` turns both into boxes with
bevels, and the other modules in `build/` draw those for Kvantum (widgets), Aurorae (title
bars) and Plasma (panels, popups).

Aurorae has one picture for the whole title bar and writes the title on it, so it cannot stop
lines at the text. Themes whose title bar has `Lines` (`macintosh`, `amiga`, `atari_st`) therefore
use a KWin decoration in QML instead (`build/decoration.py`, `data/decoration`), which shows the
same pictures and adds the lines or dots and a box for the title. Their Aurorae themes are still installed,
as "(old)": looks saved earlier refer to them.

`build/panels.py` has the panels, `build/start.py` the pictures on start buttons, `build/editors.py` the
colours for Kate and VS Code, and `build/package.py` every setting, by file and key. All themes set the
same keys; there is a test for it.

## Seen while testing (Plasma 6.7)

- KWin and Plasma see a font only if it was installed before they started. After the first
  `retheme install`, log in again if a title bar or the clock shows the wrong font.
- plasmashell's own text ignores font changes until restarted, hence the restart.
- System Settings writes rules for every font into `~/.config/fontconfig/fonts.conf`, which is
  read after `conf.d`, so a rule there loses. Fontconfig reads a file only once, though: our
  `99-retheme.conf` includes `fonts.conf` first and so has the last word on our fonts.
- Pixel fonts are not smoothed at the sizes that fit their grid, and are smoothed in grey at
  others: programs make headings larger by odd factors, where unsmoothed strokes are uneven.
- With slight or no hinting Qt starts letters at fractions of a pixel, which smears them, each
  differently. Medium hinting keeps them on whole pixels. FreeType's automatic hinter makes
  bold headings crisp, but leaves stray dots in regular ones, so only bold uses it.
- Qt has FreeType thicken thin strokes, which `build_fonts.py` prevents. Qt 6.11 draws fonts
  with embedded bitmaps in the wrong size, so there are none.
- The pixel fonts in `tools/fonts` draw each row of a letter separately. Hinting tore them apart at
  sizes off the 16-pixel grid and moved the accents even on it; see `tools/build_fonts.py`.
- Dolphin writes selected names in the usual text colour, never the selected one, so inverse
  selections hide them. Each theme therefore has a second Kvantum theme, `Retheme-…-dolphin`,
  with a softer selection (`skins.for_dolphin`); `[Applications]` in `kvantum.kvconfig` gives it
  to Dolphin alone. Other file lists do use the selected colour.
- Konsole reads its default profile when it starts. Open tabs, windows (for new tabs) and the
  terminal panels of Dolphin and Kate are told over D-Bus, unless the user chose their profile
  (`switch._terminals`). They only know the profiles that existed when they started.
- Programs load a widget style again only if its name changes. Two Kvantum themes are both
  called `kvantum`, so the style is Fusion for half a second in between.
- systemd refuses to start Plasma a fourth time within a minute; its count is cleared first.
- Plasma reports a wallpaper's colour as a number or text, depending on who set it, and takes
  back neither: colours go through its scripting interface.
- Plasma drops the `TabBox` entry of `kdedefaults/kwinrc` at login; undo cannot lose it.
- Dolphin's small status bar leaves room for its text only if splitters are about 1 px wide; Qt
  gives those a 5 px grab area by itself.
- Aurorae repeats the middle piece of a title bar: an upright line or a corner that reaches into
  it shows up every few pixels.
- In QML decorations, KWin's own `DecorationButton` still acts if the pointer is dragged off it
  before the mouse button is released, so ours is another. If the screen's scale changes, KSvg
  pictures of windows that are already open are enlarged, not drawn again: `smooth: false` keeps
  them sharp.
- KDE draws the window buttons of GTK programs from the decoration in use. For QML ones, its own
  Plastik included, the pictures come out empty.
- Kate writes all its settings again whenever the desktop's colours change, once or twice within a
  second, with the font it had. `switch._kate` waits for that and puts the theme's back.
- Plasma's menu button only takes a picture that is not square as a plain path, not as `file://`. It
  keeps 4 px free around it.
- The menu's favourites are in the activity manager's database and in `kactivitymanagerd-statsrc`, for
  all menus together: a new layout does not lose them.
