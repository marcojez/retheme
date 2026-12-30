import re
import tomllib

import pytest

from retheme import cli, config, source, store
from retheme.parts import PARTS, expand


def test_the_default_file_changes_nothing(home):
    assert config.parse(config.default()) == config.Config()
    assert config.read() == config.Config() and not config.file().exists()


def test_every_part_is_explained_in_it(home):
    text = config.default()
    for part in PARTS.values():
        assert re.search(rf"^# +{part.name.rpartition('.')[2]} +{re.escape(part.about)}$", text, re.M)
    assert max(map(len, text.splitlines())) < 100


def test_every_example_in_it_works(home):
    """Without their #, the defaults and each example are a valid configuration."""
    text = config.default()
    defaults = [line[1:] for line in text.splitlines() if re.match(r"#\w", line)]
    assert defaults == ["always = []", "extra = []", "reset_zoom = true", f'repository = "{source.REPOSITORY}"']
    config.parse("\n".join(defaults))
    examples = [line[6:] for line in text.splitlines()
                if re.match(r"#     (\[\[|\w+ = )", line)]  # fmt: skip
    assert len(examples) > 15
    parsed = config.parse("\n".join(examples))
    assert len(parsed.load) == 7 and len(parsed.save) == 2 and parsed.always and parsed.extra


def test_rules_apply_from_top_to_bottom():
    settings = config.parse("""
        [[load]]
        exclude = ["look.wallpaper"]
        [[load]]
        themes = "mine|yours"
        include = ["fonts", "panels"]
        [[load]]
        themes = "mine"
        exclude = ["fixed"]
        [[load]]
        origin = "imported"
        include = ["all"]
    """)
    assert "look.wallpaper" not in settings.chosen("load", "other", "snapshot", PARTS)
    assert len(settings.chosen("load", "other", "snapshot", PARTS)) == len(PARTS) - 1
    assert settings.chosen("load", "mine", "snapshot", PARTS) == [
        "look.fonts.interface", "look.fonts.titles", "panels"]  # fmt: skip
    assert settings.chosen("load", "mine10", "snapshot", ["panels"]) == ["panels"]
    assert settings.chosen("load", "mine", "imported", PARTS) == list(PARTS)


def test_what_is_saved():
    usual = config.Config().chosen("save", "x", "snapshot", PARTS)
    assert set(usual) == set(expand(["look", "panels", "menubar", "desktop"]))
    settings = config.parse('[[save]]\nthemes = "backup.*"\ninclude = ["all"]\n')
    assert settings.chosen("save", "backup1", "snapshot", PARTS) == list(PARTS)
    assert settings.chosen("save", "x", "snapshot", PARTS) == usual


@pytest.mark.parametrize(("text", "why"), [
    ("always = 1", "must be a list"),
    ("allways = []", "no setting called “allways”"),
    ("[load]\nthemes = 'x'", "double brackets"),
    ("[[load]]\nthemes = '['", "number 1: themes = '\\['"),
    ("[[load]]\n[[load]]\nexclude = ['nothing']", "number 2: no part called “nothing”"),
    ("[[save]]\norigin = '('", "number 1: origin = '\\('"),
    ("repository = 'here'", "repository must be an address"),
    ("[[save]]\npart = []", "no setting called “part”"),
    ("always = [", "config.toml"),
])  # fmt: skip
def test_mistakes_stop_everything(home, text, why):
    config.file().parent.mkdir(parents=True)
    config.file().write_text(text)
    with pytest.raises(SystemExit, match=why):
        cli.main(["save", "x"])
    assert store.names() == []


def test_the_file_is_written_once(home, capsys):
    cli.main(["save", "x"])
    assert config.file().read_text() == config.default() and "Wrote" in capsys.readouterr().out
    config.file().write_text("# mine\n")
    cli.main(["save", "y"])
    assert config.file().read_text() == "# mine\n" and "Wrote" not in capsys.readouterr().out
    cli.main(["config", "--default"])
    assert capsys.readouterr().out == config.default()


def test_a_rule_for_what_retheme_0_1_saved(home):
    config.keep_loading(["a.b+c", "my desk"])
    assert tomllib.loads(config.file().read_text())["load"][0]["include"] == [
        "look", "panels", "menubar", "desktop"]  # fmt: skip
    settings = config.read()
    for name in ("a.b+c", "my desk"):
        assert settings.matching("load", name, "snapshot")
    assert not settings.matching("load", "aXb+c", "snapshot")
    config.file().write_text("# mine\n[[save]]\ninclude = ['look']")
    config.keep_loading(["z"])
    assert config.read().save and config.read().load[0].themes == "z"
