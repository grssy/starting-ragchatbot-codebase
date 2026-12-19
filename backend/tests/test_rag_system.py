"""Tests for how RAGSystem (and the /api/query endpoint) handle content questions.

Claude is mocked; the vector store is a real ChromaDB in a temp dir with the fixture course.
"""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from rag_system import RAGSystem
from session_manager import SessionManager

from conftest import (
    EMBEDDING_MODEL,
    FIXTURE_COURSE_TITLE,
    FIXTURE_LESSON_LINKS,
    response,
    text_block,
    tool_use_block,
)


@pytest.fixture(scope="module")
def rag_base(tmp_path_factory, fixture_docs_dir):
    cfg = SimpleNamespace(
        ANTHROPIC_API_KEY="test-key",
        ANTHROPIC_MODEL="test-model",
        EMBEDDING_MODEL=EMBEDDING_MODEL,
        CHUNK_SIZE=800,
        CHUNK_OVERLAP=100,
        MAX_RESULTS=5,
        MAX_HISTORY=2,
        CHROMA_PATH=str(tmp_path_factory.mktemp("rag_chroma")),
    )
    rag = RAGSystem(cfg)
    courses, chunks = rag.add_course_folder(fixture_docs_dir)
    assert courses == 1 and chunks > 0
    return rag


@pytest.fixture
def rag(rag_base):
    """Fresh mocked Claude client and sessions for every test"""
    rag_base.ai_generator.client = MagicMock()
    rag_base.session_manager = SessionManager(2)
    rag_base.tool_manager.reset_sources()
    return rag_base


def script_claude(rag, tool_input, final_text="Healthy soil mixes sand, silt and clay."):
    rag.ai_generator.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("search_course_content", tool_input, id="t1")]),
        response("end_turn", [text_block(final_text)]),
    ]


def test_both_tools_registered(rag):
    names = {d["name"] for d in rag.tool_manager.get_tool_definitions()}
    assert names == {"search_course_content", "get_course_outline"}


def test_content_query_returns_answer_and_sources(rag):
    script_claude(rag, {"query": "soil composition", "course_name": "Gardening", "lesson_number": 1})

    answer, sources = rag.query("What is healthy soil made of?")

    assert answer == "Healthy soil mixes sand, silt and clay."
    assert sources, "content query should return sources"
    assert sources[0] == {"text": f"{FIXTURE_COURSE_TITLE} - Lesson 1", "url": FIXTURE_LESSON_LINKS[1]}

    # The tool result sent back to Claude holds the real retrieved content
    tool_result = rag.ai_generator.client.messages.create.call_args_list[1].kwargs["messages"][2]["content"][0]
    assert "sand, silt and clay" in tool_result["content"]


def test_sources_are_reset_after_query(rag):
    script_claude(rag, {"query": "soil"})
    rag.query("soil?")
    assert rag.tool_manager.get_last_sources() == []


def test_query_without_tool_use_has_no_sources(rag):
    rag.ai_generator.client.messages.create.return_value = response("end_turn", [text_block("2+2=4")])
    answer, sources = rag.query("What is 2+2?")
    assert answer == "2+2=4"
    assert sources == []


def test_session_history_is_recorded_and_sent(rag):
    sid = rag.session_manager.create_session()
    script_claude(rag, {"query": "soil"}, final_text="First answer")
    rag.query("First question", session_id=sid)
    assert rag.session_manager.get_conversation_history(sid) == "User: First question\nAssistant: First answer"

    rag.ai_generator.client.messages.create.reset_mock()
    script_claude(rag, {"query": "water"}, final_text="Second answer")
    rag.query("Second question", session_id=sid)
    system = rag.ai_generator.client.messages.create.call_args_list[0].kwargs["system"]
    assert "User: First question" in system


def test_unexpected_tool_argument_does_not_crash(rag):
    # Claude occasionally invents parameters; that must not become an HTTP 500
    script_claude(rag, {"query": "soil", "course_title": "Gardening"})
    answer, _ = rag.query("Tell me about soil")
    assert answer


# --- API layer -----------------------------------------------------------------

@pytest.fixture
def api_client(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import app as app_module
    return app_module, TestClient(app_module.app)


def test_api_query_success_shape(api_client, monkeypatch):
    app_module, client = api_client
    monkeypatch.setattr(
        app_module.rag_system, "query",
        lambda q, sid: ("answer", [{"text": "Course - Lesson 1", "url": "https://x"}]),
    )
    r = client.post("/api/query", json={"query": "q"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "answer"
    assert body["sources"] == [{"text": "Course - Lesson 1", "url": "https://x"}]
    assert body["session_id"]


def test_api_query_error_returns_500_with_detail(api_client, monkeypatch):
    app_module, client = api_client

    def boom(q, sid):
        raise RuntimeError("something broke")

    monkeypatch.setattr(app_module.rag_system, "query", boom)
    r = client.post("/api/query", json={"query": "q"})
    assert r.status_code == 500
    assert r.json()["detail"] == "something broke"
