# How it works

## Snapshots

Themes and saved looks are the same thing: a `snapshot.json` with the settings by file,
group and key, the Global Theme's name and the wallpapers. Two differences:

- A saved look is **complete**: it stands for every setting `parts.py` counts as part of the
  look, so loading it also removes keys that were not set when it was saved. That is what
  keeps one theme's leftovers out of the next.
- A theme only sets what it names. All themes name the same keys (there is a test for it).

`parts.py` is the table of which KDE setting belongs to which part. Settings it does not list
are never read, written or removed. Files that are not KDE settings (Kate's tools, extra
paths) are copied into the snapshot's `files` folder and compared by checksum. Loading never
deletes a file a snapshot does not mention; only an undo state knows which files were not
there before, and removes those.

## Loading

1. `assets.missing`: are all the themes, icons and fonts there? If not, stop.
2. Keep the present look for `undo`.
3. Switch off *accent colour from wallpaper*. While it is on, Plasma answers a new wallpaper
   by rewriting the colours that were just set. If the look wants it, it goes on last.
4. Edit the files, line by line: comments, order and unknown keys stay as they are
   (`kconfig.py`). Files are replaced atomically.
5. Tell KWin, Plasma and running applications over D-Bus (`live.py`).
6. Read everything back.

**Panels**: Plasma writes its layout file when it stops and reads it only when it starts, so
it is stopped before the undo state is taken and started once everything is written, even if
writing fails. The layout file also names a wallpaper; the one that belongs to the look (or
the present one, if only panels were asked for) is set again afterwards.

**Shortcuts**: KWin holds them in memory and would overwrite an edited file. It is asked to
change them instead, all freed first so that two actions can swap keys, and writes the file
itself. Only actions KWin does not know are written directly, for the next login.

retheme writes the settings itself, `~/.config/kdedefaults` included, instead of calling
`plasma-apply-lookandfeel`: that tool cannot restore an earlier state exactly, and knows
nothing of fonts, Kvantum or Konsole.

## Archives

`archive.py` writes a gzipped tar: `retheme.json` (name, retheme themes to install, assets),
`snapshot/` and `assets/`. `assets.py` lists what a snapshot needs, for the check before loading
and for packing.

- Links inside icon themes stay links; themes that a packed one links to come along (Papirus-Dark
  is mostly links into Papirus). Other links are replaced by what they point to.
- The home folder is written as `@HOME@` in settings and put back on arrival. Files of `apps`
  and `extra` are copied unchanged, so paths inside them are not adapted.
- An archive may only add to the folders in `PLACES`, and everything is unpacked aside first, so
  a damaged one leaves nothing behind.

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

`install.py` records every file it writes and refuses to replace one it did not write.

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
