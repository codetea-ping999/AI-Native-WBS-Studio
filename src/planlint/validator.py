from __future__ import annotations

from collections import defaultdict

from .models import (
    DEFAULT_PHASES,
    DEFAULT_STATUSES,
    LintFinding,
    LintResult,
    ParseIssue,
    ProjectConfig,
    Severity,
    WbsTask,
)
from .parser import parse_document, parse_tasks


def _finding_from_issue(issue: ParseIssue) -> LintFinding:
    return LintFinding(
        code=issue.code,
        severity=issue.severity,
        message=issue.message,
        line=issue.line,
        column=issue.column,
    )


def validate_tasks(tasks: list[WbsTask], config: ProjectConfig) -> list[LintFinding]:
    findings: list[LintFinding] = []
    by_id: dict[str, list[WbsTask]] = defaultdict(list)
    for task in tasks:
        by_id[task.id].append(task)
        if task.status not in config.statuses:
            findings.append(
                LintFinding(
                    code="INVALID_STATUS",
                    severity=Severity.ERROR,
                    task_ids=[task.id],
                    message=f"Status '{task.status}' is not allowed",
                    suggestion=f"Use one of: {', '.join(config.statuses)}",
                )
            )
        if task.phase not in config.phases:
            findings.append(
                LintFinding(
                    code="UNKNOWN_PHASE",
                    severity=Severity.WARNING,
                    task_ids=[task.id],
                    message=f"Phase '{task.phase}' is not in project configuration",
                    suggestion=f"Use one of: {', '.join(config.phases)}",
                )
            )
        if task.estimate > config.lint.large_task_threshold:
            findings.append(
                LintFinding(
                    code="LARGE_TASK",
                    severity=Severity.WARNING,
                    task_ids=[task.id],
                    message=f"Estimate {task.estimate:g} exceeds threshold {config.lint.large_task_threshold:g}",
                    suggestion="Split the task into smaller, independently verifiable tasks",
                )
            )
        if task.owner is None:
            findings.append(
                LintFinding(
                    code="EMPTY_OWNER",
                    severity=Severity.INFO,
                    task_ids=[task.id],
                    message=f"Task {task.id} has no owner",
                )
            )
    for task_id, duplicate_tasks in by_id.items():
        if len(duplicate_tasks) > 1:
            findings.append(
                LintFinding(
                    code="DUPLICATE_TASK_ID",
                    severity=Severity.ERROR,
                    task_ids=[task_id],
                    message=f"Task ID {task_id} is duplicated",
                )
            )

    features: dict[str, set[str]] = defaultdict(set)
    for task in tasks:
        features[task.feature].add(task.phase)
    for feature, phases in features.items():
        if (
            config.lint.require_design_phase
            and "implementation" in phases
            and "design" not in phases
        ):
            findings.append(
                LintFinding(
                    code="MISSING_DESIGN_PHASE",
                    severity=Severity.WARNING,
                    message=f"Feature '{feature}' has implementation tasks but no design task",
                    suggestion="Add a design task or document why design is not required",
                )
            )
        if config.lint.require_test_phase and "implementation" in phases and "test" not in phases:
            findings.append(
                LintFinding(
                    code="MISSING_TEST_PHASE",
                    severity=Severity.WARNING,
                    message=f"Feature '{feature}' has implementation tasks but no test task",
                    suggestion="Add an integration or unit test task",
                )
            )
    return findings


def lint_text(text: str, config: ProjectConfig | None = None) -> tuple[list[WbsTask], LintResult]:
    config = config or ProjectConfig()
    raw_tasks, parse_issues = parse_tasks(text)
    tasks: list[WbsTask] = []
    findings = [_finding_from_issue(issue) for issue in parse_issues]
    # Detect duplicate IDs from raw rows too, so a malformed duplicate row cannot
    # disappear from the structural lint result merely because another field is invalid.
    raw_document = parse_document(text)
    raw_id_rows: dict[str, list[int]] = defaultdict(list)
    raw_config_findings: list[LintFinding] = []
    for row in raw_document.rows:
        task_id = row.values.get("id", "").strip()
        if task_id:
            raw_id_rows[task_id].append(row.line)
        status = row.values.get("status", "").strip()
        phase = row.values.get("phase", "").strip()
        if status and status not in config.statuses:
            raw_config_findings.append(
                LintFinding(
                    code="INVALID_STATUS",
                    severity=Severity.ERROR,
                    task_ids=[task_id] if task_id else [],
                    message=f"Status '{status}' is not allowed",
                    line=row.line,
                    column="status",
                    suggestion=f"Use one of: {', '.join(config.statuses)}",
                )
            )
        if phase and phase not in config.phases:
            raw_config_findings.append(
                LintFinding(
                    code="UNKNOWN_PHASE",
                    severity=Severity.WARNING,
                    task_ids=[task_id] if task_id else [],
                    message=f"Phase '{phase}' is not in project configuration",
                    line=row.line,
                    column="phase",
                    suggestion=f"Use one of: {', '.join(config.phases)}",
                )
            )
    duplicate_ids = {task_id for task_id, lines in raw_id_rows.items() if len(lines) > 1}
    for task_id in sorted(duplicate_ids):
        findings.append(
            LintFinding(
                code="DUPLICATE_TASK_ID",
                severity=Severity.ERROR,
                task_ids=[task_id],
                message=f"Task ID {task_id} is duplicated",
                line=raw_id_rows[task_id][0],
            )
        )
    raw_config_keys = {(finding.code, tuple(finding.task_ids)) for finding in raw_config_findings}
    findings.extend(raw_config_findings)
    for raw in raw_tasks:
        try:
            tasks.append(WbsTask.model_validate(raw))
        except Exception as exc:
            # Pydantic messages are included for line-independent model errors. Raw parsing
            # errors already carry row/column context above.
            findings.append(
                LintFinding(code="TASK_SCHEMA_ERROR", severity=Severity.ERROR, message=str(exc))
            )
    findings.extend(
        finding
        for finding in validate_tasks(tasks, config)
        if not (
            finding.code == "DUPLICATE_TASK_ID"
            and finding.task_ids
            and finding.task_ids[0] in duplicate_ids
        )
        and (finding.code, tuple(finding.task_ids)) not in raw_config_keys
    )
    result = LintResult(
        valid=not any(f.severity == Severity.ERROR for f in findings),
        findings=findings,
        task_count=len(tasks),
    )
    return tasks, result


def lint_tasks(tasks: list[WbsTask], config: ProjectConfig | None = None) -> LintResult:
    config = config or ProjectConfig()
    findings = validate_tasks(tasks, config)
    return LintResult(
        valid=not any(f.severity == Severity.ERROR for f in findings),
        findings=findings,
        task_count=len(tasks),
    )


def default_config() -> ProjectConfig:
    return ProjectConfig(phases=list(DEFAULT_PHASES), statuses=list(DEFAULT_STATUSES))
