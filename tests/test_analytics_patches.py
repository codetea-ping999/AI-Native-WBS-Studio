from pydantic import ValidationError

from planlint.analytics import summarize
from planlint.exporter import to_csv, to_xlsx
from planlint.models import PatchOperation, PatchProposal, WbsTask
from planlint.patches import PatchConflict, PatchSourceInvalid, apply_operations, dry_run
from planlint.validator import lint_text


def test_summary(sample_wbs: str) -> None:
    tasks, result = lint_text(sample_wbs)
    assert result.valid
    summary = summarize(tasks)
    assert summary.task_count == 9
    assert summary.estimate_total == 24
    assert summary.actual_total == 6
    assert summary.by_status["done"] == 2
    assert summary.feature_phase_matrix["Authentication"]["test"] == 1


def test_patch_dry_run_adds_task(sample_wbs: str) -> None:
    tasks, _ = lint_text(sample_wbs)
    task = WbsTask(
        id="T-010",
        feature="Authentication",
        phase="test",
        task="Test reset",
        estimate=1,
        actual=0,
        status="todo",
    )
    proposal = PatchProposal(summary="Add test", operations=[PatchOperation(op="add", task=task)])
    after_tasks, after_markdown, impact = dry_run(sample_wbs, proposal)
    assert len(after_tasks) == len(tasks) + 1
    assert "T-010" in after_markdown
    assert impact.added == 1
    assert impact.estimate_delta == 1


def test_patch_conflict_on_duplicate(sample_wbs: str) -> None:
    tasks, _ = lint_text(sample_wbs)
    duplicate = WbsTask(
        id="T-001",
        feature="Auth",
        phase="test",
        task="Duplicate",
        estimate=1,
        actual=0,
        status="todo",
    )
    try:
        apply_operations(tasks, [PatchOperation(op="add", task=duplicate)])
    except PatchConflict as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("expected PatchConflict")


def test_patch_dry_run_refuses_an_invalid_source_wbs(sample_wbs: str) -> None:
    invalid = sample_wbs.replace("| 3 | 2 |", "| bad | 2 |", 1)
    task = WbsTask(
        id="T-010",
        feature="Authentication",
        phase="test",
        task="Test reset",
        estimate=1,
        actual=0,
        status="todo",
    )
    proposal = PatchProposal(summary="Add test", operations=[PatchOperation(op="add", task=task)])

    try:
        dry_run(invalid, proposal)
    except PatchSourceInvalid as exc:
        assert not exc.lint.valid
        assert "INVALID_NUMBER" in {finding.code for finding in exc.lint.findings}
    else:
        raise AssertionError("expected invalid patch source error")


def test_exports_are_readable(sample_wbs: str) -> None:
    tasks, _ = lint_text(sample_wbs)
    csv_data = to_csv(tasks)
    assert csv_data.startswith("id,feature,phase,task,owner,estimate,actual,status,note")
    xlsx_data = to_xlsx(tasks)
    assert xlsx_data[:2] == b"PK"


def test_patch_operation_rejects_incomplete_structured_operations() -> None:
    try:
        PatchOperation(op="add")
    except ValidationError as exc:
        assert "add operation requires task" in str(exc)
    else:
        raise AssertionError("expected add operation validation error")

    try:
        PatchProposal(summary="empty", operations=[])
    except ValidationError as exc:
        assert "at least 1 item" in str(exc)
    else:
        raise AssertionError("expected empty proposal validation error")


def test_five_thousand_task_wbs_can_be_linted_and_summarized() -> None:
    header = (
        "| id | feature | phase | task | owner | estimate | actual | status | note |\n"
        "| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |\n"
    )
    rows = "".join(
        f"| T-{index:05d} | Feature {index % 10} | requirement | Task {index} | alice | 1 | 0 | todo | |\n"
        for index in range(1, 5001)
    )

    tasks, result = lint_text(header + rows)
    assert result.valid
    assert len(tasks) == 5000
    assert summarize(tasks).task_count == 5000
