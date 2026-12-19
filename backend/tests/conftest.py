"""Shared fixtures for the backend tests.

Backend modules import each other as top-level names (``from config import config``),
so ``backend/`` must be on ``sys.path`` and tests should be run from ``backend/``:

    cd backend && uv run python -m pytest tests -v
"""
import os
import sys
from types import SimpleNamespace
from typing import List, Optional
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from document_processor import DocumentProcessor  # noqa: E402
from vector_store import VectorStore  # noqa: E402

EMBEDDING_MODEL = "all-MiniLM-L6-v2"

FIXTURE_COURSE_TITLE = "Gardening Fundamentals for Testers"
FIXTURE_COURSE_LINK = "https://example.com/courses/gardening"
FIXTURE_LESSON_LINKS = {
    0: "https://example.com/courses/gardening/lesson/0",
    1: "https://example.com/courses/gardening/lesson/1",
    # Lesson 2 deliberately has no link: sources must fall back to the course link
}

FIXTURE_COURSE_TEXT = f"""Course Title: {FIXTURE_COURSE_TITLE}
Course Link: {FIXTURE_COURSE_LINK}
Course Instructor: Test Instructor

Lesson 0: Introduction
Lesson Link: {FIXTURE_LESSON_LINKS[0]}
Welcome to the gardening course. In this course you will learn how plants grow. We will cover soil, water and sunlight.

Lesson 1: Soil Composition
Lesson Link: {FIXTURE_LESSON_LINKS[1]}
Healthy soil is a mix of sand, silt and clay. Compost adds organic matter to the soil. Earthworms aerate the soil and improve drainage.

Lesson 2: Watering Schedules
Tomatoes need deep watering two or three times per week. Watering in the early morning reduces evaporation. Overwatering causes root rot in most vegetables.
"""


def write_fixture_course(folder) -> str:
    path = os.path.join(str(folder), "gardening.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(FIXTURE_COURSE_TEXT)
    return path


@pytest.fixture(scope="session")
def fixture_docs_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("docs")
    write_fixture_course(folder)
    return str(folder)


@pytest.fixture(scope="session")
def fixture_store(tmp_path_factory, fixture_docs_dir):
    """A real ChromaDB VectorStore in a temp dir, loaded with the fixture course"""
    store = VectorStore(str(tmp_path_factory.mktemp("chroma")), EMBEDDING_MODEL, max_results=5)
    processor = DocumentProcessor(chunk_size=800, chunk_overlap=100)
    course, chunks = processor.process_course_document(
        os.path.join(fixture_docs_dir, "gardening.txt")
    )
    store.add_course_metadata(course)
    store.add_course_content(chunks)
    return store


# --- Fake Anthropic responses -------------------------------------------------

def text_block(text):
    return SimpleNamespace(type="text", text=text)


def thinking_block(thinking="internal reasoning"):
    return SimpleNamespace(type="thinking", thinking=thinking, signature="sig")


def tool_use_block(name, input, id="toolu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id)


def response(stop_reason, content):
    return SimpleNamespace(stop_reason=stop_reason, content=content)


@pytest.fixture
def mock_client():
    """A MagicMock standing in for anthropic.Anthropic()"""
    return MagicMock()

# =============================================================================
# API test support
#
# backend/app.py builds a real RAGSystem (ChromaDB, embedding model, Anthropic
# client) and mounts ../frontend as static files at import time, so importing it
# in tests is slow and fragile. Instead, `create_test_app` rebuilds the same API
# surface around an injected (mocked) RAG system and serves a stub page at "/".
# =============================================================================

# --- Test data ---------------------------------------------------------------

SAMPLE_COURSE_TITLES = [
    "Building Towards Computer Use with Anthropic",
    "MCP: Build Rich-Context AI Apps with Anthropic",
]

SAMPLE_ANSWER = "MCP is a protocol that standardizes how applications provide context to LLMs."

SAMPLE_SOURCES = [
    "MCP: Build Rich-Context AI Apps with Anthropic - Lesson 1",
    "MCP: Build Rich-Context AI Apps with Anthropic - Lesson 2",
]

GENERATED_SESSION_ID = "session_1"


# --- Models (mirror backend/app.py) -------------------------------------------

class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    sources: List[str]
    session_id: str


class CourseStats(BaseModel):
    total_courses: int
    course_titles: List[str]


# --- Test app factory ---------------------------------------------------------

def create_test_app(rag_system) -> FastAPI:
    """Build a FastAPI app with the same endpoints as backend/app.py,
    without static file mounting or startup document loading."""
    app = FastAPI(title="Course Materials RAG System (test)")

    @app.post("/api/query", response_model=QueryResponse)
    async def query_documents(request: QueryRequest):
        try:
            session_id = request.session_id
            if not session_id:
                session_id = rag_system.session_manager.create_session()
            answer, sources = rag_system.query(request.query, session_id)
            return QueryResponse(answer=answer, sources=sources, session_id=session_id)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/api/courses", response_model=CourseStats)
    async def get_course_stats():
        try:
            analytics = rag_system.get_course_analytics()
            return CourseStats(
                total_courses=analytics["total_courses"],
                course_titles=analytics["course_titles"],
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/", response_class=HTMLResponse)
    async def root():
        # Stand-in for the StaticFiles mount serving frontend/index.html
        return "<!DOCTYPE html><html><head><title>Course Materials Assistant</title></head><body></body></html>"

    return app


# --- Fixtures -----------------------------------------------------------------

@pytest.fixture
def sample_course_titles():
    return list(SAMPLE_COURSE_TITLES)


@pytest.fixture
def sample_sources():
    return list(SAMPLE_SOURCES)


@pytest.fixture
def mock_rag_system():
    """A RAGSystem stand-in with happy-path return values."""
    rag = MagicMock()
    rag.session_manager.create_session.return_value = GENERATED_SESSION_ID
    rag.query.return_value = (SAMPLE_ANSWER, list(SAMPLE_SOURCES))
    rag.get_course_analytics.return_value = {
        "total_courses": len(SAMPLE_COURSE_TITLES),
        "course_titles": list(SAMPLE_COURSE_TITLES),
    }
    return rag


@pytest.fixture
def test_app(mock_rag_system):
    return create_test_app(mock_rag_system)


@pytest.fixture
def client(test_app):
    with TestClient(test_app) as c:
        yield c
