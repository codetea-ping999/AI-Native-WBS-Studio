from __future__ import annotations

from copy import deepcopy

from .models import LintResult, PatchImpact, PatchOperation, PatchProposal, ProjectConfig, WbsTask
from .serializer import serialize_text
from .validator import lint_tasks, lint_text


class PatchConflict(ValueError):
    pass


class PatchSourceInvalid(ValueError):
    def __init__(self, lint: LintResult) -> None:
        self.lint = lint
        super().__init__("cannot apply a patch to a WBS with blocking validation errors")


def _operation_id(operation: PatchOperation) -> str | None:
    return operation.task_id or (operation.task.id if operation.task else None)


def apply_operations(tasks: list[WbsTask], operations: list[PatchOperation]) -> list[WbsTask]:
    result = deepcopy(tasks)
    for operation in operations:
        task_id = _operation_id(operation)
        if operation.op == "add":
            if operation.task is None:
                raise PatchConflict("add operation requires task")
            if any(task.id == operation.task.id for task in result):
                raise PatchConflict(f"task ID {operation.task.id} already exists")
            result.append(operation.task)
        elif operation.op == "update":
            if not task_id:
                raise PatchConflict("update operation requires task_id or task")
            matches = [index for index, task in enumerate(result) if task.id == task_id]
            if len(matches) != 1:
                raise PatchConflict(f"task ID {task_id} was not found exactly once")
            index = matches[0]
            current = result[index].model_dump()
            if operation.task is not None:
                current.update(operation.task.model_dump())
            current.update(operation.changes)
            if "id" in operation.changes and operation.changes["id"] != task_id:
                if any(task.id == operation.changes["id"] for task in result):
                    raise PatchConflict(f"task ID {operation.changes['id']} already exists")
            result[index] = WbsTask.model_validate(current)
        elif operation.op == "delete":
            if not task_id:
                raise PatchConflict("delete operation requires task_id or task")
            original_len = len(result)
            result = [task for task in result if task.id != task_id]
            if len(result) == original_len:
                raise PatchConflict(f"task ID {task_id} was not found")
        else:
            raise PatchConflict(f"unsupported operation: {operation.op}")
    return result


def dry_run(
    text: str, proposal: PatchProposal, config: ProjectConfig | None = None
) -> tuple[list[WbsTask], str, PatchImpact]:
    before_tasks, before_lint = lint_text(text, config)
    if not before_lint.valid:
        raise PatchSourceInvalid(before_lint)
    after_tasks = apply_operations(before_tasks, proposal.operations)
    after_markdown = serialize_text(text, after_tasks)
    after_lint = lint_tasks(after_tasks, config)
    before_by_id = {task.id: task for task in before_tasks}
    after_by_id = {task.id: task for task in after_tasks}
    added = [task for task_id, task in after_by_id.items() if task_id not in before_by_id]
    deleted = [task for task_id, task in before_by_id.items() if task_id not in after_by_id]
    updated = [
        task
        for task_id, task in after_by_id.items()
        if task_id in before_by_id and task != before_by_id[task_id]
    ]
    affected = sorted({task.feature for task in added + deleted + updated})
    impact = PatchImpact(
        added=len(added),
        updated=len(updated),
        deleted=len(deleted),
        estimate_delta=round(
            sum(task.estimate for task in after_tasks)
            - sum(task.estimate for task in before_tasks),
            4,
        ),
        actual_delta=round(
            sum(task.actual for task in after_tasks) - sum(task.actual for task in before_tasks), 4
        ),
        affected_features=affected,
        before_lint=before_lint,
        after_lint=after_lint,
    )
    return after_tasks, after_markdown, impact
