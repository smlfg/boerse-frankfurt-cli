import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ux_check import _is_credential_env  # noqa: E402


def test_tool_prefix_with_pass_is_no_credential():
    # lieferengpass-cli 01.12.: LIEFERENGPASS_* enthält "PASS" nur im Toolnamen
    for name in ("LIEFERENGPASS_BASE_URL", "LIEFERENGPASS_CACHE_DIR", "LIEFERENGPASS_HEUTE"):
        assert not _is_credential_env(name, "lieferengpass")


def test_real_credentials_behind_tool_prefix_still_hit():
    assert _is_credential_env("LIEFERENGPASS_PASSWORD", "lieferengpass")
    assert _is_credential_env("LIEFERENGPASS_TOKEN", "lieferengpass")
    assert _is_credential_env("LIEFERENGPASS_CLI_USER", "lieferengpass")
    assert _is_credential_env("MAILBOX_USER", "mailbox")


def test_other_tools_unchanged():
    assert _is_credential_env("ILIAS_PASSWORD", "ilias")
    assert _is_credential_env("LIEFERENGPASS_BASE_URL", "ilias")
    assert _is_credential_env("PASSWORD", "")
    assert not _is_credential_env("ILIAS_BASE_URL", "ilias")

