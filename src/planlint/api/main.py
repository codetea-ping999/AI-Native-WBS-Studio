from __future__ import annotations

import os
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from ..ai import AiOutputSchemaError, AiProvider, build_ai_provider
from ..analytics import summarize
from ..git_adapter import GitAdapter
from ..models import AiReviewResult, PatchDryRun, PatchProposal, ProjectConfig, ProjectInfo
from ..patches import PatchConflict, PatchSourceInvalid, dry_run
from ..project_store import ProjectStore
from ..validator import lint_text


class WbsUpdateRequest(BaseModel):
    markdown: str
    allow_invalid: bool = False


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class AiReviewRequest(BaseModel):
    instruction: str | None = None


class AiProposalRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)


class WbsResponse(BaseModel):
    project: ProjectInfo
    config: ProjectConfig
    markdown: str
    tasks: list[dict[str, Any]]
    lint: dict[str, Any]
    summary: dict[str, Any]
    git: dict[str, Any]


def error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


def create_app(store: ProjectStore | None = None, ai_provider: AiProvider | None = None) -> FastAPI:
    project_store = store or ProjectStore(os.getenv("WBS_PROJECT_ROOT", "examples"))
    provider = ai_provider or build_ai_provider()
    proposals: dict[str, tuple[str, PatchProposal]] = {}
    proposal_status: dict[str, str] = {}

    app = FastAPI(title="AI-Native WBS Studio API", version="0.1.0")

    @app.exception_handler(RequestValidationError)
    async def request_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_payload(
                "REQUEST_VALIDATION_ERROR",
                "Request validation failed",
                {"errors": exc.errors()},
            ),
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail and "message" in detail:
            code = str(detail["code"])
            message = str(detail["message"])
            details = detail.get("details")
        else:
            code = {
                400: "BAD_REQUEST",
                404: "NOT_FOUND",
                409: "CONFLICT",
                422: "VALIDATION_ERROR",
                502: "UPSTREAM_ERROR",
            }.get(exc.status_code, "API_ERROR")
            message = str(detail)
            details = None
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, message, details),
            headers=exc.headers,
        )
    origins = [
        origin.strip()
        for origin in os.getenv(
            "WBS_CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3100,http://127.0.0.1:3100",
        ).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def context(project_id: str):
        try:
            return project_store.get(project_id)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=404, detail=f"Project '{project_id}' was not found"
            ) from exc

    def current(project_id: str):
        ctx = context(project_id)
        markdown = project_store.read_wbs(project_id)
        tasks, lint = lint_text(markdown, ctx.config)
        return ctx, markdown, tasks, lint

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/projects", response_model=list[ProjectInfo])
    async def list_projects() -> list[ProjectInfo]:
        return project_store.list_projects()

    @app.post("/api/v1/projects", response_model=ProjectInfo, status_code=201)
    async def create_project(request: CreateProjectRequest) -> ProjectInfo:
        return project_store.create(request.name).info

    @app.get("/api/v1/projects/{project_id}/wbs", response_model=WbsResponse)
    async def get_wbs(project_id: str) -> WbsResponse:
        ctx, markdown, tasks, lint = current(project_id)
        return WbsResponse(
            project=ctx.info,
            config=ctx.config,
            markdown=markdown,
            tasks=[task.model_dump() for task in tasks],
            lint=lint.model_dump(),
            summary=summarize(tasks).model_dump(),
            git=GitAdapter(ctx.path).snapshot(),
        )

    @app.put("/api/v1/projects/{project_id}/wbs", response_model=WbsResponse)
    async def update_wbs(project_id: str, request: WbsUpdateRequest) -> WbsResponse:
        ctx = context(project_id)
        tasks, lint = lint_text(request.markdown, ctx.config)
        if not lint.valid and not request.allow_invalid:
            return JSONResponse(
                status_code=422,
                content=error_payload(
                    "WBS_VALIDATION_ERROR",
                    "WBS contains blocking validation errors",
                    lint.model_dump(),
                ),
            )
        project_store.save_wbs(project_id, request.markdown)
        return await get_wbs(project_id)

    @app.post("/api/v1/projects/{project_id}/wbs/lint")
    async def lint_wbs(project_id: str) -> dict[str, Any]:
        _, _, tasks, lint = current(project_id)
        return {"lint": lint.model_dump(), "summary": summarize(tasks).model_dump()}

    @app.get("/api/v1/projects/{project_id}/wbs/summary")
    async def get_summary(project_id: str) -> dict[str, Any]:
        _, _, tasks, lint = current(project_id)
        return {"summary": summarize(tasks).model_dump(), "lint": lint.model_dump()}

    @app.get("/api/v1/projects/{project_id}/export")
    async def export_wbs(project_id: str, format: str = "csv") -> Response:
        from ..exporter import to_csv, to_xlsx

        _, markdown, tasks, lint = current(project_id)
        if not lint.valid:
            return JSONResponse(
                status_code=422,
                content=error_payload(
                    "WBS_VALIDATION_ERROR",
                    "Cannot export a WBS with blocking validation errors",
                    lint.model_dump(),
                ),
            )
        if format == "markdown":
            return Response(
                content=markdown,
                media_type="text/markdown",
                headers={"Content-Disposition": "attachment; filename=wbs.md"},
            )
        if format == "csv":
            return Response(
                content=to_csv(tasks),
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=wbs.csv"},
            )
        if format == "xlsx":
            return Response(
                content=to_xlsx(tasks),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": "attachment; filename=wbs.xlsx"},
            )
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_EXPORT_FORMAT",
                "message": "format must be markdown, csv, or xlsx",
            },
        )

    @app.post("/api/v1/projects/{project_id}/ai/review", response_model=AiReviewResult)
    async def ai_review(project_id: str, request: AiReviewRequest) -> AiReviewResult:
        ctx, _, tasks, lint = current(project_id)
        try:
            return await provider.review(tasks, ctx.config, lint.findings, request.instruction)
        except (ValidationError, AiOutputSchemaError) as exc:
            raise HTTPException(
                status_code=502,
                detail={"code": "AI_OUTPUT_SCHEMA_ERROR", "message": str(exc)},
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail={"code": "AI_PROVIDER_ERROR", "message": str(exc)}
            ) from exc

    @app.post(
        "/api/v1/projects/{project_id}/ai/proposals", response_model=PatchProposal, status_code=201
    )
    async def create_proposal(project_id: str, request: AiProposalRequest) -> PatchProposal:
        ctx, _, tasks, _ = current(project_id)
        try:
            proposal = await provider.propose(tasks, ctx.config, request.prompt)
        except (ValidationError, AiOutputSchemaError) as exc:
            raise HTTPException(
                status_code=502,
                detail={"code": "AI_OUTPUT_SCHEMA_ERROR", "message": str(exc)},
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail={"code": "AI_PROVIDER_ERROR", "message": str(exc)}
            ) from exc
        proposal = proposal.model_copy(update={"id": uuid4().hex})
        proposals[proposal.id] = (project_id, proposal)
        proposal_status[proposal.id] = "pending"
        return proposal

    def stored_proposal(project_id: str, proposal_id: str) -> PatchProposal:
        stored = proposals.get(proposal_id)
        if stored is None or stored[0] != project_id:
            raise HTTPException(status_code=404, detail="Proposal was not found")
        return stored[1]

    @app.get(
        "/api/v1/projects/{project_id}/ai/proposals/{proposal_id}", response_model=PatchProposal
    )
    async def get_proposal(project_id: str, proposal_id: str) -> PatchProposal:
        context(project_id)
        return stored_proposal(project_id, proposal_id)

    @app.post(
        "/api/v1/projects/{project_id}/ai/proposals/{proposal_id}/dry-run",
        response_model=PatchDryRun,
    )
    async def dry_run_proposal(project_id: str, proposal_id: str) -> PatchDryRun:
        ctx, markdown, _, _ = current(project_id)
        proposal = stored_proposal(project_id, proposal_id)
        try:
            _, after_markdown, impact = dry_run(markdown, proposal, ctx.config)
        except PatchSourceInvalid as exc:
            return JSONResponse(
                status_code=422,
                content=error_payload(
                    "WBS_VALIDATION_ERROR",
                    "Cannot apply a proposal to a WBS with blocking validation errors",
                    exc.lint.model_dump(),
                ),
            )
        except PatchConflict as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "PATCH_CONFLICT", "message": str(exc)},
            ) from exc
        return PatchDryRun(
            proposal=proposal,
            before_markdown=markdown,
            after_markdown=after_markdown,
            impact=impact,
        )

    @app.post(
        "/api/v1/projects/{project_id}/ai/proposals/{proposal_id}/accept",
        response_model=WbsResponse,
    )
    async def accept_proposal(project_id: str, proposal_id: str) -> WbsResponse:
        ctx, markdown, _, _ = current(project_id)
        proposal = stored_proposal(project_id, proposal_id)
        if proposal_status.get(proposal_id) != "pending":
            raise HTTPException(status_code=409, detail="Proposal is not pending")
        try:
            _, after_markdown, impact = dry_run(markdown, proposal, ctx.config)
        except PatchSourceInvalid as exc:
            return JSONResponse(
                status_code=422,
                content=error_payload(
                    "WBS_VALIDATION_ERROR",
                    "Cannot apply a proposal to a WBS with blocking validation errors",
                    exc.lint.model_dump(),
                ),
            )
        except PatchConflict as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "PATCH_CONFLICT", "message": str(exc)},
            ) from exc
        if not impact.after_lint.valid:
            return JSONResponse(
                status_code=422,
                content=error_payload(
                    "WBS_VALIDATION_ERROR",
                    "Patch would create blocking validation errors",
                    impact.after_lint.model_dump(),
                ),
            )
        project_store.save_wbs(project_id, after_markdown)
        proposal_status[proposal_id] = "accepted"
        return await get_wbs(project_id)

    @app.post("/api/v1/projects/{project_id}/ai/proposals/{proposal_id}/reject")
    async def reject_proposal(project_id: str, proposal_id: str) -> dict[str, str]:
        context(project_id)
        stored_proposal(project_id, proposal_id)
        proposal_status[proposal_id] = "rejected"
        return {"id": proposal_id, "status": "rejected"}

    @app.get("/api/v1/projects/{project_id}/git")
    async def git_snapshot(project_id: str) -> dict[str, object]:
        ctx = context(project_id)
        return GitAdapter(ctx.path).snapshot()

    return app


app = create_app()
