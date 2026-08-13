from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

REQUIRED_COLUMNS = (
    "id",
    "feature",
    "phase",
    "task",
    "owner",
    "estimate",
    "actual",
    "status",
    "note",
)
DEFAULT_PHASES = ("requirement", "design", "implementation", "test", "release")
DEFAULT_STATUSES = ("todo", "doing", "done", "blocked")


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    SUGGESTION = "suggestion"


class WbsTask(BaseModel):
    """One and only one task row in the WBS."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    feature: str = Field(min_length=1)
    phase: str = Field(min_length=1)
    task: str = Field(min_length=1)
    owner: str | None = None
    estimate: float = Field(ge=0)
    actual: float = Field(default=0, ge=0)
    status: str = Field(min_length=1)
    note: str | None = None

    @field_validator("id", "feature", "phase", "task", "status", mode="before")
    @classmethod
    def strip_required_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("owner", "note", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: Any) -> Any:
        if value is None:
            return None
        value = str(value).strip()
        return value or None


class ProjectConfig(BaseModel):
    name: str = "WBS Project"
    wbs: str = "wbs.md"
    phases: list[str] = Field(default_factory=lambda: list(DEFAULT_PHASES))
    statuses: list[str] = Field(default_factory=lambda: list(DEFAULT_STATUSES))
    lint: "LintConfig" = Field(default_factory=lambda: LintConfig())


class LintConfig(BaseModel):
    large_task_threshold: float = Field(default=10, ge=0)
    require_test_phase: bool = True
    require_design_phase: bool = True


class ParseIssue(BaseModel):
    code: str
    message: str
    line: int | None = None
    column: str | None = None
    severity: Severity = Severity.ERROR


class LintFinding(BaseModel):
    code: str
    severity: Severity
    message: str
    task_ids: list[str] = Field(default_factory=list)
    line: int | None = None
    column: str | None = None
    suggestion: str | None = None


class LintResult(BaseModel):
    valid: bool
    findings: list[LintFinding] = Field(default_factory=list)
    task_count: int = 0

    @property
    def error_count(self) -> int:
        return sum(f.severity == Severity.ERROR for f in self.findings)


class WbsSummary(BaseModel):
    task_count: int
    estimate_total: float
    actual_total: float
    remaining_total: float
    completion_rate: float
    by_feature: dict[str, float]
    by_phase: dict[str, float]
    by_owner: dict[str, float]
    by_status: dict[str, int]
    feature_phase_matrix: dict[str, dict[str, int]]


class PatchOperation(BaseModel):
    op: Literal["add", "update", "delete"]
    task: WbsTask | None = None
    task_id: str | None = None
    changes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("task_id")
    @classmethod
    def normalize_task_id(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_shape(self) -> "PatchOperation":
        if self.op == "add" and self.task is None:
            raise ValueError("add operation requires task")
        if self.op in {"update", "delete"} and not (self.task_id or self.task):
            raise ValueError(f"{self.op} operation requires task_id or task")
        if self.op == "delete" and (self.changes or self.task and self.task_id):
            raise ValueError("delete operation only accepts task_id or task")
        if self.op == "update" and self.task and self.task_id and self.task.id != self.task_id:
            raise ValueError("update task_id must match task.id")
        return self


class PatchProposal(BaseModel):
    id: str | None = None
    summary: str
    operations: list[PatchOperation] = Field(min_length=1)
    provider: str = "mock"
    model: str = "deterministic-reviewer"
    request_id: str | None = None


class PatchImpact(BaseModel):
    added: int = 0
    updated: int = 0
    deleted: int = 0
    estimate_delta: float = 0
    actual_delta: float = 0
    affected_features: list[str] = Field(default_factory=list)
    before_lint: LintResult
    after_lint: LintResult


class PatchDryRun(BaseModel):
    proposal: PatchProposal
    before_markdown: str
    after_markdown: str
    impact: PatchImpact


class AiFinding(BaseModel):
    type: str
    severity: Severity
    task_ids: list[str] = Field(default_factory=list)
    message: str
    suggestion: str | None = None


class AiReviewResult(BaseModel):
    findings: list[AiFinding] = Field(default_factory=list)
    provider: str = "mock"
    model: str = "deterministic-reviewer"
    request_id: str | None = None


class ProjectInfo(BaseModel):
    id: str
    name: str
    path: str
    wbs: str
