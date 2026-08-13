from __future__ import annotations

from collections.abc import Iterable

from .models import REQUIRED_COLUMNS, WbsTask
from .parser import parse_document


def escape_cell(value: object) -> str:
    return (
        str(value if value is not None else "")
        .replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\n", " ")
    )


def serialize_tasks(
    tasks: Iterable[WbsTask | dict[str, object]],
    *,
    prefix: list[str] | None = None,
    suffix: list[str] | None = None,
) -> str:
    rows = [WbsTask.model_validate(task) for task in tasks]
    lines: list[str] = []
    if prefix:
        lines.extend(prefix)
        if lines and lines[-1].strip():
            lines.append("")
    lines.append("| " + " | ".join(REQUIRED_COLUMNS) + " |")
    lines.append(
        "| "
        + " | ".join(
            "---" if column not in {"estimate", "actual"} else "---:" for column in REQUIRED_COLUMNS
        )
        + " |"
    )
    for task in rows:
        data = task.model_dump()
        lines.append(
            "| " + " | ".join(escape_cell(data[column]) for column in REQUIRED_COLUMNS) + " |"
        )
    if suffix:
        lines.append("")
        lines.extend(suffix)
    return "\n".join(lines).rstrip() + "\n"


def serialize_text(text: str, tasks: Iterable[WbsTask | dict[str, object]]) -> str:
    document = parse_document(text)
    return serialize_tasks(tasks, prefix=document.prefix, suffix=document.suffix)
