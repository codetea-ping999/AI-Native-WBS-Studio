from __future__ import annotations

import re
from dataclasses import dataclass

from .models import REQUIRED_COLUMNS, ParseIssue


@dataclass
class RawTaskRow:
    values: dict[str, str]
    line: int
    raw: str
    unescaped_pipe: bool = False


@dataclass
class ParsedDocument:
    headers: list[str]
    rows: list[RawTaskRow]
    issues: list[ParseIssue]
    prefix: list[str]
    suffix: list[str]


def _is_separator(line: str) -> bool:
    cells = _split_cells(line)[0]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def _split_cells(line: str) -> tuple[list[str], bool]:
    """Split a Markdown row while respecting escaped pipes."""
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    unescaped_pipe = False
    for char in text:
        if char == "|" and not escaped:
            cells.append("".join(current).strip())
            current = []
            unescaped_pipe = unescaped_pipe or False
        else:
            if char == "|" and escaped:
                unescaped_pipe = True
            current.append(char)
        if char == "\\" and not escaped:
            escaped = True
        else:
            escaped = False
    cells.append("".join(current).strip())
    # A pipe preceded by a backslash is an escaped data character, not a delimiter.
    # The flag is calculated separately because a cell count mismatch is more useful
    # than attempting to repair malformed rows.
    return [cell.replace("\\|", "|").replace("\\\\", "\\") for cell in cells], unescaped_pipe


def _looks_like_table_header(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    header_cells, _ = _split_cells(lines[index])
    return "id" in [cell.strip().lower() for cell in header_cells] and _is_separator(
        lines[index + 1]
    )


def parse_document(text: str) -> ParsedDocument:
    lines = text.splitlines()
    table_start = next((i for i in range(len(lines)) if _looks_like_table_header(lines, i)), None)
    if table_start is None:
        return ParsedDocument(
            headers=[],
            rows=[],
            issues=[
                ParseIssue(code="WBS_TABLE_NOT_FOUND", message="No Markdown WBS table was found")
            ],
            prefix=lines,
            suffix=[],
        )

    header_cells, _ = _split_cells(lines[table_start])
    headers = [cell.strip().lower() for cell in header_cells]
    issues: list[ParseIssue] = []
    duplicates = {h for h in headers if headers.count(h) > 1}
    for header in sorted(duplicates):
        issues.append(
            ParseIssue(
                code="DUPLICATE_COLUMN",
                message=f"Column '{header}' is duplicated",
                line=table_start + 1,
                column=header,
            )
        )
    for required in REQUIRED_COLUMNS:
        if required not in headers:
            issues.append(
                ParseIssue(
                    code="REQUIRED_COLUMN_MISSING",
                    message=f"Required column '{required}' is missing",
                    line=table_start + 1,
                    column=required,
                )
            )

    rows: list[RawTaskRow] = []
    table_end = table_start + 2
    while table_end < len(lines):
        line = lines[table_end]
        if not line.strip() or "|" not in line:
            break
        cells, _ = _split_cells(line)
        has_extra_pipe = len(cells) > len(headers)
        if len(cells) != len(headers):
            issues.append(
                ParseIssue(
                    code="COLUMN_COUNT_MISMATCH",
                    message=f"Expected {len(headers)} columns but found {len(cells)}",
                    line=table_end + 1,
                )
            )
        values = {header: cells[i] if i < len(cells) else "" for i, header in enumerate(headers)}
        rows.append(
            RawTaskRow(values=values, line=table_end + 1, raw=line, unescaped_pipe=has_extra_pipe)
        )
        if has_extra_pipe:
            issues.append(
                ParseIssue(
                    code="UNESCAPED_PIPE",
                    message="A row contains an unescaped Markdown pipe character",
                    line=table_end + 1,
                )
            )
        table_end += 1

    # Keep the non-table text so serializer can preserve project notes.
    prefix = lines[:table_start]
    suffix = lines[table_end:]
    return ParsedDocument(headers=headers, rows=rows, issues=issues, prefix=prefix, suffix=suffix)


def coerce_rows(document: ParsedDocument) -> tuple[list[dict[str, object]], list[ParseIssue]]:
    """Convert raw rows into task-shaped values without hiding invalid input."""
    tasks: list[dict[str, object]] = []
    issues = list(document.issues)
    for row in document.rows:
        values = row.values
        for field in ("id", "feature", "phase", "task", "status"):
            if not values.get(field, "").strip():
                issues.append(
                    ParseIssue(
                        code="REQUIRED_VALUE_MISSING",
                        message=f"Required value '{field}' is missing",
                        line=row.line,
                        column=field,
                    )
                )
        converted: dict[str, object] = {key: value.strip() for key, value in values.items()}
        for field in ("estimate", "actual"):
            raw = values.get(field, "").strip()
            if raw == "":
                if field == "actual":
                    issues.append(
                        ParseIssue(
                            code="REQUIRED_VALUE_MISSING",
                            message="Required value 'actual' is missing",
                            line=row.line,
                            column=field,
                        )
                    )
                    converted[field] = 0.0
                else:
                    issues.append(
                        ParseIssue(
                            code="REQUIRED_VALUE_MISSING",
                            message="Required value 'estimate' is missing",
                            line=row.line,
                            column=field,
                        )
                    )
                    continue
            else:
                try:
                    converted[field] = float(raw)
                except ValueError:
                    issues.append(
                        ParseIssue(
                            code="INVALID_NUMBER",
                            message=f"{field} must be numeric",
                            line=row.line,
                            column=field,
                        )
                    )
                    continue
        if values.get("owner", "").strip() == "":
            converted["owner"] = None
        if values.get("note", "").strip() == "":
            converted["note"] = None
        if all(
            field in converted
            for field in ("id", "feature", "phase", "task", "estimate", "actual", "status")
        ):
            tasks.append(converted)
    return tasks, issues


def parse_tasks(text: str) -> tuple[list[dict[str, object]], list[ParseIssue]]:
    return coerce_rows(parse_document(text))
