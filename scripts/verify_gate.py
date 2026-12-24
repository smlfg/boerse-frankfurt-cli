#!/usr/bin/env python3
"""Fail-closed offline verification gate for boerse-frankfurt-cli.

Runs the repository's real offline checks in isolated temporary environments,
pins code identity to this checkout, and emits a machine-checkable JSON verdict.

Python 3.10+, standard library only.

Exit codes:
  0  overall_verdict == PASS
  1  overall_verdict == FAIL
  2  overall_verdict == UNKNOWN (or usage error)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import site
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1"
SCOPE = "offline"
LIVE_API_URL = "https://api.boerse-frankfurt.de"
PACKAGE_NAME = "boerse_frankfurt"

REQUIRED_CHECKS = (
    "unit_tests",
    "acceptance_tests",
    "ux_spec_gate",
    "pii_guard",
    "code_identity",
)

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"

GIT_ENV_BLOCKLIST = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR",
    "GIT_PREFIX",
    "GIT_NAMESPACE",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
)

CHECK_TIMEOUTS = {
    "unit_tests": 300,
    "acceptance_tests": 300,
    "ux_spec_gate": 60,
    "pii_guard": 60,
    "code_identity": 30,
}

TAIL_CHARS = 4000

# Captured at import time so later HOME isolation cannot hide pytest/site-packages.
_STARTUP_SYS_PATH = [entry for entry in sys.path if entry]
try:
    _STARTUP_USER_SITE = site.getusersitepackages()
except Exception:  # noqa: BLE001 - site may be unavailable in unusual interpreters
    _STARTUP_USER_SITE = ""


def default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    if not path.is_file():
        return sha256_bytes(b"")
    return sha256_bytes(path.read_bytes())


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return sha256_bytes(encoded)


def fixtures_sha256(repo: Path) -> str:
    base = repo / "tests" / "fixtures"
    hasher = hashlib.sha256()
    if not base.is_dir():
        return hasher.hexdigest()
    files = sorted(p for p in base.rglob("*") if p.is_file())
    for path in files:
        rel = path.relative_to(repo).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def sanitized_base_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in GIT_ENV_BLOCKLIST:
        env.pop(key, None)
    env.pop("PYTHONHOME", None)
    env.pop("BOERSE_FRANKFURT_BASE_URL", None)
    # Inherited pytest flags such as --collect-only would make required layers
    # exit 0 without executing tests.
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)
    return env


def git_env() -> dict[str, str]:
    env = sanitized_base_env()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def run_git(repo: Path, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=git_env(),
        check=False,
    )


def git_head(repo: Path) -> str | None:
    try:
        proc = run_git(repo, "rev-parse", "HEAD")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    head = (proc.stdout or "").strip()
    return head or None


def git_porcelain(repo: Path) -> str | None:
    try:
        proc = run_git(repo, "status", "--porcelain")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout or ""


def tail(text: str, limit: int = TAIL_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[-limit:]


def pinned_pythonpath(repo: Path) -> str:
    """Put repo/src first, then the interpreter paths captured at startup.

    src must win over any globally installed boerse_frankfurt. pytest and the
    stdlib still need to be importable after HOME is pointed at a temp dir.
    """
    parts: list[str] = [str((repo / "src").resolve())]
    extras = list(_STARTUP_SYS_PATH)
    if _STARTUP_USER_SITE:
        extras.append(_STARTUP_USER_SITE)
    for entry in extras:
        if entry not in parts:
            parts.append(entry)
    return os.pathsep.join(parts)


def isolated_env(repo: Path, home: Path, tmp: Path) -> dict[str, str]:
    env = sanitized_base_env()
    env["HOME"] = str(home)
    env["TMPDIR"] = str(tmp)
    env["XDG_CONFIG_HOME"] = str(home / "xdg-config")
    env["XDG_CACHE_HOME"] = str(home / "xdg-cache")
    env["XDG_DATA_HOME"] = str(home / "xdg-data")
    env["PYTHONPATH"] = pinned_pythonpath(repo)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONSAFEPATH", None)
    env.pop("PYTHONNOUSERSITE", None)
    Path(env["XDG_CONFIG_HOME"]).mkdir(parents=True, exist_ok=True)
    Path(env["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)
    Path(env["XDG_DATA_HOME"]).mkdir(parents=True, exist_ok=True)
    return env


def check_record(
    verdict: str,
    *,
    required: bool,
    reason: str = "",
    exit_code: int | None = None,
    duration_s: float | None = None,
    stdout_tail: str = "",
    stderr_tail: str = "",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "verdict": verdict,
        "required": required,
        "reason": reason,
    }
    if exit_code is not None:
        record["exit_code"] = exit_code
    if duration_s is not None:
        record["duration_s"] = round(duration_s, 3)
    if stdout_tail:
        record["stdout_tail"] = stdout_tail
    if stderr_tail:
        record["stderr_tail"] = stderr_tail
    if extra:
        record.update(extra)
    return record


def verdict_from_exit(code: int, *, fail_codes: set[int]) -> str:
    if code == 0:
        return PASS
    if code in fail_codes:
        return FAIL
    return UNKNOWN


def run_isolated_command(
    repo: Path,
    argv: list[str],
    *,
    timeout: int,
) -> tuple[str, int | None, float, str, str, str]:
    """Run argv in a fresh temp HOME/TMPDIR. Returns verdict-ready fields.

    The verdict itself is decided by the caller from the exit code; this helper
    only reports UNKNOWN when the process cannot be started or times out.
    """
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="verify-gate-") as raw:
        root = Path(raw)
        home = root / "home"
        tmp = root / "tmp"
        home.mkdir()
        tmp.mkdir()
        env = isolated_env(repo, home, tmp)
        try:
            proc = subprocess.run(
                argv,
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - started
            stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return UNKNOWN, None, duration, tail(stdout), tail(stderr), f"timed out after {timeout}s"
        except OSError as exc:
            duration = time.monotonic() - started
            return UNKNOWN, None, duration, "", str(exc), f"failed to start: {exc}"
    duration = time.monotonic() - started
    return "", proc.returncode, duration, tail(proc.stdout or ""), tail(proc.stderr or ""), ""


def pytest_available(repo: Path) -> bool:
    with tempfile.TemporaryDirectory(prefix="verify-gate-pytest-") as raw:
        root = Path(raw)
        home = root / "home"
        tmp = root / "tmp"
        home.mkdir()
        tmp.mkdir()
        env = isolated_env(repo, home, tmp)
        try:
            proc = subprocess.run(
                [sys.executable, "-c", "import pytest"],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return proc.returncode == 0


def run_pytest_layer(repo: Path, rel_target: str, name: str) -> dict[str, Any]:
    target = repo / rel_target
    if not target.exists():
        return check_record(
            FAIL,
            required=True,
            reason=f"{rel_target} is missing",
        )
    if not pytest_available(repo):
        return check_record(
            UNKNOWN,
            required=True,
            reason="pytest is not importable in the isolated interpreter",
        )
    argv = [sys.executable, "-m", "pytest", "-q", rel_target]
    pending, code, duration, stdout, stderr, error = run_isolated_command(
        repo, argv, timeout=CHECK_TIMEOUTS[name]
    )
    if pending == UNKNOWN:
        return check_record(
            UNKNOWN,
            required=True,
            reason=error,
            duration_s=duration,
            stdout_tail=stdout,
            stderr_tail=stderr,
        )
    assert code is not None
    combined = f"{stdout}\n{stderr}"
    if code != 0 and "No module named pytest" in combined:
        verdict = UNKNOWN
        reason = "pytest is not installed"
    else:
        verdict = verdict_from_exit(code, fail_codes={1, 5})
        reason = "ok" if verdict == PASS else f"pytest exited {code}"
    return check_record(
        verdict,
        required=True,
        reason=reason,
        exit_code=code,
        duration_s=duration,
        stdout_tail=stdout,
        stderr_tail=stderr,
    )


def run_ux_spec_gate(repo: Path) -> dict[str, Any]:
    script = repo / "tests" / "harness" / "ux_check.py"
    if not script.is_file():
        return check_record(UNKNOWN, required=True, reason="tests/harness/ux_check.py is missing")
    argv = [sys.executable, str(script), str(repo), "--spec-only"]
    pending, code, duration, stdout, stderr, error = run_isolated_command(
        repo, argv, timeout=CHECK_TIMEOUTS["ux_spec_gate"]
    )
    if pending == UNKNOWN:
        return check_record(
            UNKNOWN,
            required=True,
            reason=error,
            duration_s=duration,
            stdout_tail=stdout,
            stderr_tail=stderr,
        )
    assert code is not None
    verdict = verdict_from_exit(code, fail_codes={1})
    reason = "ok" if verdict == PASS else f"ux_check.py --spec-only exited {code}"
    return check_record(
        verdict,
        required=True,
        reason=reason,
        exit_code=code,
        duration_s=duration,
        stdout_tail=stdout,
        stderr_tail=stderr,
    )


def run_pii_guard(repo: Path) -> dict[str, Any]:
    script = repo / "scripts" / "pii_guard.py"
    if not script.is_file():
        return check_record(UNKNOWN, required=True, reason="scripts/pii_guard.py is missing")
    argv = [sys.executable, str(script)]
    pending, code, duration, stdout, stderr, error = run_isolated_command(
        repo, argv, timeout=CHECK_TIMEOUTS["pii_guard"]
    )
    if pending == UNKNOWN:
        return check_record(
            UNKNOWN,
            required=True,
            reason=error,
            duration_s=duration,
            stdout_tail=stdout,
            stderr_tail=stderr,
        )
    assert code is not None
    verdict = verdict_from_exit(code, fail_codes={1})
    reason = "ok" if verdict == PASS else f"pii_guard.py exited {code}"
    return check_record(
        verdict,
        required=True,
        reason=reason,
        exit_code=code,
        duration_s=duration,
        stdout_tail=stdout,
        stderr_tail=stderr,
    )


def resolve_package_path(repo: Path) -> tuple[str | None, str, str]:
    """Import boerse_frankfurt with PYTHONPATH pinned to repo/src.

    Returns (resolved_path_or_None, verdict_hint, reason).
    """
    with tempfile.TemporaryDirectory(prefix="verify-gate-id-") as raw:
        root = Path(raw)
        home = root / "home"
        tmp = root / "tmp"
        cwd = root / "cwd"
        home.mkdir()
        tmp.mkdir()
        cwd.mkdir()
        env = isolated_env(repo, home, tmp)
        argv = [sys.executable]
        if sys.version_info >= (3, 11):
            argv.append("-P")
        argv.extend(
            [
                "-c",
                "import boerse_frankfurt, pathlib; "
                "p = getattr(boerse_frankfurt, '__file__', None); "
                "print('' if p is None else pathlib.Path(p).resolve())",
            ]
        )
        try:
            proc = subprocess.run(
                argv,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=CHECK_TIMEOUTS["code_identity"],
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None, UNKNOWN, "import of boerse_frankfurt timed out"
        except OSError as exc:
            return None, UNKNOWN, f"could not start interpreter: {exc}"
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return None, FAIL, f"boerse_frankfurt failed to import from src: {tail(err, 500)}"
    resolved = (proc.stdout or "").strip()
    if not resolved:
        return None, FAIL, "boerse_frankfurt.__file__ is missing"
    return resolved, PASS, "ok"


def path_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def run_code_identity(
    repo: Path,
    *,
    head_before: str | None,
    porcelain_before: str | None,
    require_clean: bool,
) -> dict[str, Any]:
    started = time.monotonic()
    reasons: list[str] = []
    verdict = PASS

    head_after = git_head(repo)
    porcelain_after = git_porcelain(repo)

    drift = False
    if head_before is None or head_after is None:
        verdict = UNKNOWN
        reasons.append("git HEAD could not be read before and after the run")
    elif head_before != head_after:
        drift = True
        verdict = FAIL
        reasons.append(
            f"code_identity_drift: HEAD changed from {head_before} to {head_after}"
        )

    dirty = False
    if porcelain_before is None or porcelain_after is None:
        if verdict != FAIL:
            verdict = UNKNOWN
        reasons.append("git status --porcelain could not be read")
    else:
        dirty = bool(porcelain_before.strip() or porcelain_after.strip())

    if require_clean and dirty:
        verdict = FAIL
        reasons.append("git_dirty_runtime: worktree is dirty and --require-clean is set")

    package_path, import_verdict, import_reason = resolve_package_path(repo)
    src_root = (repo / "src").resolve()
    if import_verdict == UNKNOWN:
        if verdict != FAIL:
            verdict = UNKNOWN
        reasons.append(import_reason)
    elif import_verdict == FAIL or package_path is None:
        verdict = FAIL
        reasons.append(import_reason)
    else:
        resolved = Path(package_path)
        if not path_inside(resolved, src_root):
            verdict = FAIL
            reasons.append(
                f"stale import path: {resolved} is outside {src_root}"
            )
        elif PACKAGE_NAME not in resolved.parts:
            verdict = FAIL
            reasons.append(f"unexpected package path: {resolved}")

    if verdict == PASS:
        reasons.append("ok")

    duration = time.monotonic() - started
    return check_record(
        verdict,
        required=True,
        reason="; ".join(reasons),
        duration_s=duration,
        extra={
            "target_package_path": package_path or "",
            "code_identity_drift": drift,
            "git_dirty_runtime": dirty,
            "head_before": head_before or "",
            "head_after": head_after or "",
        },
    )


def live_api_probe() -> dict[str, Any]:
    return check_record(
        UNKNOWN,
        required=False,
        reason=(
            "Offline gate does not contact "
            f"{LIVE_API_URL}; live API behavior remains UNKNOWN and is not treated as PASS."
        ),
    )


def aggregate_overall(checks: dict[str, dict[str, Any]]) -> str:
    """Return PASS only when every required check is PASS.

    Any required FAIL yields FAIL. Any required UNKNOWN (and no FAIL) yields
    UNKNOWN. Missing required checks are UNKNOWN. Non-required checks never
    upgrade a verdict to PASS.
    """
    required_verdicts: list[str] = []
    for name in REQUIRED_CHECKS:
        record = checks.get(name)
        if not isinstance(record, dict) or "verdict" not in record:
            required_verdicts.append(UNKNOWN)
            continue
        required_verdicts.append(str(record["verdict"]))
    if any(v == FAIL for v in required_verdicts):
        return FAIL
    if any(v != PASS for v in required_verdicts):
        return UNKNOWN
    return PASS


def exit_code_for(overall: str) -> int:
    if overall == PASS:
        return 0
    if overall == FAIL:
        return 1
    return 2


_VOLATILE_REPORT_KEYS = {
    "result_sha256",
    "started_at",
    "finished_at",
    "duration_s",
}
_VOLATILE_CHECK_KEYS = {
    "duration_s",
    "stdout_tail",
    "stderr_tail",
    "started_at",
    "finished_at",
}


def deterministic_payload(report: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    check_names = set(REQUIRED_CHECKS) | {"live_api_probe"}
    for key, value in report.items():
        if key in _VOLATILE_REPORT_KEYS:
            continue
        if key in check_names and isinstance(value, dict):
            payload[key] = {
                ck: cv for ck, cv in value.items() if ck not in _VOLATILE_CHECK_KEYS
            }
        else:
            payload[key] = value
    return payload


def build_report(
    repo: Path,
    *,
    require_clean: bool,
) -> dict[str, Any]:
    started_wall = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()

    head_before = git_head(repo)
    porcelain_before = git_porcelain(repo)
    dirty_before = bool(porcelain_before.strip()) if porcelain_before is not None else False

    checks: dict[str, dict[str, Any]] = {
        "unit_tests": run_pytest_layer(repo, "tests/unit", "unit_tests"),
        "acceptance_tests": run_pytest_layer(repo, "tests/acceptance", "acceptance_tests"),
        "ux_spec_gate": run_ux_spec_gate(repo),
        "pii_guard": run_pii_guard(repo),
    }
    checks["code_identity"] = run_code_identity(
        repo,
        head_before=head_before,
        porcelain_before=porcelain_before,
        require_clean=require_clean,
    )
    checks["live_api_probe"] = live_api_probe()

    identity = checks["code_identity"]
    overall = aggregate_overall(checks)
    finished_wall = datetime.now(timezone.utc).isoformat()
    duration = time.monotonic() - started

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "scope": SCOPE,
        "overall_verdict": overall,
        "require_clean": require_clean,
        "product_git_commit": head_before or "",
        "git_dirty_runtime": bool(identity.get("git_dirty_runtime", dirty_before)),
        "code_identity_drift": bool(identity.get("code_identity_drift", False)),
        "target_package_path": identity.get("target_package_path", ""),
        "harness_sha256": sha256_file(Path(__file__).resolve()),
        "config_sha256": sha256_file(repo / "pyproject.toml"),
        "spec_sha256": sha256_file(repo / "docs" / "UX.md"),
        "fixtures_sha256": fixtures_sha256(repo),
        "unit_tests": checks["unit_tests"],
        "acceptance_tests": checks["acceptance_tests"],
        "ux_spec_gate": checks["ux_spec_gate"],
        "pii_guard": checks["pii_guard"],
        "code_identity": checks["code_identity"],
        "live_api_probe": checks["live_api_probe"],
        "started_at": started_wall,
        "finished_at": finished_wall,
        "duration_s": round(duration, 3),
    }
    report["result_sha256"] = canonical_sha256(deterministic_payload(report))
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fail-closed offline verification gate (JSON verdict on stdout)."
    )
    parser.add_argument(
        "--require-clean",
        action="store_true",
        help="Fail closed when git status --porcelain is non-empty.",
    )
    parser.add_argument(
        "--report",
        metavar="PATH",
        help="Write the JSON verdict to PATH in addition to stdout.",
    )
    parser.add_argument(
        "--repo-root",
        metavar="PATH",
        help="Repository root to verify (default: parent of scripts/).",
    )
    return parser.parse_args(argv)


def emit_report(report: dict[str, Any], report_path: str | None) -> None:
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    sys.stdout.write(text)
    sys.stdout.flush()
    if report_path:
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo = Path(args.repo_root).resolve() if args.repo_root else default_repo_root()
    if not repo.is_dir():
        sys.stderr.write(f"verify_gate: repo root is not a directory: {repo}\n")
        return 2
    try:
        report = build_report(repo, require_clean=args.require_clean)
    except Exception as exc:  # noqa: BLE001 - fail closed with UNKNOWN
        report = {
            "schema_version": SCHEMA_VERSION,
            "scope": SCOPE,
            "overall_verdict": UNKNOWN,
            "require_clean": bool(args.require_clean),
            "product_git_commit": "",
            "git_dirty_runtime": False,
            "code_identity_drift": False,
            "target_package_path": "",
            "harness_sha256": sha256_file(Path(__file__).resolve()),
            "config_sha256": sha256_file(repo / "pyproject.toml"),
            "spec_sha256": sha256_file(repo / "docs" / "UX.md"),
            "fixtures_sha256": fixtures_sha256(repo),
            "unit_tests": check_record(UNKNOWN, required=True, reason="gate crashed"),
            "acceptance_tests": check_record(UNKNOWN, required=True, reason="gate crashed"),
            "ux_spec_gate": check_record(UNKNOWN, required=True, reason="gate crashed"),
            "pii_guard": check_record(UNKNOWN, required=True, reason="gate crashed"),
            "code_identity": check_record(UNKNOWN, required=True, reason="gate crashed"),
            "live_api_probe": live_api_probe(),
            "error": str(exc),
        }
        report["result_sha256"] = canonical_sha256(deterministic_payload(report))
        emit_report(report, args.report)
        return 2
    emit_report(report, args.report)
    return exit_code_for(str(report["overall_verdict"]))


if __name__ == "__main__":
    sys.exit(main())
