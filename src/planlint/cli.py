from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import yaml

from .ai import build_ai_provider
from .analytics import summarize
from .exporter import to_csv, to_xlsx
from .models import ProjectConfig
from .serializer import serialize_tasks
from .validator import lint_text


def _config_for(path: Path) -> ProjectConfig:
    config_path = path.parent / "project.yaml"
    if not config_path.exists():
        return ProjectConfig()
    return ProjectConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    )


def _load(path: str):
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(source)
    text = source.read_text(encoding="utf-8")
    return source, text, _config_for(source)


def _print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_lint(args: argparse.Namespace) -> int:
    path, text, config = _load(args.path)
    tasks, result = lint_text(text, config)
    if args.json:
        _print_json(result.model_dump())
    else:
        print(f"{path}: {'PASS' if result.valid else 'FAIL'} ({result.task_count} tasks)")
        for finding in result.findings:
            location = f" line {finding.line}" if finding.line else ""
            print(f"{finding.severity.value.upper():9} {finding.code}{location}: {finding.message}")
    return 0 if result.valid else 1


def cmd_summary(args: argparse.Namespace) -> int:
    _, text, config = _load(args.path)
    tasks, result = lint_text(text, config)
    if not result.valid:
        if args.json:
            _print_json({"error": "WBS contains validation errors", "lint": result.model_dump()})
        else:
            print("Cannot summarize invalid WBS; run planlint lint for details", file=sys.stderr)
        return 1
    summary = summarize(tasks)
    if args.json:
        _print_json(summary.model_dump())
    else:
        print(f"Tasks: {summary.task_count}")
        print(f"Estimate: {summary.estimate_total:g}")
        print(f"Actual: {summary.actual_total:g}")
        print(f"Completion: {summary.completion_rate:.0%}")
        print("By status:")
        for status, count in summary.by_status.items():
            print(f"  {status}: {count}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    _, text, config = _load(args.path)
    tasks, lint = lint_text(text, config)
    result = asyncio.run(build_ai_provider().review(tasks, config, lint.findings, args.instruction))
    if args.json:
        _print_json(result.model_dump())
    else:
        print(f"Provider: {result.provider} / {result.model}")
        if not result.findings:
            print("No AI findings")
        for finding in result.findings:
            ids = f" [{', '.join(finding.task_ids)}]" if finding.task_ids else ""
            print(f"{finding.severity.value.upper():11} {finding.type}{ids}: {finding.message}")
            if finding.suggestion:
                print(f"             -> {finding.suggestion}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    path, text, config = _load(args.path)
    tasks, result = lint_text(text, config)
    if not result.valid:
        print("Cannot export invalid WBS; run planlint lint for details", file=sys.stderr)
        return 1
    output = Path(args.output) if args.output else None
    if args.format == "markdown":
        data: str | bytes = serialize_tasks(tasks)
        media = "text"
    elif args.format == "csv":
        data = to_csv(tasks)
        media = "text"
    else:
        data = to_xlsx(tasks)
        media = "bytes"
    if output:
        output.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        print(output)
    elif media == "text":
        print(data, end="")
    else:
        default = path.with_suffix(".xlsx")
        default.write_bytes(data)
        print(default)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planlint", description="Lint, summarize, review, and export Markdown WBS files"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, function, help_text in [
        ("lint", cmd_lint, "validate a WBS"),
        ("summary", cmd_summary, "show WBS analytics"),
        ("review", cmd_review, "run AI-assisted review"),
    ]:
        command = subparsers.add_parser(name, help=help_text)
        command.add_argument("path")
        command.add_argument("--json", action="store_true")
        if name == "review":
            command.add_argument("--instruction")
        command.set_defaults(function=function)
    export = subparsers.add_parser("export", help="export WBS to Markdown, CSV, or XLSX")
    export.add_argument("path")
    export.add_argument("--format", choices=["markdown", "csv", "xlsx"], required=True)
    export.add_argument("--output")
    export.set_defaults(function=cmd_export)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.function(args)
    except (FileNotFoundError, OSError, ValueError, yaml.YAMLError) as exc:
        print(f"planlint: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
