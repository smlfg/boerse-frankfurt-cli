"""Positive and negative proofs for the offline verify gate."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "scripts" / "verify_gate.py"
HOOK = REPO / ".githooks" / "pre-push"

COPY_IGNORE = shutil.ignore_patterns(
    ".git",
    "__pycache__",
    ".pytest_cache",
    "scratch",
    "*.egg-info",
    ".venv",
    "venv",
    "*.pyc",
    "verify-gate-report.json",
)

GATE_TIMEOUT = 600


def load_gate_module():
    spec = importlib.util.spec_from_file_location("verify_gate", GATE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def isolated_env(home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    # Keep the real HOME so the interpreter can still import pytest from the
    # user site; isolate git metadata and XDG writes instead.
    env["XDG_CONFIG_HOME"] = str(home / "xdg-config")
    env["XDG_CACHE_HOME"] = str(home / "xdg-cache")
    env["GIT_AUTHOR_NAME"] = "verify-gate"
    env["GIT_AUTHOR_EMAIL"] = "verify-gate@example.com"
    env["GIT_COMMITTER_NAME"] = "verify-gate"
    env["GIT_COMMITTER_EMAIL"] = "verify-gate@example.com"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    Path(env["XDG_CONFIG_HOME"]).mkdir(parents=True, exist_ok=True)
    Path(env["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)
    return env


def run_git(repo: Path, env: dict[str, str], *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )
    return proc


def copy_worktree(dst: Path) -> None:
    shutil.copytree(REPO, dst, ignore=COPY_IGNORE)
    hook = dst / ".githooks" / "pre-push"
    if hook.is_file():
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def init_clean_repo(repo: Path, env: dict[str, str]) -> None:
    run_git(repo, env, "init", "-b", "main")
    run_git(repo, env, "config", "user.name", "verify-gate")
    run_git(repo, env, "config", "user.email", "verify-gate@example.com")
    run_git(repo, env, "config", "commit.gpgsign", "false")
    run_git(repo, env, "add", "-A")
    run_git(repo, env, "commit", "-m", "verify-gate snapshot")
    porcelain = run_git(repo, env, "status", "--porcelain")
    assert porcelain.stdout.strip() == "", porcelain.stdout


def materialize_clean_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    home = tmp_path / "home"
    home.mkdir()
    repo = tmp_path / "repo"
    copy_worktree(repo)
    env = isolated_env(home)
    init_clean_repo(repo, env)
    return repo, env


def run_gate(
    repo: Path,
    env: dict[str, str],
    *args: str,
) -> tuple[subprocess.CompletedProcess[str], dict]:
    proc = subprocess.run(
        [sys.executable, str(repo / "scripts" / "verify_gate.py"), *args],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        timeout=GATE_TIMEOUT,
        check=False,
    )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"verify_gate.py did not emit JSON (exit {proc.returncode}):\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        ) from exc
    return proc, payload


def leak_email() -> str:
    # Built at runtime so this tracked test file stays off the PII denylist.
    return "leaked.user" + "@" + "not-allowlisted-mail.testcorp.com"


def test_positive_clean_repo_pass_and_stable_result_hash(tmp_path: Path) -> None:
    repo, env = materialize_clean_repo(tmp_path)
    first_proc, first = run_gate(repo, env)
    second_proc, second = run_gate(repo, env)

    assert first_proc.returncode == 0, first_proc.stderr + first_proc.stdout
    assert second_proc.returncode == 0, second_proc.stderr + second_proc.stdout
    assert first["overall_verdict"] == "PASS"
    assert second["overall_verdict"] == "PASS"
    assert first["live_api_probe"]["verdict"] == "UNKNOWN"
    assert first["live_api_probe"]["required"] is False
    assert "api.boerse-frankfurt.de" in first["live_api_probe"]["reason"]
    assert first["scope"] == "offline"
    assert first["result_sha256"] == second["result_sha256"]
    assert first["result_sha256"]
    for name in (
        "unit_tests",
        "acceptance_tests",
        "ux_spec_gate",
        "pii_guard",
        "code_identity",
    ):
        assert first[name]["verdict"] == "PASS", first[name]


def test_negative_broken_ux_spec_fails_closed(tmp_path: Path) -> None:
    repo, env = materialize_clean_repo(tmp_path)
    (repo / "docs" / "UX.md").write_text("# broken ux spec\n\nno sessions\n", encoding="utf-8")
    proc, payload = run_gate(repo, env)
    assert proc.returncode != 0
    assert payload["ux_spec_gate"]["verdict"] == "FAIL"
    assert payload["overall_verdict"] == "FAIL"


def test_negative_pii_leak_fails_closed(tmp_path: Path) -> None:
    repo, env = materialize_clean_repo(tmp_path)
    leak = repo / "pii-leak.txt"
    leak.write_text(f"contact {leak_email()}\n", encoding="utf-8")
    run_git(repo, env, "add", "pii-leak.txt")
    proc, payload = run_gate(repo, env)
    assert proc.returncode != 0
    assert payload["pii_guard"]["verdict"] == "FAIL"
    assert payload["overall_verdict"] == "FAIL"


def test_negative_require_clean_fails_on_dirty_worktree(tmp_path: Path) -> None:
    repo, env = materialize_clean_repo(tmp_path)
    dirty = repo / "dirty-marker.txt"
    dirty.write_text("uncommitted change\n", encoding="utf-8")
    proc, payload = run_gate(repo, env, "--require-clean")
    assert proc.returncode != 0
    assert payload["git_dirty_runtime"] is True
    assert payload["overall_verdict"] == "FAIL"
    assert payload["code_identity"]["verdict"] == "FAIL"


def test_pytest_addopts_cannot_skip_required_tests(tmp_path: Path) -> None:
    gate = load_gate_module()
    env_probe = gate.sanitized_base_env()
    assert "PYTEST_ADDOPTS" not in env_probe

    repo, env = materialize_clean_repo(tmp_path)
    env = dict(env)
    env["PYTEST_ADDOPTS"] = "--collect-only"
    proc, payload = run_gate(repo, env)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert payload["overall_verdict"] == "PASS"
    unit_out = payload["unit_tests"].get("stdout_tail", "")
    accept_out = payload["acceptance_tests"].get("stdout_tail", "")
    assert "passed" in unit_out, unit_out
    assert "passed" in accept_out, accept_out
    assert "collected" not in unit_out.lower() or "passed" in unit_out


def test_unknown_required_check_never_passes() -> None:
    gate = load_gate_module()
    checks = {
        name: {"verdict": "PASS", "required": True} for name in gate.REQUIRED_CHECKS
    }
    checks["unit_tests"] = {"verdict": "UNKNOWN", "required": True}
    overall = gate.aggregate_overall(checks)
    assert overall == "UNKNOWN"
    assert overall != "PASS"
    assert gate.exit_code_for(overall) != 0

    checks["acceptance_tests"] = {"verdict": "FAIL", "required": True}
    overall_fail = gate.aggregate_overall(checks)
    assert overall_fail == "FAIL"
    assert gate.exit_code_for(overall_fail) != 0


def test_pre_push_hook_blocks_fail_and_allows_pass(tmp_path: Path) -> None:
    assert HOOK.is_file(), "missing .githooks/pre-push"
    home = tmp_path / "home"
    home.mkdir()
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"
    copy_worktree(repo)
    env = isolated_env(home)
    init_clean_repo(repo, env)

    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(remote)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    run_git(repo, env, "remote", "add", "origin", str(remote))
    run_git(repo, env, "config", "core.hooksPath", ".githooks")

    ux = repo / "docs" / "UX.md"
    original = ux.read_text(encoding="utf-8")
    ux.write_text("# broken ux spec\n\nno sessions\n", encoding="utf-8")
    run_git(repo, env, "add", "docs/UX.md")
    run_git(repo, env, "commit", "-m", "break ux spec")

    blocked = run_git(repo, env, "push", "origin", "HEAD:main", check=False)
    assert blocked.returncode != 0, blocked.stdout + blocked.stderr
    remote_head = subprocess.run(
        ["git", "-C", str(remote), "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    remote_refs = subprocess.run(
        ["git", "-C", str(remote), "show-ref"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert remote_head.returncode != 0
    assert remote_refs.stdout.strip() == ""

    ux.write_text(original, encoding="utf-8")
    run_git(repo, env, "add", "docs/UX.md")
    run_git(repo, env, "commit", "-m", "restore ux spec")
    allowed = run_git(repo, env, "push", "origin", "HEAD:main", check=False)
    assert allowed.returncode == 0, allowed.stdout + allowed.stderr
    pushed = subprocess.run(
        ["git", "-C", str(remote), "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    local = run_git(repo, env, "rev-parse", "HEAD")
    assert pushed.stdout.strip() == local.stdout.strip()


def test_pre_push_hook_blocks_non_head_commit(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"
    copy_worktree(repo)
    env = isolated_env(home)
    init_clean_repo(repo, env)
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(remote)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    run_git(repo, env, "remote", "add", "origin", str(remote))
    run_git(repo, env, "config", "core.hooksPath", ".githooks")

    run_git(repo, env, "checkout", "-b", "other")
    (repo / "other.txt").write_text("other branch\n", encoding="utf-8")
    run_git(repo, env, "add", "other.txt")
    run_git(repo, env, "commit", "-m", "other branch commit")
    run_git(repo, env, "checkout", "main")

    blocked = run_git(repo, env, "push", "origin", "other:main", check=False)
    assert blocked.returncode != 0, blocked.stdout + blocked.stderr
    combined = blocked.stdout + blocked.stderr
    assert "not HEAD" in combined
    remote_refs = subprocess.run(
        ["git", "-C", str(remote), "show-ref"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert remote_refs.stdout.strip() == ""
