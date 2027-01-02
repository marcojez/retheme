# Changes

What is new for people who use retheme, newest first. How versions are numbered is in
[CONTRIBUTING.md](CONTRIBUTING.md#versions).

## 0.14.0

**Panel layouts: other panels for any theme**, built into retheme like the tweaks. `retheme win95 kdepanel` has the looks of
Windows 95 with KDE's own panel, and `retheme kdepanel` alone keeps the theme you have.

- `classicpanel`: a bar at the bottom, with the titles of open windows, like that of Gruvbox and Nord.
- `kdepanel`: KDE's own floating panel, as it comes with Plasma 6.7.
- `dockpanel`: a bar at the top with the program's menus, and a dock at the bottom that makes way for windows.
- They also say where menus are and whether maximized windows have a title bar, as suits them. A tweak after them wins
  (`retheme gruvbox dockpanel title`), and so do your `always` and your rules in the configuration.
- `always = ["kdepanel"]` has the same panel with every theme.
- The clock of `classicpanel` is as large as the text in menus, whatever font the theme has. It also follows if you load only
  another theme's fonts.
- `retheme list` shows them below the tweaks. If you saved a theme with one of these names, the name stays yours.

**`retheme redo` goes forward again after `retheme undo`**, as many steps as you went back.

- It brings back just what you left, with the changes you had made by hand. Loading another theme ends it.
- If you change something between the two, `redo` goes over it, and the next `undo` brings it back.
- `retheme clean --undo` deletes these steps, too. Until then, the versions of themes they need stay.
- If you have a theme called `redo`, load it with `retheme load redo`.

Fixed:

- `retheme undo` did not bring back a file of yours that a theme's part `extra` had replaced, if it was not among the `extra`
  paths in your own configuration.
- A wallpaper of just one colour came back black, with `undo` and with saved themes, until the next login.

## 0.13.0

**Programs installed as snaps get the theme's icon, too**, such as Firefox in Kubuntu. Their menu entries name a picture of
their own, so icon themes had no say.

- While icons from a theme are loaded, `~/.local/share/applications` has a copy of such an entry that differs only in the icon.
  It is for all places at once: menus, pinned programs, open windows. What you pinned, and your default browser, stay.
- Only programs that the theme has an icon for get one, and entries you changed yourself are never touched.
- Windows that are open keep the old icon in their title bar until you open them again.
- `retheme undo` brings the snap's own icon back. So does choosing other icons in the system's settings, if they have none for it.

## 0.12.0

**Konsole has one profile for all themes, “Retheme”**, in place of one for each that is installed. They all were in its menu
*File → New Tab*.

- The first command after the update takes the old ones out. Profiles of your own stay as they are.
- Open terminals still get a theme's colours at once, in all tabs. Its font comes once you open them again; until now they
  got that, too, if the theme was installed before they were opened.
- Terminals that are open during the update keep their look until you open them again.
- `konsole --profile Nord` and the like don't work any more, as only the theme that is loaded has a profile. The colours of
  each theme are still there to choose from in profiles of your own.

## 0.11.0

- `retheme list` has your themes by where they are from (default themes, other sources, saved, built into retheme), and then by
  category (film, retro, modern, tweaks). `--by category,origin` turns that around; `origin`, `category` and `none` work, too.
- It is also easier to read: the columns are the same in all sections, with an empty line between these.
- `retheme install --list` looks the same way.
- In the configuration, the default themes are `origin = "default"` now, and `retheme remove --default` removes them. They were
  called `builtin`, which still works, but they are not built into retheme any more, and tweaks are.
- `retheme show` says of a tweak where it is from and that it is a tweak, which are two things.

## 0.10.0

**Tweaks: small changes that come with retheme**, to put on top of any theme, as in `retheme win95 topmenu notitle`:

- `notitle` and `title`: whether maximized windows have a title bar.
- `topmenu` and `windowmenu`: programs' menus at the top of the screen, or in their windows.
- `leftbuttons` and `rightbuttons`: the side of the title bar that has close, minimize and maximize.
- `retheme list` shows them below your themes. Nothing needs to be installed, and `retheme notitle` alone keeps the theme you have.
- `always = ["notitle"]` in the configuration has one with every theme; `retheme win95 title` is then an exception.
- If you saved a theme with one of these names, the name stays yours. For new ones, pick another.

## 0.9.0

**The clock in a panel is as large as the text around it**, on every screen, in themes that say how large that is:

- Plasma's clock is the only text that depends on how fine a screen is. The 12 points that make letters of 16 pixels everywhere else
  gave a clock of 24 pixels on a laptop with 142 dots per inch, or one that filled the panel, and pixel fonts looked soft in it.
- Loading a theme now picks the points that come closest on the screen its panel is on. Only whole points are possible, so on
  some screens the clock is still a pixel larger or smaller than the rest.
- If you choose another size in the clock's own settings, that stays until you load a theme, and `save` keeps it.
- After changing the screen or its scale, load the theme again.

## 0.8.0

**Whether maximized windows have a title bar is a part of a theme now**, `look.titlebars.maximized`:

- If you had KWin hide those title bars, they stayed hidden in every theme, also in those with menus in each window,
  where nothing was left to close the window with. Themes can say it now, and `retheme undo` brings your setting back.
- To keep yours whatever the theme, exclude that part in a `[[load]]` rule. For one theme:
  `retheme win95:-look.titlebars.maximized`.
- `save` keeps it with the look. Themes you saved before don't have it and leave it alone, so save yours again if you hide
  title bars.

**Fixed**

- Programs made with GTK could crash when you loaded a theme with menus at the top of the screen after one without:
  xdg-desktop-portal-gtk, which shows file dialogs, and also Edge and Remmina. Plasma has them unload the module for these
  menus, which it doesn't survive. retheme now leaves it in the list, where it does nothing without such a panel. Programs
  that have already lost it can still crash once, until you log in again.

**What works differently**

- The next default themes need this version. `retheme update` gets both; older versions say that they need a newer retheme.
- The same goes for files made with `retheme export` from a look you save with this version.

## 0.7.2

**Fixed**

- `retheme clean` and `retheme remove` no longer take minutes when there are many theme versions. To see which icons
  are still needed, they searched the same icon themes for links again for each version.

## 0.7.1

**Fixed**

- Right after installing a theme with new fonts, the titles of windows were in another font, often a taller one, until you
  logged in again. Now they are right at once, only a little softer in themes with pixel fonts until then.
- Programs that are open while a theme brings new fonts show other ones until you open them again. That can't be
  changed, but retheme tells you now.

## 0.7.0

**The size of icons in Dolphin is a part of its own now**, `look.apps.dolphin`, so you can choose it like any other:

- `retheme gruvbox:-look.apps.dolphin` loads a theme and leaves your size alone. For always, exclude that part in a
  `[[load]]` rule, for all themes or for some.
- `retheme save mysize:look.apps.dolphin` keeps your size as a small theme, to put on top of others or into `always`.
- `show`, `status` and `diff` list it, and `save` keeps what you chose without changing Dolphin's settings.

**What works differently**

- The short name `dolphin` now has two meanings. Write `apps.dolphin` for how Dolphin behaves.
- Files made with `retheme export` may need this version if you chose a size in Dolphin or left that part out. Older
  ones then say that they need a newer retheme.
- `apps.dolphin` no longer has the sizes. Themes you saved with it still bring them back.
- `reset_zoom = false` from 0.6.0 still works: it's the same as a rule that excludes the part for all themes. But then
  the theme's size isn't loaded at all, and if you name parts on the command line, those win over it, as with any
  rule.

## 0.6.0

**What works differently**

- Loading a theme now also undoes the size of icons you chose in Dolphin (with the zoom slider, or for the list of
  places), if the theme has icons and says how large they are. Otherwise your size would win, and the icons
  would not fit the theme's letters. retheme tells you when it does that, and `retheme undo` brings your size back.
  Close Dolphin before: it saves a size you just changed only when its window closes.
- `retheme save` makes your size part of the theme you save, so that it comes back with it.
- To keep your size whatever the theme, for example because you need large icons: `reset_zoom = false` in
  `~/.config/retheme/config.toml`, above the first `[[…]]`.

## 0.5.2

**Fixed**

- The default themes now say how large Dolphin shows icons. This size goes again when you change to a theme without one.
  A size that you have chosen in Dolphin stays, whatever the theme.

## 0.5.1

**Fixed**

- `save` could miss changes to panels, such as their height and position, if Plasma had not written them down yet. That
  takes it up to ten seconds, or until you leave its edit mode. `save` now has it done at once, and leaves the edit mode
  for that. `status` and `diff` see new sizes at once, too.
- After saving a changed panel, `save` said that the panel was from the theme before. It was saved as changed, and only
  uses files of that theme; now it says so.

## 0.5.0

**Exports are complete.** A file made with `retheme export` now has everything the theme uses, so it works on another
distribution, too.

**What works differently**

- Icons, fonts, wallpapers and so on from your system's packages are packed as well, with their licences. For a smaller
  file without them: `retheme export NAME --slim`.
- Files with Alt+Tab styles, KWin effects, KWin scripts or wallpaper plugins need retheme 0.5 to install them. All
  others can still be read by older versions.
- retheme warns if the Kvantum style or a title bar plugin that a theme needs is not installed. Loading goes on.

**New**

- `export` shows how large the big things are, names what has to be installed on the other computer, and which icons,
  fonts and pictures have no licence with them.

**Fixed**

- Splash screens, Alt+Tab styles, GTK themes, KWin effects and scripts, wallpaper plugins and the locked screen's picture
  were missing from exports without a word. For the picture, save your theme once more.
- The fonts of clocks, Kate and VS Code are packed, too.
- A theme with a Kvantum theme from `~/.themes` could not be exported.

## 0.4.0

**What works differently**

- `retheme install` without names only shows which themes there are. To get them all: `retheme install --all`.
- `retheme update` updates retheme itself, too, if pipx installed it from the address in the README. To get this
  version, run `pipx upgrade retheme` once more. `--app` and `--themes` update only one of the two.
- `retheme list` shows the themes on your computer. Those you could install are in `retheme install --list`.

**New**

- `retheme bake NAME` makes a theme independent of those it was built on, so that they can be removed.
  `retheme bake NAME:fonts` does it for some parts.
- `retheme install --load NAME` installs a theme and switches to it.
- `retheme clean --undo` deletes the undo steps, too, and the versions only they needed.
- If `retheme remove` refuses, it says how to do without the theme.

**Fixed**

- Removing a theme could delete icons and fonts that other themes still use, if those had been there
  before. They now stay until nothing uses them. If it happened to you, install one of the other themes again.
- Saving a theme notices more of what it takes from others, such as the picture on a menu button.
- The README said that Plasma 6 is enough. Most themes' title bars need Plasma 6.6.

## 0.3.0

**The themes are no longer part of the program.** They have [a repository of their own](https://github.com/marcojez/retheme-default-themes),
and `retheme install` downloads them. Those you have stay as they are.

**What works differently**

- `retheme install` downloads instead of drawing. Without names it still gets all default themes.
- The themes bring the icons, pointers and fonts they need. Nothing has to be looked for by hand any more,
  except Kvantum.
- To get newer versions of themes, run `retheme update`. An update of the program no longer changes them.
- `origin` in the configuration is a regular expression now, for the address or file a theme came from.
  Rules with `"builtin"`, `"imported"` and `"snapshot"` keep working.
- Themes from files that others made load only `look`, `panels`, `menubar` and `desktop` by themselves.
  For the rest: `retheme NAME:all`, or a rule.
- Installed themes can't be saved over, imported ones included. Use a name of your own.

**New**

- `retheme install ADDRESS` for themes from the web, as `.tar.gz` or `.zip`, with one theme or several.
  `import` is another name for it.
- `retheme install NAME@VERSION` gets an older version of a default theme.
- `retheme export A B --file pack.tar.gz` packs several themes for others to install.
- Before a pack from elsewhere is installed, retheme lists the programs in it and asks.
- `repository` in the configuration: another place for `retheme install NAME` to look.
- Pillow is no longer needed.

## 0.2.0

There are no more snapshots, only themes: the ones that come with retheme, those you save and those you
import. They have parts and versions, and go on top of each other.

**What works differently**

- **The themes bring panels of their own**, with a start button, a dock or a menu bar to match. Pinned
  programs move along. To keep your panels, add a rule to the configuration (the README has it).
- `retheme NAME` loads everything a theme has. What you saved with 0.1 still brings back the same parts
  as before; a rule in the configuration sees to that. New to them are the looks of Kate, VS Code and
  Alt+Tab, which themes change now.
- `retheme save NAME` keeps the look, the panels, the menus' place and the desktop. For everything:
  `retheme save NAME:all`.
- Saving over a theme needs no `--force` any more, as the older version stays.
- Pinned programs and personal settings of widgets no longer come back with panels you saved.

| Before | Now |
|---|---|
| `retheme load mine --only look` | `retheme mine:look` |
| `retheme load mine --all` | `retheme mine:all` |
| `retheme load win95 --panels mine` | `retheme win95 mine:panels` |
| `retheme export mine --only look` | `retheme export mine:look` |
| `retheme delete`, `retheme uninstall` | `retheme remove`, `retheme remove --builtin` |

**New**

- Themes on top of each other: `retheme macintosh win95:icons mine:panels`.
- Versions: `retheme versions mine`, `retheme mine@-1`, and `retheme clean` to delete old ones.
- `retheme status`, `show`, `deps`, `diff` and `check` say what is in a theme, where each part of the
  desktop came from, and what is wrong.
- A configuration, `~/.config/retheme/config.toml`, with every setting explained in it: which parts to
  load and to save, and themes that always go on top. `retheme help` explains the rest, with the tree of
  all parts.
- Menus at the top of the screen, as a part (`menubar`), for `macintosh`, `amiga`, `atari_st` and the DOS
  themes.
- Kate, KWrite, VS Code and VSCodium get the themes' colours and fonts. The lock screen gets their
  wallpaper, and Alt+Tab a fitting style.
- Exported files contain the themes they build on, and older versions come along if needed. Files from
  0.1 can still be imported.
- An updated theme shows at once when you load it; loading another one in between is no longer needed.

What 0.1 kept is taken over the first time you run this version, undo steps included.

## 0.1.0

The first release.

- 29 themes in the manner of old systems and films, each with colours, widgets, title bars, panel,
  fonts and wallpaper.
- Save your own desktop, load it again, and undo any switch.
- Share a saved desktop as one file, with just what it uses.
