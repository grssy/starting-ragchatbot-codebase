"""Shared fixtures for the RAG system test suite.

backend/app.py builds a real RAGSystem (ChromaDB, embedding model, Anthropic
client) and mounts ../frontend as static files at import time, so importing it
in tests is slow and fragile. Instead, ``create_test_app`` rebuilds the same API
surface around an injected (mocked) RAG system and serves a stub page at "/".
"""

from typing import List, Optional
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel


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
