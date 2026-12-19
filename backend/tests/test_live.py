"""Live end-to-end check against the real API and the real ./chroma_db.

Opt-in (costs API calls):  RUN_LIVE=1 uv run python -m pytest tests/test_live.py -v
"""
import os

import pytest

from config import config

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE") != "1" or not config.ANTHROPIC_API_KEY,
    reason="set RUN_LIVE=1 and ANTHROPIC_API_KEY to run live tests",
)

QUESTIONS = [
    "What does lesson 1 of the MCP course say about why MCP is useful?",
    "Explain prompt caching as described in the computer use course",
    "How does query expansion work in the Advanced Retrieval course?",
    "What techniques for prompt compression are covered?",
    "What is an MCP client?",
]


@pytest.fixture(scope="module")
def live_rag():
    from rag_system import RAGSystem
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    old = os.getcwd()
    os.chdir(backend)  # CHROMA_PATH is relative to backend/
    try:
        yield RAGSystem(config)
    finally:
        os.chdir(old)


@pytest.mark.parametrize("question", QUESTIONS)
def test_live_content_query(live_rag, question):
    answer, sources = live_rag.query(question)
    assert answer.strip(), "empty answer"
    assert sources, "content question returned no sources"
