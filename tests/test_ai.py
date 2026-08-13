import asyncio
import json

import httpx

from planlint.ai import AiOutputSchemaError, OpenAICompatibleProvider
from planlint.models import ProjectConfig, WbsTask


def _task() -> WbsTask:
    return WbsTask(
        id="T-001",
        feature="Auth",
        phase="implementation",
        task="Implement login",
        owner="alice",
        estimate=2,
        actual=0,
        status="todo",
    )


def test_openai_compatible_provider_validates_structured_outputs() -> None:
    captured: list[dict[str, object]] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads((await request.aread()).decode())
        captured.append(body)
        user = json.loads(body["messages"][1]["content"])
        if "prompt" in user:
            content = {
                "summary": "Add a test task",
                "operations": [
                    {
                        "op": "add",
                        "task": {
                            **_task().model_dump(),
                            "id": "T-002",
                            "phase": "test",
                            "task": "Test login",
                        },
                    }
                ],
            }
        else:
            content = {
                "findings": [
                    {
                        "type": "coverage",
                        "severity": "suggestion",
                        "task_ids": ["T-001"],
                        "message": "Add a test task",
                    }
                ]
            }
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(content)}}]},
        )

    provider = OpenAICompatibleProvider(
        "http://provider.test/v1",
        "test-model",
        transport=httpx.MockTransport(handler),
    )

    review = asyncio.run(provider.review([_task()], ProjectConfig(), []))
    proposal = asyncio.run(provider.propose([_task()], ProjectConfig(), "Add a test"))

    assert review.findings[0].type == "coverage"
    assert review.request_id and review.request_id.startswith("ai-")
    assert proposal.operations[0].task is not None
    assert proposal.request_id and proposal.request_id.startswith("ai-")
    assert all(
        "untrusted project data" in message["content"]
        for body in captured
        for message in body["messages"]
        if message["role"] == "system"
    )


def test_openai_compatible_provider_reports_invalid_json() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not-json"}}]},
        )

    provider = OpenAICompatibleProvider(
        "http://provider.test/v1",
        "test-model",
        transport=httpx.MockTransport(handler),
    )

    try:
        asyncio.run(provider.review([_task()], ProjectConfig(), []))
    except AiOutputSchemaError as exc:
        assert "valid JSON" in str(exc)
    else:
        raise AssertionError("expected structured output error")
