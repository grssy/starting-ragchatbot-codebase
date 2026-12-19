"""Tests for CourseSearchTool.execute (search_tools.py)"""
from unittest.mock import MagicMock

from config import config
from search_tools import CourseSearchTool
from vector_store import SearchResults

from conftest import FIXTURE_COURSE_LINK, FIXTURE_COURSE_TITLE, FIXTURE_LESSON_LINKS


def make_results(docs_and_meta):
    return SearchResults(
        documents=[d for d, _ in docs_and_meta],
        metadata=[m for _, m in docs_and_meta],
        distances=[0.1] * len(docs_and_meta),
    )


# --- Unit tests: mocked VectorStore -------------------------------------------

class TestExecuteWithMockStore:
    def setup_method(self):
        self.store = MagicMock()
        self.store.get_lesson_link.side_effect = lambda title, n: f"https://x/{title}/{n}"
        self.store.get_course_link.return_value = "https://x/course"
        self.tool = CourseSearchTool(self.store)

    def test_passes_arguments_to_store_search(self):
        self.store.search.return_value = make_results([])
        self.tool.execute(query="soil", course_name="Garden", lesson_number=1)
        self.store.search.assert_called_once_with(query="soil", course_name="Garden", lesson_number=1)

    def test_formats_results_with_course_and_lesson_header(self):
        self.store.search.return_value = make_results([
            ("Doc A", {"course_title": "Course X", "lesson_number": 2}),
            ("Doc B", {"course_title": "Course Y", "lesson_number": None}),
        ])
        out = self.tool.execute(query="anything")
        assert out == "[Course X - Lesson 2]\nDoc A\n\n[Course Y]\nDoc B"

    def test_sets_last_sources_with_lesson_links(self):
        self.store.search.return_value = make_results([
            ("Doc A", {"course_title": "Course X", "lesson_number": 2}),
        ])
        self.tool.execute(query="anything")
        assert self.tool.last_sources == [{"text": "Course X - Lesson 2", "url": "https://x/Course X/2"}]

    def test_source_falls_back_to_course_link(self):
        self.store.get_lesson_link.side_effect = None
        self.store.get_lesson_link.return_value = None
        self.store.search.return_value = make_results([
            ("Doc A", {"course_title": "Course X", "lesson_number": 3}),
        ])
        self.tool.execute(query="anything")
        assert self.tool.last_sources == [{"text": "Course X - Lesson 3", "url": "https://x/course"}]

    def test_returns_store_error_verbatim(self):
        self.store.search.return_value = SearchResults.empty("No course found matching 'Zzz'")
        assert self.tool.execute(query="q", course_name="Zzz") == "No course found matching 'Zzz'"

    def test_empty_results_message_includes_filters(self):
        self.store.search.return_value = make_results([])
        out = self.tool.execute(query="q", course_name="Garden", lesson_number=4)
        assert out == "No relevant content found in course 'Garden' in lesson 4."


# --- Integration tests: real ChromaDB with the fixture course -----------------

def test_config_max_results_is_positive():
    # MAX_RESULTS=0 makes every search return nothing
    assert config.MAX_RESULTS > 0


class TestExecuteWithRealStore:
    def test_unfiltered_query_returns_content(self, fixture_store):
        tool = CourseSearchTool(fixture_store)
        out = tool.execute(query="how often should tomatoes be watered")
        assert "Tomatoes need deep watering" in out
        assert tool.last_sources, "sources should be populated"

    def test_fuzzy_course_name_resolves(self, fixture_store):
        tool = CourseSearchTool(fixture_store)
        out = tool.execute(query="compost", course_name="Gardening")
        assert f"[{FIXTURE_COURSE_TITLE}" in out
        assert "Compost" in out

    def test_course_and_lesson_filter(self, fixture_store):
        tool = CourseSearchTool(fixture_store)
        out = tool.execute(query="soil", course_name="Gardening", lesson_number=1)
        assert out.startswith(f"[{FIXTURE_COURSE_TITLE} - Lesson 1]")
        assert all(s["text"] == f"{FIXTURE_COURSE_TITLE} - Lesson 1" for s in tool.last_sources)
        assert tool.last_sources[0]["url"] == FIXTURE_LESSON_LINKS[1]

    def test_lesson_without_link_uses_course_link(self, fixture_store):
        tool = CourseSearchTool(fixture_store)
        tool.execute(query="watering", course_name="Gardening", lesson_number=2)
        assert tool.last_sources[0]["url"] == FIXTURE_COURSE_LINK
