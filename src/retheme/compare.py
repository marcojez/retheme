"""How two themes differ, and what is wrong with one."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from retheme import choose, config, paths, source, state, store
from retheme.layers import Change, Content, Layer, Ref, image_file
from retheme.parts import APPLETS, PARTS, within
from retheme.store import Trouble, count

#: where a theme's files in KDE's folders belong
ASSETS = (
    ("data/color-schemes/", "look.colors"), ("data/plasma/look-and-feel/", "look.colors"),
    ("config/Kvantum/", "look.controls"), ("data/aurorae/", "look.titlebars.style"),
    ("data/kwin/", "look.titlebars.style"), ("data/plasma/desktoptheme/", "look.panelstyle"),
    ("data/wallpapers/", "look.wallpaper"), ("data/konsole/", "look.apps.konsole"),
    ("data/org.kde.syntax-highlighting/", "look.apps.kate"),
    ("data/fonts/", "look.fonts"), ("config/fontconfig/", "look.fonts"),
)  # fmt: skip
_VERSIONED = re.compile(rf"(Retheme\w*(?:-[a-z]\w*)?|org\.retheme\.\w+)"
                        rf"-(?:{paths.VERSION}|[0-9a-f]{{{paths.SHORT}}})(?![0-9a-f])")  # fmt: skip


#: a baked theme's files for Konsole, which have no version
_TERMINAL = re.compile(r"(Retheme-[\w-]+?)-[0-9a-f]{8}(?=\.(?:profile|colorscheme))")


def unversioned(text: str) -> str:
    """Names of retheme's files without their version."""
    return _TERMINAL.sub(r"\1", _VERSIONED.sub(r"\1", text))


def _flat(content: Content) -> dict[tuple[str, str, str], str]:
    """Everything in a part as (file, group, key) -> text."""
    out = {(f, unversioned(g), unversioned(k)): unversioned(v or "") for f, gs in
           content.settings.items() for g, ks in gs.items() for k, v in ks.items()}  # fmt: skip
    out |= {("file", "", name): digest or "" for name, digest in content.files.items()}
    for kind, widgets in content.personal.items():
        out |= {(kind, g, k): v or "" for g, ks in widgets.items() for k, v in ks.items()}
    for w in content.wallpapers:
        picture = str(image_file(w) or w.plugin)
        out["wallpaper", "", f"screen {w.screen}"] = unversioned(picture)
        if w.copy:
            out["picture", "", f"screen {w.screen}"] = content.pictures.get(w.copy, "")
    for name in (n for n in content.pictures if n.startswith("lockscreen")):
        out["picture", "", "locked screen"] = content.pictures[name]
    if content.package:
        out["kdedefaults/package", "", ""] = unversioned(content.package)
    return out


def _brought(content: Content, part: str) -> dict[tuple[str, str, str], str]:
    """The files in KDE's folders that belong to the part, as far as retheme made them."""
    out = {}
    for ref in map(Ref.parse, content.uses):
        for name, digest in getattr(store.get(ref), "assets", {}).items():
            if any(name.startswith(top) and within(part, p) for top, p in ASSETS):
                out["file", "", unversioned(name)] = digest
    return out


def differences(old: Layer, new: Layer) -> dict[str, list[Change]]:
    """What differs in each part (both followed). A part only one of them has: an empty list."""
    out: dict[str, list[Change]] = {}
    for part in PARTS:
        a, b = old.parts.get(part), new.parts.get(part)
        if a is None and b is None:
            continue
        if a is None or b is None:
            out[part] = []
            continue
        was, is_ = _flat(a) | _brought(a, part), _flat(b) | _brought(b, part)
        changes = [Change(*key, was.get(key), is_.get(key), part) for key in {**was, **is_}
                   if was.get(key) != is_.get(key)]  # fmt: skip
        if changes:
            out[part] = changes
    return out


# ------------------------------------------------------------------ what is wrong


def troubles(v: Layer, have: dict | None = None) -> list[Trouble]:
    """Everything that is not as it should be about a stored version."""
    out = []
    broken = store.damage(v)
    if broken:
        repair = f"retheme install {v.name}" if source.is_default(v.origin) else "install or save it again"
        out.append(Trouble("error", "", f"{count(len(broken), 'file')} damaged: {broken[0]}"
                           + (", …" if len(broken) > 1 else ""),
                           f"retheme remove {v.ref.short} --force, then {repair}"))  # fmt: skip
    whole, more = store.follow(v)
    out += more + store.missing(whole, have)
    gone = {t.text.partition(" is gone")[0] for t in more}
    for ref, parts in store.links(v).items():
        top = store.newest(ref.name)
        if top and top.hash != ref.hash and ref.name != v.name and ref.short not in gone:
            names = ",".join(p.strip() for p in parts)
            out.append(Trouble("note", parts[0], f"{ref.short} is not the newest {ref.name}",
                               f"to use {top.ref.short}: retheme {v.name} {ref.name}:{names}, "
                               f"then retheme save {v.name}"))  # fmt: skip
    layout = whole.parts["panels"].settings.get(APPLETS, {}) if "panels" in whole.parts else {}
    icons = sum(k.get("plugin") == "org.kde.plasma.icon" for k in layout.values())
    if icons:
        out.append(Trouble("note", "panels", f"{count(icons, 'icon')} of single programs on a "
                           "panel: part of the layout, not of launchers"))  # fmt: skip
    return out


def configuration() -> Iterator[Trouble]:
    """What is wrong with the configuration."""
    try:
        settings = config.read()
    except config.ConfigError as error:
        yield Trouble("error", "", str(error), "see: retheme help config")
        return
    where = f"in {config.file()}"
    for text in settings.always:
        try:
            found = choose.choose(text, settings)
        except choose.ChoiceError as error:
            yield Trouble("error", "", f"always: {error}", where)
            continue
        yield from (Trouble(t.kind, t.part, f"always, {text}: {t.text}", t.advice)
                    for t in found.trouble)  # fmt: skip
    themes = [v for name in store.names() if (v := store.newest(name))]
    for rule in settings.load:
        if not any(rule.matches(v.name, v.origin) for v in themes):
            yield Trouble("warning", "", f"{rule} matches none of your themes", where)
    for name in config.extra_paths():
        if not paths.place(name).exists():
            yield Trouble("note", "", f"extra: {paths.place(name)} is not there", where)


# ------------------------------------------------------------------ what can go


def unneeded(always: Iterable[Ref], undo: bool = True) -> list[Layer]:
    """Versions that are neither the newest nor needed by anything. ``undo``: the steps of undo and redo count."""
    roots = {*map(Ref.parse, state.loaded().values()), *always}
    for _, folder in state.steps() if undo else ():
        roots |= set(store.links(Layer.load(folder)))
    everything = list(store.every())
    roots |= {v.ref for name in store.names() if (v := store.newest(name))}
    keep = store.closure(roots)
    return [v for v in everything if v.ref not in keep]


def always_refs(settings: config.Config) -> list[Ref]:
    """The versions that go on top of everything."""
    out = []
    for text in settings.always:
        name, version, _ = choose.split(text)
        try:
            out.append(choose.find(name, version).ref)
        except choose.ChoiceError:
            pass
    return out

