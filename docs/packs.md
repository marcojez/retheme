# Theme packs

How themes get from one computer to another, and from the web to yours. What a theme is, and how it is
loaded, is in [layers.md](layers.md).

## In short

- retheme comes **without themes**. They are in **packs**: files with one theme or several, and the icons
  and fonts these use.
- `retheme install` gets packs by name, from an address or from a file. It loads a theme only with `--load`.
- Plain names mean the packs of [retheme-default-themes](https://github.com/marcojez/retheme-default-themes).
- Every theme knows its **origin**: where it was installed from, `snapshot` if you saved it, or `retheme` if it is
  built into it, as some [tweaks](layers.md#tweaks) are.
- Themes you installed are read-only. Save your changes under a name of your own.

## Installing

| Command | Does |
|---|---|
| `retheme install` | only shows the default themes there are, and that a name is missing |
| `retheme install --list` | shows them, with sizes and what is new; `--json` for scripts |
| `retheme install --all` | gets all that are missing or have a newer version |
| `retheme install macintosh` | that one; `macintosh@4c35` gets a certain version |
| `retheme install https://example.org/cool.zip` | all themes in that pack |
| `retheme install ./cool.tar.gz` | the same from a file |
| `retheme install --load A B` | gets them, and loads them on top of each other like `retheme A B` |
| `retheme update` | gets a newer retheme, then newer versions of the themes you have, where each came from |
| `retheme update --app`, `--themes` | only one of the two |
| `retheme update macintosh` | only that theme |

- `import` is another name for `install`, as the counterpart of `export`.
- Only `install` and `update` use the network, and only when you run them.
- What is here already is not downloaded again, nor replaced. Icons and fonts that the system has are not
  added.
- `--load` does not go with `--all`, nor with a pack of several themes, as it is not clear which to load.
- retheme updates itself only if pipx installed it from the address in the README, and asks pipx to do it. A
  copy that runs from a folder is never touched. The new program then updates the themes, as they may need it.
- `--name` gives a theme another name if there is one called the same from somewhere else.

## Origins

| Origin | Theme |
|---|---|
| `snapshot` | saved here |
| `https://…/macintosh.tar.gz` | installed from that address |
| `file:cool.tar.gz` | installed from a file; without its folder, which may say who you are |

In the configuration, `origin` is a regular expression for all of it, like `themes`:

```toml
[[load]]
origin = 'https://example\.org/.*'
include = ["look.colors"]

[[load]]
origin = '.+:.+'             # everything you did not save yourself
exclude = ["panels"]
```

Two words are short for the others: `default` for the default themes, `imported` for those from anywhere else. Until
0.10, the first was `builtin`, which still works.

The origin is where *you* got a theme, never what the pack claims. A theme that comes along because
another depends on it has the origin of the pack it was in. It is not part of a version's hash, so the
same theme from two places is one version, and saved themes keep what they depend on.

## Trust

A theme can contain programs: title bars and widgets in QML, KWin scripts and effects, tools of Kate, a Konsole profile
that starts something. It can also have
parts that do more than change the look: keyboard shortcuts, settings of programs, files in your home
folder (`extra`). So, for packs that are not from the default repository:

- `install` lists the programs and such parts, and asks, or needs `--yes`. A pack without either is
  installed without a question.
- A plain `retheme cool` loads only `look`, `panels`, `menubar` and `desktop`, and says what it left out.
  `retheme cool:all` or a rule in the configuration loads the rest.
- An address without encryption (`http:`) gets a warning, as anyone on the way could change the pack.

Only the *releases* of the default repository are trusted, not its whole address: GitHub also keeps files
there that anyone can add, from forks and in issues.

For all packs: every version's hash is checked against its content; a pack can only write to the folders
for themes, icons and fonts, and never replaces a file that is there.

## The pack file

A `.tar.gz` or `.zip`:

```
retheme.json            what is in it
themes/NAME/HASH/       the themes, and versions of others that they depend on
assets/data/icons/…     icons, pointers and fonts, by portable name
```

`retheme.json`:

| Field | |
|---|---|
| `format` | 3; packs with one theme are written as 2, which 0.2 can read, those with additions for KWin or wallpaper plugins as 4, which needs 0.5, and those with a theme that has the part `look.apps.dolphin` stored on its own, or says that it lacks it, as 5, which needs 0.7, and those with a theme that has `look.titlebars.maximized` stored on its own as 6, which needs 0.8 |
| `main` | the themes to install, as `NAME@HASH` |
| `themes` | versions that come along because those depend on them |
| `assets` | what to add to the home folder |
| `elsewhere` | what they need from the system's packages, in words |

- All of it may be one folder down, as in the archives GitHub makes of a repository. So a repository can
  hold a pack, unpacked.
- `retheme export a b --file pack.tar.gz` makes one. Links in icon themes are kept; many programs that make
  `.zip` files drop them, so `.tar.gz` is better for icons.
- Icons and fonts a pack brought are noted, and removed when no theme, no undo step and not the desktop itself
  uses them any more.

## What `export` packs

Everything a theme uses, as far as it can work elsewhere:

| | From the home folder | From the system's packages |
|---|---|---|
| Icons, pointers, fonts, colours, Plasma styles, title bars, Kvantum and GTK themes, splash screens, panel widgets, wallpapers | yes | yes, not with `--slim` |
| Alt+Tab styles, KWin effects and scripts, wallpaper plugins | yes | yes, not with `--slim` |
| What comes with Plasma: Breeze, Adwaita, KWin's own effects | | no |
| Compiled programs: the Kvantum style, other widget styles, title bar plugins, some widgets | | no, only named |
| The pictures of a slide show | no | no |

- Effects and scripts belong to the part `windows`, so they are only in it if that was saved.
- Something from `/usr/share` goes to the same place in the home folder. A font gets a folder named after it.
- The user's own picture on the desktop or the locked screen is kept in the theme itself when it is saved.
- A wallpaper keeps its address in the theme. If nothing is there, retheme looks in the wallpaper folders for the name
  that `paths.picture` makes of the address.
- The licence files of packages go into the folder of what they are for, as `LICENSE-PACKAGE`. Next to single files
  they are only in the pack. `export` names icons, fonts and pictures for which it finds none.
- On arrival, what this computer or its system has is left out.

## The default repository

Each release has one pack for each theme and an `index.json`:

```
https://github.com/marcojez/retheme-default-themes/releases/latest/download/macintosh.tar.gz
https://github.com/marcojez/retheme-default-themes/releases/latest/download/index.json
```

GitHub makes `latest` point to the newest release. Its archives of tags (`archive/refs/tags/…`) would have
the whole repository in them, not one theme.

`index.json` lists for each theme its title, version, size and SHA-256, and where its older versions are.
`retheme install` reads it to know what is new, and to show what there is. The setting `repository` in
the configuration names another place with an `index.json`.

- Releases are named by date. A theme that did not change has the same file in the next one.
- GitHub builds and publishes the packs from the repository, not somebody's computer. Published files cannot
  be changed later (immutable releases).
- The programs that draw the themes are there, too. They use retheme for the format of themes and packs.

## Coming from 0.2

- Installed themes stay as they are, with the same hashes. Their origin becomes the default repository, so
  `retheme update` finds newer versions.
- `retheme install` downloads instead of drawing; since 0.4, all of them come with `--all`. retheme no longer needs
  Pillow.
- Rules with `origin = "builtin"` and files exported by 0.1 and 0.2 keep working.
- `retheme remove --default` removes the default themes. (It was `--builtin`, which still works.)
