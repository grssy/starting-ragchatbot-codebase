"""Shared fixtures for the backend tests.

Backend modules import each other as top-level names (``from config import config``),
so ``backend/`` must be on ``sys.path`` and tests should be run from ``backend/``:

    cd backend && uv run python -m pytest tests -v
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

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
