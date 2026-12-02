import binascii
import datetime
import importlib.util
import os
import sys
import types
from unittest.mock import MagicMock, patch

os.environ.setdefault("WILL_SECRET_KEY", "test-secret-key")


def _install_missing_dependency_stubs():
    """Install minimal module stubs only when optional runtime deps are absent."""
    if importlib.util.find_spec("clint") is None and "clint" not in sys.modules:
        clint_mod = types.ModuleType("clint")
        textui_mod = types.ModuleType("clint.textui")
        textui_mod.puts = lambda *args, **kwargs: None
        textui_mod.colored = MagicMock()
        textui_mod.indent = MagicMock()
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

    if importlib.util.find_spec("Crypto") is None and "Crypto" not in sys.modules:
        crypto_mod = types.ModuleType("Crypto")
        cipher_mod = types.ModuleType("Crypto.Cipher")
        aes_mod = types.ModuleType("Crypto.Cipher.AES")
        aes_mod.MODE_CBC = 2
        aes_mod.new = MagicMock()
        cipher_mod.AES = aes_mod
        crypto_mod.Cipher = cipher_mod
        sys.modules["Crypto"] = crypto_mod
        sys.modules["Crypto.Cipher"] = cipher_mod
        sys.modules["Crypto.Cipher.AES"] = aes_mod

    for missing_pkg in (
        "imp",
        "bottle",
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

from will import settings  # noqa: E402

if not hasattr(settings, "SECRET_KEY"):
    settings.SECRET_KEY = "test-secret-key"

from will.backends.encryption.aes import AESEncryption  # noqa: E402


# Python 2 protocol-2 dill/pickle payload containing a nested protocol-2 pickle
# as a 8-bit str starting with 0x80 (the exact pattern produced by StorageMixin).
PY2_NESTED_PICKLE_BYTES = b"\x80\x02U\x06\x80\x02}q\x00.q\x01."
# Python 2 protocol-2 pickle for datetime.datetime(2021, 4, 7, 12, 30).
PY2_DATETIME_PICKLE_BYTES = (
    b"\x80\x02cdatetime\ndatetime\nq\x00U\n\x07\xe5\x04\x07\x0c\x1e\x00\x00\x00\x00q\x01\x85q\x02Rq\x03."
)


def _make_encrypted_payload(raw_pickle_bytes):
    b64_payload = binascii.b2a_base64(raw_pickle_bytes).strip()
    padded = b64_payload + (b"~" * ((16 - len(b64_payload) % 16) % 16 or 16))
    iv = b"0123456789abcdef"
    wire = iv + b"/" + binascii.b2a_base64(padded).strip()
    return wire, padded


def test_decrypt_from_b64_python2_nested_pickle_bytes():
    wire, padded = _make_encrypted_payload(PY2_NESTED_PICKLE_BYTES)
    mock_cipher = MagicMock()
    mock_cipher.decrypt.return_value = padded

    with patch("will.backends.encryption.aes.AES.new", return_value=mock_cipher):
        result = AESEncryption.decrypt_from_b64(wire)

    assert result == b"\x80\x02}q\x00."


def test_decrypt_from_b64_python2_datetime_pickle():
    wire, padded = _make_encrypted_payload(PY2_DATETIME_PICKLE_BYTES)
    mock_cipher = MagicMock()
    mock_cipher.decrypt.return_value = padded

    with patch("will.backends.encryption.aes.AES.new", return_value=mock_cipher):
        result = AESEncryption.decrypt_from_b64(wire)

    assert result == datetime.datetime(2021, 4, 7, 12, 30)


def test_decrypt_from_b64_unencrypted_python2_migration():
    unencrypted_b64 = binascii.b2a_base64(PY2_NESTED_PICKLE_BYTES).strip()
    result = AESEncryption.decrypt_from_b64(unencrypted_b64)
    assert result == b"\x80\x02}q\x00."


def test_decrypt_from_b64_python3_roundtrip_str_and_bytes():
    import dill

    payload = {"greeting": "hello", "raw": b"\x80\x02"}
    wire, padded = _make_encrypted_payload(dill.dumps(payload, -1))
    mock_cipher = MagicMock()
    mock_cipher.decrypt.return_value = padded

    with patch("will.backends.encryption.aes.AES.new", return_value=mock_cipher):
        result_bytes = AESEncryption.decrypt_from_b64(wire)
        result_str = AESEncryption.decrypt_from_b64(wire.decode("utf-8"))

    assert result_bytes == payload
    assert result_str == payload
