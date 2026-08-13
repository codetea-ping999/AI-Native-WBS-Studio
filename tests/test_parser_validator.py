from planlint.models import ProjectConfig, Severity
from planlint.parser import parse_tasks
from planlint.serializer import serialize_text
from planlint.validator import lint_text


def test_parse_sample_wbs(sample_wbs: str) -> None:
    tasks, issues = parse_tasks(sample_wbs)
    assert len(tasks) == 9
    assert issues == []
    assert tasks[0]["id"] == "T-001"


def test_escaped_pipe_is_preserved() -> None:
    text = """| id | feature | phase | task | owner | estimate | actual | status | note |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n| T-001 | Auth | design | API \\| contract | bob | 1 | 0 | todo | A \\| B |\n"""
    tasks, issues = parse_tasks(text)
    assert not issues
    assert tasks[0]["task"] == "API | contract"
    assert tasks[0]["note"] == "A | B"


def test_lint_detects_duplicate_and_missing_test() -> None:
    text = """| id | feature | phase | task | owner | estimate | actual | status | note |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n| T-001 | Auth | implementation | Build | bob | 12 | 0 | todo | |\n| T-001 | Auth | implementation | Build 2 | bob | bad | 0 | wrong | |\n"""
    _, result = lint_text(text, ProjectConfig())
    codes = {finding.code for finding in result.findings}
    assert not result.valid
    assert {"DUPLICATE_TASK_ID", "INVALID_NUMBER", "MISSING_TEST_PHASE", "LARGE_TASK"}.issubset(
        codes
    )
    assert any(f.severity == Severity.ERROR for f in result.findings)


def test_lint_reports_missing_actual_and_invalid_status_even_on_bad_number() -> None:
    text = """| id | feature | phase | task | owner | estimate | actual | status | note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-001 | Auth | unknown | Build | bob | bad |  | wrong | |
"""
    _, result = lint_text(text, ProjectConfig())
    codes = {finding.code for finding in result.findings}
    assert {"INVALID_NUMBER", "REQUIRED_VALUE_MISSING", "INVALID_STATUS", "UNKNOWN_PHASE"}.issubset(
        codes
    )


def test_serializer_round_trip_preserves_document_context_and_escaped_values() -> None:
    text = """# Project notes

Keep this context.

| id | feature | phase | task | owner | estimate | actual | status | note |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| T-001 | Auth | design | API \\| contract | bob | 1 | 0 | todo | A \\| B |

## Follow-up
"""
    tasks, issues = parse_tasks(text)
    assert not issues

    serialized = serialize_text(text, tasks)
    restored, restored_issues = parse_tasks(serialized)

    assert not restored_issues
    assert restored == tasks
    assert serialized.startswith("# Project notes\n\nKeep this context.")
    assert "## Follow-up" in serialized


def test_parser_reports_structural_errors_with_lines() -> None:
    text = """Intro

| id | feature | phase | task | owner | estimate | actual | status | note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-001 | Auth | design | Incomplete | bob | 1 | 0 |
"""
    _, result = lint_text(text, ProjectConfig())
    mismatch = next(finding for finding in result.findings if finding.code == "COLUMN_COUNT_MISMATCH")
    assert mismatch.line == 5
    assert mismatch.severity == Severity.ERROR
