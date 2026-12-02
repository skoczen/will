import importlib.util
import sys
import threading
import types
from unittest.mock import MagicMock, patch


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

    for missing_pkg in (
        "imp",
        "bottle",
        "Crypto",
        "Crypto.Cipher",
        "Crypto.Cipher.AES",
        "natural",
        "natural.date",
        "apscheduler",
        "apscheduler.scheduler",
        "apscheduler.triggers",
        "apscheduler.triggers.cron",
        "fuzzywuzzy",
        "fuzzywuzzy.fuzz",
        "parsedatetime",
        "parsedatetime.parsedatetime",
        "slack_sdk",
        "slack_sdk.errors",
        "slack_sdk.rtm_v2",
        "slack_sdk.web",
        "sleekxmpp",
        "sleekxmpp.exceptions",
        "rocketchat_API",
        "rocketchat_API.rocketchat",
        "markdown",
        "html2text",
        "redis",
        "zmq",
    ):
        root_pkg = missing_pkg.split(".")[0]
        root_missing = (
            getattr(sys.modules[root_pkg], "__spec__", None) is None
            if root_pkg in sys.modules
            else importlib.util.find_spec(root_pkg) is None
        )
        if missing_pkg not in sys.modules and root_missing:
            mod = MagicMock()
            mod.__spec__ = None
            mod.__path__ = []
            sys.modules[missing_pkg] = mod


_install_missing_dependency_stubs()

from will import main as will_main  # noqa: E402
from will import settings  # noqa: E402
from will.utils import Bunch  # noqa: E402


def _make_event(event_type, event_hash, data=None):
    return Bunch(
        type=event_type,
        original_incoming_event_hash=event_hash,
        data=data if data is not None else Bunch(original_incoming_event=Bunch()),
        update=lambda d: None,
    )


def _run_event_handler_for_events(events, monkeypatch):
    monkeypatch.setattr(settings, "ANALYZE_BACKENDS", ["b1", "b2"])
    monkeypatch.setattr(settings, "GENERATION_BACKENDS", ["g1", "g2"])
    monkeypatch.setattr(settings, "ANALYSIS_TIMEOUT_MS", -1000, raising=False)
    monkeypatch.setattr(settings, "GENERATION_TIMEOUT_MS", -1000, raising=False)

    bot = will_main.WillBot.__new__(will_main.WillBot)
    bot.execution_backends = [MagicMock()]
    bot.pubsub = MagicMock()
    bot.sleep_for_event_loop = MagicMock()

    done = threading.Event()
    iterator = iter(events)

    def get_message():
        try:
            return next(iterator)
        except StopIteration:
            done.set()
            raise KeyboardInterrupt() from None

    bot.pubsub.get_message.side_effect = get_message

    def run_handler():
        try:
            bot.bootstrap_event_handler()
        except KeyboardInterrupt:
            pass

    with patch("will.main.logging.exception") as mock_log_exception:
        thread = threading.Thread(target=run_handler, daemon=True)
        thread.start()
        assert done.wait(timeout=2.0)
        thread.join(timeout=0.5)
        return bot, mock_log_exception


def test_bootstrap_event_handler_ignores_late_analysis_complete(monkeypatch):
    event_hash = "00f04bb65c242e552e2845c9584ae105"
    incoming = _make_event("message.incoming", event_hash)
    analysis_1 = _make_event("analysis.complete", event_hash, data={"k": "v"})
    analysis_2 = _make_event("analysis.complete", event_hash, data={"k": "v2"})

    bot, mock_log_exception = _run_event_handler_for_events(
        [incoming, analysis_1, analysis_2], monkeypatch
    )

    assert not mock_log_exception.called
    bot.pubsub.publish.assert_any_call(
        "generation.start", incoming, reference_message=incoming
    )


def test_bootstrap_event_handler_ignores_late_generation_complete(monkeypatch):
    event_hash = "2222133a0822e2468c40f3708f25c35f"
    incoming = _make_event("message.incoming", event_hash)
    analysis_1 = _make_event("analysis.complete", event_hash, data={"k": "v"})
    gen_1 = _make_event("generation.complete", event_hash, data=[{"opt": 1}])
    gen_2 = _make_event("generation.complete", event_hash, data=[{"opt": 2}])

    bot, mock_log_exception = _run_event_handler_for_events(
        [incoming, analysis_1, gen_1, gen_2], monkeypatch
    )

    assert not mock_log_exception.called
    assert bot.execution_backends[0].handle_execution.call_count == 1


def test_bootstrap_event_handler_ignores_uncached_complete_events(monkeypatch):
    unknown_analysis = _make_event("analysis.complete", "missing_hash", data={})
    unknown_gen = _make_event("generation.complete", "missing_hash", data=[])

    _, mock_log_exception = _run_event_handler_for_events(
        [unknown_analysis, unknown_gen], monkeypatch
    )

    assert not mock_log_exception.called
