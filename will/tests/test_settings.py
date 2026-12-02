import importlib.util
import sys
import types
from unittest.mock import MagicMock


def _install_missing_dependency_stubs():
    """Install minimal module stubs only when optional runtime deps are absent."""
    if importlib.util.find_spec("clint") is None and "clint" not in sys.modules:
        clint_mod = types.ModuleType("clint")
        textui_mod = types.ModuleType("clint.textui")
        textui_mod.puts = lambda *args, **kwargs: None
        textui_mod.colored = MagicMock()
        textui_mod.indent = MagicMock()
        textui_mod.indent.return_value.__enter__ = MagicMock()
        textui_mod.indent.return_value.__exit__ = MagicMock(return_value=False)
        clint_mod.textui = textui_mod
        sys.modules["clint"] = clint_mod
        sys.modules["clint.textui"] = textui_mod

    if importlib.util.find_spec("six") is None and "six" not in sys.modules:
        import html.parser
        import urllib.parse

        six_mod = types.ModuleType("six")
        moves_mod = types.ModuleType("six.moves")
        moves_mod.html_parser = html.parser
        moves_mod.urllib = types.ModuleType("six.moves.urllib")
        moves_mod.urllib.parse = urllib.parse
        moves_mod.input = input
        six_mod.moves = moves_mod
        sys.modules["six"] = six_mod
        sys.modules["six.moves"] = moves_mod
        sys.modules["six.moves.urllib"] = moves_mod.urllib


_install_missing_dependency_stubs()

from will import settings  # noqa: E402


def test_import_settings_private_hipchat_server_without_legacy_username(monkeypatch):
    monkeypatch.setenv("WILL_HIPCHAT_SERVER", "hipchat.ourcompany.com")
    monkeypatch.setenv(
        "WILL_HIPCHAT_USERNAME", "123_456@chat.btf.hipchat.com"
    )
    monkeypatch.delenv("WILL_USERNAME", raising=False)

    settings.import_settings(quiet=True)

    assert settings.HIPCHAT_SERVER == "hipchat.ourcompany.com"
    assert settings.HIPCHAT_USERNAME == "123_456@chat.btf.hipchat.com"


def test_import_settings_private_hipchat_server_only(monkeypatch):
    monkeypatch.setenv("WILL_HIPCHAT_SERVER", "hipchat.ourcompany.com")
    monkeypatch.delenv("WILL_USERNAME", raising=False)
    monkeypatch.delenv("WILL_HIPCHAT_USERNAME", raising=False)

    settings.import_settings(quiet=True)

    assert settings.HIPCHAT_SERVER == "hipchat.ourcompany.com"


def test_import_settings_private_hipchat_server_with_legacy_username(monkeypatch):
    monkeypatch.setenv("WILL_HIPCHAT_SERVER", "hipchat.ourcompany.com")
    monkeypatch.setenv("WILL_USERNAME", "123_456@chat.btf.hipchat.com")
    monkeypatch.delenv("WILL_HIPCHAT_USERNAME", raising=False)

    settings.import_settings(quiet=True)

    assert settings.HIPCHAT_SERVER == "hipchat.ourcompany.com"
    assert settings.HIPCHAT_USERNAME == "123_456@hipchat.ourcompany.com"


def test_import_settings_default_hipchat_server(monkeypatch):
    monkeypatch.delenv("WILL_HIPCHAT_SERVER", raising=False)
    monkeypatch.delenv("WILL_USERNAME", raising=False)

    settings.import_settings(quiet=True)

    assert settings.HIPCHAT_SERVER == "api.hipchat.com"
