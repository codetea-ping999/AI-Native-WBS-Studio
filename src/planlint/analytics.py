from __future__ import annotations

from collections import defaultdict

from .models import WbsSummary, WbsTask


def summarize(tasks: list[WbsTask]) -> WbsSummary:
    estimate_total = sum(task.estimate for task in tasks)
    actual_total = sum(task.actual for task in tasks)
    done_estimate = sum(task.estimate for task in tasks if task.status == "done")
    by_feature: dict[str, float] = defaultdict(float)
    by_phase: dict[str, float] = defaultdict(float)
    by_owner: dict[str, float] = defaultdict(float)
    by_status: dict[str, int] = defaultdict(int)
    matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for task in tasks:
        by_feature[task.feature] += task.estimate
        by_phase[task.phase] += task.estimate
        by_owner[task.owner or "Unassigned"] += task.estimate
        by_status[task.status] += 1
        matrix[task.feature][task.phase] += 1
    return WbsSummary(
        task_count=len(tasks),
        estimate_total=round(estimate_total, 4),
        actual_total=round(actual_total, 4),
        remaining_total=round(max(estimate_total - actual_total, 0), 4),
        completion_rate=round(done_estimate / estimate_total, 4) if estimate_total else 0,
        by_feature=dict(sorted(by_feature.items())),
        by_phase=dict(sorted(by_phase.items())),
        by_owner=dict(sorted(by_owner.items())),
        by_status=dict(sorted(by_status.items())),
        feature_phase_matrix={
            feature: dict(sorted(phases.items())) for feature, phases in sorted(matrix.items())
        },
    )
