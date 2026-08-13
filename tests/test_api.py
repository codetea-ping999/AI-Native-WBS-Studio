from fastapi.testclient import TestClient

from planlint.api.main import create_app
from planlint.project_store import ProjectStore


def test_api_wbs_and_patch_flow(tmp_path, sample_wbs: str) -> None:
    project_dir = tmp_path / "sample"
    project_dir.mkdir()
    (project_dir / "project.yaml").write_text("name: Test\nwbs: wbs.md\n", encoding="utf-8")
    (project_dir / "wbs.md").write_text(sample_wbs, encoding="utf-8")
    client = TestClient(create_app(ProjectStore(tmp_path)))

    response = client.get("/api/v1/projects/sample/wbs")
    assert response.status_code == 200
    assert response.json()["summary"]["task_count"] == 9

    proposal = client.post(
        "/api/v1/projects/sample/ai/proposals", json={"prompt": "Add password reset"}
    )
    assert proposal.status_code == 201
    proposal_id = proposal.json()["id"]
    assert proposal.json()["request_id"].startswith("mock-")
    dry_run = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/dry-run")
    assert dry_run.status_code == 200
    assert dry_run.json()["impact"]["added"] == 4
    accepted = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["summary"]["task_count"] == 13


def test_api_error_contract_and_rejected_proposal(tmp_path, sample_wbs: str) -> None:
    project_dir = tmp_path / "sample"
    project_dir.mkdir()
    (project_dir / "project.yaml").write_text("name: Test\nwbs: wbs.md\n", encoding="utf-8")
    wbs_path = project_dir / "wbs.md"
    wbs_path.write_text(sample_wbs, encoding="utf-8")
    client = TestClient(create_app(ProjectStore(tmp_path)))

    created = client.post("/api/v1/projects", json={"name": "New Project"})
    assert created.status_code == 201
    assert created.json()["id"] == "new-project"
    project_ids = {project["id"] for project in client.get("/api/v1/projects").json()}
    assert {"sample", "new-project"}.issubset(project_ids)

    invalid_request = client.post("/api/v1/projects", json={})
    assert invalid_request.status_code == 422
    assert invalid_request.json()["error"]["code"] == "REQUEST_VALIDATION_ERROR"

    missing = client.get("/api/v1/projects/missing/wbs")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    invalid = sample_wbs.replace("| T-001 |", "| T-001 |", 1).replace(
        "| T-002 |", "| T-001 |", 1
    )
    response = client.put("/api/v1/projects/sample/wbs", json={"markdown": invalid})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "WBS_VALIDATION_ERROR"
    assert wbs_path.read_text(encoding="utf-8") == sample_wbs

    lint = client.post("/api/v1/projects/sample/wbs/lint")
    assert lint.status_code == 200
    assert lint.json()["lint"]["valid"] is True
    summary = client.get("/api/v1/projects/sample/wbs/summary")
    assert summary.status_code == 200
    assert summary.json()["summary"]["task_count"] == 9
    git = client.get("/api/v1/projects/sample/git")
    assert git.status_code == 200
    assert git.json()["is_git_repo"] is False

    for export_format, media_type in [
        ("markdown", "text/markdown; charset=utf-8"),
        ("csv", "text/csv; charset=utf-8"),
        (
            "xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
    ]:
        exported = client.get(
            f"/api/v1/projects/sample/export?format={export_format}"
        )
        assert exported.status_code == 200
        assert exported.headers["content-type"] == media_type

    invalid_export = client.get("/api/v1/projects/sample/export?format=pdf")
    assert invalid_export.status_code == 400
    assert invalid_export.json()["error"]["code"] == "INVALID_EXPORT_FORMAT"

    proposal = client.post(
        "/api/v1/projects/sample/ai/proposals", json={"prompt": "Add a release note"}
    ).json()
    proposal_id = proposal["id"]
    rejected = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/reject")
    assert rejected.status_code == 200
    assert rejected.json() == {"id": proposal_id, "status": "rejected"}
    accepted = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/accept")
    assert accepted.status_code == 409
    assert accepted.json()["error"]["code"] == "CONFLICT"

    invalid_source = sample_wbs.replace("| 3 | 2 |", "| bad | 2 |", 1)
    saved_invalid = client.put(
        "/api/v1/projects/sample/wbs",
        json={"markdown": invalid_source, "allow_invalid": True},
    )
    assert saved_invalid.status_code == 200
    proposal = client.post(
        "/api/v1/projects/sample/ai/proposals", json={"prompt": "Add a release note"}
    ).json()
    proposal_id = proposal["id"]

    dry_run = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/dry-run")
    assert dry_run.status_code == 422
    assert dry_run.json()["error"]["code"] == "WBS_VALIDATION_ERROR"

    accepted = client.post(f"/api/v1/projects/sample/ai/proposals/{proposal_id}/accept")
    assert accepted.status_code == 422
    assert accepted.json()["error"]["code"] == "WBS_VALIDATION_ERROR"
    assert wbs_path.read_text(encoding="utf-8") == invalid_source
