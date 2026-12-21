import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))
import ux_check  # noqa: E402
from ux_check import _is_contact_only_env  # noqa: E402


def test_contact_only_names():
    # tevis-cli 07.12.: TEVIS_EMAIL ist Kontaktfeld fürs Buchungsformular, kein Zugang
    assert _is_contact_only_env("TEVIS_EMAIL", "tevis")
    assert _is_contact_only_env("TEVIS_CONTACT_MAIL", "tevis")
    assert not _is_contact_only_env("TEVIS_PASSWORD", "tevis")
    assert not _is_contact_only_env("TEVIS_LOGIN_EMAIL", "tevis")
    assert not _is_contact_only_env("TEVIS_EMAIL_PASSWORD", "tevis")
    assert not _is_contact_only_env("TEVIS_USER", "tevis")
    assert not _is_contact_only_env("MAILBOX_USER", "mailbox")


def _ux02(tmp_path, code, subcommands=()):
    (tmp_path / "src" / "t").mkdir(parents=True)
    (tmp_path / "src" / "t" / "x.py").write_text(code, encoding="utf-8")
    rows = {}
    ctx = SimpleNamespace(repo=tmp_path, tool="tevis", spec=SimpleNamespace(meta={}), help_ok=True, subcommands=set(subcommands))
    orig = ux_check._row
    ux_check._row = lambda r, cid, ok, msg: r.__setitem__(cid, (ok, msg))
    try:
        ux_check._check_ux02(rows, ctx)
    finally:
        ux_check._row = orig
    return rows["UX02"]


def test_email_alone_needs_no_login(tmp_path):
    ok, _ = _ux02(tmp_path, 'import os\nos.environ.get("TEVIS_EMAIL")\n')
    assert ok


def test_email_plus_password_still_needs_login(tmp_path):
    ok, msg = _ux02(tmp_path, 'import os\nos.environ.get("TEVIS_EMAIL")\nos.environ.get("TEVIS_PASSWORD")\n')
    assert not ok and "TEVIS_EMAIL" in msg


def test_email_plus_getpass_still_needs_login(tmp_path):
    ok, _ = _ux02(tmp_path, 'import os, getpass\nos.environ.get("TEVIS_EMAIL")\ngetpass.getpass()\n')
    assert not ok


def test_login_email_still_needs_login(tmp_path):
    ok, _ = _ux02(tmp_path, 'import os\nos.environ.get("TEVIS_LOGIN_EMAIL")\n')
    assert not ok


def test_meta_credential_env_always_counts(tmp_path):
    (tmp_path / "src" / "t").mkdir(parents=True)
    (tmp_path / "src" / "t" / "x.py").write_text("", encoding="utf-8")
    rows = {}
    ctx = SimpleNamespace(repo=tmp_path, tool="tevis", spec=SimpleNamespace(meta={"credential_env": ["TEVIS_EMAIL"]}), help_ok=True, subcommands=set())
    orig = ux_check._row
    ux_check._row = lambda r, cid, ok, msg: r.__setitem__(cid, (ok, msg))
    try:
        ux_check._check_ux02(rows, ctx)
    finally:
        ux_check._row = orig
    assert not rows["UX02"][0]
