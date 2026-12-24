"""API tests (Phase B10).

The app is built with `create_app()` and its `app.state` is filled in by hand (httpx's ASGI
transport doesn't run the lifespan). Most tests use the real database pools (`db` marker),
an in-memory checkpointer and scripted LLMs; the `llm` test runs the real graph.
"""

import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agents import critic_agent, supervisor, writer_agent
from app.agents.schemas import CriticVerdict, Plan, RouteDecision
from app.api.schemas import ResumeRequest
from app.db.connection import Pools
from app.graph.builder import build_graph
from app.graph.streaming import sse, update_events
from app.main import create_app
from app.memory.checkpointer import create_checkpointer

pytestmark = pytest.mark.db

# ---- helpers ----


def parse_sse(text: str) -> list[tuple[str, Any]]:
    """[(event, data)] from an SSE body (comments/pings skipped)."""
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if name:
            events.append((name, json.loads("\n".join(data)) if data else None))
    return events


async def post_stream(
    client: httpx.AsyncClient, url: str, body: dict[str, Any]
) -> list[tuple[str, Any]]:
    async with client.stream("POST", url, json=body) as response:
        assert response.status_code == 200, await response.aread()
        assert response.headers["content-type"].startswith("text/event-stream")
        return parse_sse((await response.aread()).decode())


class Orchestrator:
    def with_structured_output(self, schema: type) -> "Orchestrator":
        self.schema = schema
        return self

    async def ainvoke(self, messages: Any) -> Any:
        if self.schema is Plan:
            return Plan(
                steps=["Write the answer"],
                needs_sql=False,
                needs_research=False,
                needs_analysis=False,
            )
        return RouteDecision(next_agent="writer", task="Write the report.", reasoning="enough")


def Writer() -> GenericFakeChatModel:
    """A chat model that streams its answer word by word (so the stream has tokens)."""
    return GenericFakeChatModel(messages=iter([AIMessage("## Summary\nThe answer.")]))


class Critic:
    def with_structured_output(self, schema: type) -> "Critic":
        return self

    async def ainvoke(self, messages: Any) -> CriticVerdict:
        return CriticVerdict(approved=True)


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supervisor, "_llm", Orchestrator)
    monkeypatch.setattr(writer_agent, "_llm", Writer)
    monkeypatch.setattr(critic_agent, "_llm", Critic)


@pytest.fixture
async def client(db_pools: Pools) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    await create_checkpointer(db_pools.app)  # creates the threads table if needed
    checkpointer = InMemorySaver()
    app.state.pools = db_pools
    app.state.checkpointer = checkpointer
    app.state.graph = build_graph(checkpointer)
    app.state.active_threads = set()
    created: list[str] = []
    app.state.test_threads = created
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=60) as c:
        c.app = app  # type: ignore[attr-defined]
        yield c
    async with db_pools.app.connection() as conn:
        await conn.execute("DELETE FROM threads WHERE thread_id LIKE 'test-api-%'")


def new_thread_id() -> str:
    return f"test-api-{uuid.uuid4().hex[:12]}"


# ---- plain endpoints ----


async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["db"] is True and body["llm_provider"]


async def test_schema_and_suggested_questions(client: httpx.AsyncClient) -> None:
    tables = {t["table"]: t for t in (await client.get("/api/schema")).json()}
    assert {"film", "payment", "rental", "staff"} <= tables.keys()
    staff_columns = {c["name"] for c in tables["staff"]["columns"]}
    assert "password" not in staff_columns and "picture" not in staff_columns
    questions = (await client.get("/api/suggested-questions")).json()
    assert len(questions) == 8 and all(isinstance(q, str) for q in questions)


async def test_thread_create_list_detail_delete(client: httpx.AsyncClient, db_pools: Pools) -> None:
    response = await client.post("/api/threads", json={"title": "My analysis"})
    assert response.status_code == 201
    thread = response.json()
    try:
        assert thread["title"] == "My analysis" and len(thread["thread_id"]) == 32
        listed = (await client.get("/api/threads")).json()
        assert thread["thread_id"] in [t["thread_id"] for t in listed]

        detail = (await client.get(f"/api/threads/{thread['thread_id']}")).json()
        assert detail == {
            "thread_id": thread["thread_id"],
            "title": "My analysis",
            "turns": [],
            "pending_interrupt": None,
        }
        assert (await client.delete(f"/api/threads/{thread['thread_id']}")).json() == {
            "deleted": True
        }
        assert (await client.get(f"/api/threads/{thread['thread_id']}")).status_code == 404
        assert (await client.delete(f"/api/threads/{thread['thread_id']}")).status_code == 404
    finally:
        async with db_pools.app.connection() as conn:
            await conn.execute("DELETE FROM threads WHERE thread_id = %s", (thread["thread_id"],))


async def test_create_thread_without_body(client: httpx.AsyncClient, db_pools: Pools) -> None:
    thread = (await client.post("/api/threads")).json()
    assert thread["title"] == "New chat"
    await client.delete(f"/api/threads/{thread['thread_id']}")


# ---- chat streaming (scripted LLMs) ----


async def test_chat_stream_order_and_detail(client: httpx.AsyncClient, scripted: None) -> None:
    thread_id = new_thread_id()
    events = await post_stream(
        client, "/api/chat", {"thread_id": thread_id, "message": "Hi there?"}
    )
    names = [name for name, _ in events]

    assert names[0] == "run_start" and names[-1] == "done"
    assert events[0][1]["thread_id"] == thread_id
    assert names.index("plan") < names.index("token") < names.index("review") < names.index("final")
    assert ("agent_start", {"agent": "writer", "task": "Writing the report"}) in events
    assert "error" not in names
    final = dict(events)["final"]
    assert final["report"] == "## Summary\nThe answer." and final["sources"] == []
    assert "".join(data["text"] for name, data in events if name == "token") == final["report"]

    # Second question on the same thread, then the turn history.
    await post_stream(client, "/api/chat", {"thread_id": thread_id, "message": "And again?"})
    detail = (await client.get(f"/api/threads/{thread_id}")).json()
    assert detail["title"] == "Hi there?"
    assert [t["question"] for t in detail["turns"]] == ["Hi there?", "And again?"]
    assert all(t["final_report"] == final["report"] and t["plan"] for t in detail["turns"])
    assert detail["pending_interrupt"] is None


async def test_approval_flow_and_conflicts(client: httpx.AsyncClient, scripted: None) -> None:
    thread_id = new_thread_id()
    body = {"thread_id": thread_id, "message": "Plan first?", "require_approval": True}
    events = await post_stream(client, "/api/chat", body)
    names = [name for name, _ in events]
    assert names[-2:] == ["interrupt", "done"] and "final" not in names
    assert dict(events)["interrupt"] == {"type": "plan_approval", "plan": ["Write the answer"]}

    # Waiting: a new question is refused, and the detail shows the pending approval.
    response = await client.post("/api/chat", json={"thread_id": thread_id, "message": "Other?"})
    assert response.status_code == 409 and "approval" in response.json()["detail"]
    detail = (await client.get(f"/api/threads/{thread_id}")).json()
    assert detail["pending_interrupt"]["type"] == "plan_approval"

    edit = {"thread_id": thread_id, "decision": "edit", "plan": ["Write a short answer"]}
    events = await post_stream(client, "/api/chat/resume", edit)
    assert ("plan", {"steps": ["Write a short answer"]}) in events
    assert [name for name, _ in events][-2:] == ["final", "done"]

    # Not waiting any more: resume is refused.
    response = await client.post(
        "/api/chat/resume", json={"thread_id": thread_id, "decision": "approve"}
    )
    assert response.status_code == 409


async def test_reject_sends_cancelled_final(client: httpx.AsyncClient, scripted: None) -> None:
    thread_id = new_thread_id()
    await post_stream(
        client, "/api/chat", {"thread_id": thread_id, "message": "Q?", "require_approval": True}
    )
    events = await post_stream(
        client, "/api/chat/resume", {"thread_id": thread_id, "decision": "reject"}
    )
    assert dict(events)["final"]["report"] == "Request cancelled by user."
    assert events[-1][0] == "done"


async def test_busy_thread_gets_409(client: httpx.AsyncClient) -> None:
    thread_id = new_thread_id()
    client.app.state.active_threads.add(thread_id)  # type: ignore[attr-defined]
    response = await client.post("/api/chat", json={"thread_id": thread_id, "message": "Q?"})
    assert response.status_code == 409 and "already running" in response.json()["detail"]


async def test_stream_error_still_ends_with_done(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Broken:
        async def astream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            raise RuntimeError("graph exploded")
            yield  # pragma: no cover

        async def aget_state(self, config: Any) -> Any:
            return type("Snapshot", (), {"interrupts": ()})()

    client.app.state.graph = Broken()  # type: ignore[attr-defined]
    events = await post_stream(client, "/api/chat", {"thread_id": new_thread_id(), "message": "Q?"})
    assert [name for name, _ in events] == ["run_start", "error", "done"]
    assert "graph exploded" in events[1][1]["message"] and events[1][1]["recoverable"] is False


@pytest.mark.parametrize(
    "body",
    [
        {"thread_id": "t1", "message": "   "},
        {"thread_id": "bad id with spaces", "message": "Q?"},
        {"thread_id": "t1", "message": "x" * 2001},
        {"message": "Q?"},
    ],
)
async def test_chat_validation(client: httpx.AsyncClient, body: dict[str, Any]) -> None:
    assert (await client.post("/api/chat", json=body)).status_code == 422


async def test_resume_validation(client: httpx.AsyncClient) -> None:
    body = {"thread_id": "t1", "decision": "edit", "plan": ["  "]}
    assert (await client.post("/api/chat/resume", json=body)).status_code == 422
    body = {"thread_id": "t1", "decision": "maybe"}
    assert (await client.post("/api/chat/resume", json=body)).status_code == 422


# ---- pure helpers (no database needed, but kept here with the API) ----


def test_resume_value() -> None:
    edit = ResumeRequest(thread_id="t", decision="edit", plan=[" a ", "", "b"])
    assert edit.resume_value() == {"decision": "edit", "plan": ["a", "b"]}
    assert ResumeRequest(thread_id="t", decision="approve", plan=["x"]).resume_value() == {
        "decision": "approve"
    }


def test_update_events() -> None:
    sql_error = {
        "task": "t",
        "sql": "",
        "columns": [],
        "rows": [],
        "row_count": 0,
        "summary": "",
        "error": "boom",
    }
    names = [e["event"] for e in update_events("sql_agent", {"sql_results": [sql_error]})]
    assert names == ["sql", "error"]
    chart = {"title": "c", "type": "bar", "plotly_json": {}}
    names = [
        e["event"] for e in update_events("analyst", {"charts": [chart, chart], "insights": ["i"]})
    ]
    assert names == ["chart", "chart", "insights"]
    review = update_events(
        "critic", {"review_approved": False, "review_issues": ["x"], "revision_count": 1}
    )
    assert json.loads(review[0]["data"]) == {"approved": False, "issues": ["x"], "revision": 1}
    assert update_events("supervisor", {"next_agent": "writer"}) == []
    assert sse("done", {}) == {"event": "done", "data": "{}"}


# ---- live ----


@pytest.mark.llm
async def test_chat_live_stream_ends_with_done(db_pools: Pools) -> None:
    app = create_app()
    checkpointer = await create_checkpointer(db_pools.app)
    app.state.pools, app.state.checkpointer = db_pools, checkpointer
    app.state.graph, app.state.active_threads = build_graph(checkpointer), set()
    thread_id = new_thread_id()
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=300) as c:
            events = await post_stream(
                c, "/api/chat", {"thread_id": thread_id, "message": "How many films are there?"}
            )
            names = [name for name, _ in events]
            assert names[0] == "run_start" and names[-1] == "done" and "error" not in names
            assert "sql" in names and "token" in names and "final" in names
            detail = (await c.get(f"/api/threads/{thread_id}")).json()
            assert detail["turns"][0]["sql_results"][0]["rows"] == [[1000]]
    finally:
        await checkpointer.adelete_thread(thread_id)
        async with db_pools.app.connection() as conn:
            await conn.execute("DELETE FROM threads WHERE thread_id = %s", (thread_id,))
