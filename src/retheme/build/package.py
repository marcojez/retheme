"""The Global Theme package, and the settings a theme consists of."""

from __future__ import annotations

import hashlib
import json

from retheme import LICENCE
from retheme.build import colorscheme
from retheme.theme import Theme, themes

SPLASH = "org.kde.breeze.desktop"


def defaults(t: Theme) -> dict[str, dict[str, dict[str, str]]]:
    """What the Global Theme selects, by file and group: Plasma keeps these in
    ``~/.config/kdedefaults``."""
    return {
        "kcminputrc": {"Mouse": {"cursorTheme": t.recipe.cursors}},
        "kdeglobals": {
            "General": {"ColorScheme": t.scheme},
            "Icons": {"Theme": t.recipe.icons},
            "KDE": {"widgetStyle": "kvantum"},
        },
        "ksplashrc": {"KSplash": {"Engine": "KSplashQML", "Theme": SPLASH}},
        "kwinrc": {
            "org.kde.kdecoration2": {
                "NoPlugin": "false",
                "library": "org.kde.kwin.aurorae.v2",
                "theme": f"__aurorae__svg__{t.asset}",
            }
        },
        "plasmarc": {"Theme": {"name": t.asset}},
    }


def settings(t: Theme) -> dict[str, dict[str, dict[str, str | None]]]:
    """Everything the theme sets in ``~/.config``, by file and group (None: removed)."""
    scheme = colorscheme.text(t)
    ui, fixed, title = (f.kde() for f in (t.recipe.ui, t.recipe.mono, t.recipe.title))
    colours = {k: v for k, v in colorscheme.groups(t).items() if k.startswith("Color")}
    wm = colorscheme.groups(t)["WM"]
    out: dict[str, dict[str, dict[str, str | None]]] = {
        "kdeglobals": {
            **colours,
            "General": {
                "ColorScheme": t.scheme,
                "ColorSchemeHash": hashlib.sha1(scheme.encode()).hexdigest(),
                # an accent taken from the wallpaper would recolour the theme
                "accentColorFromWallpaper": "false", "AccentColor": None,
                "font": ui, "menuFont": ui, "toolBarFont": ui, "fixed": fixed,
                "smallestReadableFont": ui if t.recipe.ui.pixels else smaller(t),
            },
            "KDE": {"LookAndFeelPackage": t.package, "widgetStyle": "kvantum", "contrast": "4"},
            "Icons": {"Theme": t.recipe.icons},
            "WM": {**wm, "activeFont": title},
        },
        "kcminputrc": {"Mouse": {"cursorTheme": t.recipe.cursors}},
        "kwinrc": {
            "org.kde.kdecoration2": {
                "library": "org.kde.kwin.aurorae.v2",
                "theme": f"__aurorae__svg__{t.asset}",
                "ButtonsOnLeft": t.recipe.buttons[0], "ButtonsOnRight": t.recipe.buttons[1],
                "NoPlugin": "false",
                "BorderSize": "Normal", "BorderSizeAuto": "false",
            }
        },
        "plasmarc": {"Theme": {"name": t.asset}},
        "ksplashrc": {"KSplash": {"Engine": "KSplashQML", "Theme": SPLASH}},
        "Kvantum/kvantum.kvconfig": {
            "General": {"theme": t.asset},
            # the keys are the themes' names: remove the previous one's
            "Applications": {other.dolphin: "dolphin" if other.id == t.id else None
                             for other in themes().values()},
        },
        "konsolerc": {"Desktop Entry": {"DefaultProfile": f"{t.asset}.profile"}},
    }  # fmt: skip
    for name, groups in defaults(t).items():
        out[f"kdedefaults/{name}"] = groups
    return out


def smaller(t: Theme) -> str:
    from dataclasses import replace

    return replace(t.recipe.ui, points=t.recipe.ui.points - 2).kde()


def build(t: Theme) -> dict[str, str]:
    """The Global Theme's files (no panel layout: retheme never touches the panels)."""
    about = {
        "Authors": [{"Name": "retheme"}], "Category": "",
        "Description": t.source_title, "Id": t.package, "License": LICENCE,
        "Name": t.name, "Version": "1.0", "Website": "",
    }  # fmt: skip
    meta = {"KPackageStructure": "Plasma/LookAndFeel", "KPlugin": about, "X-Plasma-APIVersion": "2"}
    lines = []
    for file, groups in defaults(t).items():
        for group, keys in groups.items():
            lines.append(f"[{file}][{group}]\n" + "".join(f"{k}={v}\n" for k, v in keys.items()))
    return {"metadata.json": json.dumps(meta, indent=4) + "\n", "contents/defaults":
            "\n".join(lines)}  # fmt: skip
