#!/usr/bin/env python3
"""Run the repository's deterministic development checks from one entry point."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "apps" / "web"
SAMPLE_WBS = "examples/sample-project/wbs.md"
NPM = shutil.which("npm.cmd") or shutil.which("npm") or "npm"


def _display(command: Sequence[str]) -> str:
    return subprocess.list2cmdline(list(command))


def _check_output(label: str, command: Sequence[str], *, cwd: Path = ROOT) -> int:
    print(f"\n==> {label}", flush=True)
    print(f"$ {_display(command)}", flush=True)
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except FileNotFoundError:
        print(f"Command not found: {command[0]}", file=sys.stderr)
        return 127
    if completed.returncode:
        if completed.stdout:
            print(completed.stdout, end="", file=sys.stderr)
        print(f"FAILED: {label} (exit {completed.returncode})", file=sys.stderr)
    return completed.returncode


def run_check(label: str, command: Sequence[str], *, cwd: Path = ROOT) -> int:
    print(f"\n==> {label}", flush=True)
    print(f"$ {_display(command)}", flush=True)
    try:
        completed = subprocess.run(command, cwd=cwd, check=False)
    except FileNotFoundError:
        print(f"Command not found: {command[0]}", file=sys.stderr)
        return 127
    if completed.returncode:
        print(f"FAILED: {label} (exit {completed.returncode})", file=sys.stderr)
    return completed.returncode


def run_backend() -> int:
    checks = (
        ("Python tests", [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]),
        ("Python lint", [sys.executable, "-m", "ruff", "check", "--no-cache", "src", "tests", "scripts"]),
        (
            "Sample WBS lint",
            [sys.executable, "-m", "planlint.cli", "lint", SAMPLE_WBS],
        ),
        (
            "Sample WBS summary",
            [sys.executable, "-m", "planlint.cli", "summary", SAMPLE_WBS, "--json"],
        ),
    )
    for label, command in checks:
        if exit_code := run_check(label, command):
            return exit_code
    return 0


def run_web() -> int:
    if not (WEB_DIR / "node_modules" / ".bin").is_dir() or not (
        WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
    ).is_file():
        print(
            "Web dependencies are missing. Run `cd apps/web && npm ci` before web verification.",
            file=sys.stderr,
        )
        return 2
    for label, command in (
        ("Web type check", [NPM, "run", "lint"]),
        ("Web production build", [NPM, "run", "build"]),
    ):
        if exit_code := run_check(label, command, cwd=WEB_DIR):
            return exit_code
    return 0


def run_diff_check() -> int:
    return _check_output("Whitespace errors", ["git", "diff", "--check"])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scope",
        choices=("backend", "web", "all"),
        default="all",
        help="checks to run (default: all)",
    )
    args = parser.parse_args(argv)

    if args.scope in {"backend", "all"}:
        if exit_code := run_backend():
            return exit_code
    if args.scope in {"web", "all"}:
        if exit_code := run_web():
            return exit_code
    if args.scope == "all":
        if exit_code := run_diff_check():
            return exit_code
    print("\nAll requested checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
