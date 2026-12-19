"""API endpoint tests for /api/query, /api/courses and /."""

from conftest import GENERATED_SESSION_ID, SAMPLE_ANSWER


class TestQueryEndpoint:
    def test_query_without_session_creates_one(self, client, mock_rag_system, sample_sources):
        resp = client.post("/api/query", json={"query": "What is MCP?"})

        assert resp.status_code == 200
        body = resp.json()
        assert body == {
            "answer": SAMPLE_ANSWER,
            "sources": sample_sources,
            "session_id": GENERATED_SESSION_ID,
        }
        mock_rag_system.session_manager.create_session.assert_called_once()
        mock_rag_system.query.assert_called_once_with("What is MCP?", GENERATED_SESSION_ID)

    def test_query_with_existing_session_reuses_it(self, client, mock_rag_system):
        resp = client.post("/api/query", json={"query": "Tell me more", "session_id": "abc-123"})

        assert resp.status_code == 200
        assert resp.json()["session_id"] == "abc-123"
        mock_rag_system.session_manager.create_session.assert_not_called()
        mock_rag_system.query.assert_called_once_with("Tell me more", "abc-123")

    def test_query_with_no_sources(self, client, mock_rag_system):
        mock_rag_system.query.return_value = ("General answer", [])

        resp = client.post("/api/query", json={"query": "Hi"})

        assert resp.status_code == 200
        assert resp.json()["sources"] == []

    def test_query_missing_query_field_returns_422(self, client, mock_rag_system):
        resp = client.post("/api/query", json={"session_id": "abc"})

        assert resp.status_code == 422
        mock_rag_system.query.assert_not_called()

    def test_query_wrong_type_returns_422(self, client):
        resp = client.post("/api/query", json={"query": 123})
        assert resp.status_code == 422

    def test_query_invalid_json_returns_422(self, client):
        resp = client.post(
            "/api/query", content="not json", headers={"Content-Type": "application/json"}
        )
        assert resp.status_code == 422

    def test_query_rag_failure_returns_500(self, client, mock_rag_system):
        mock_rag_system.query.side_effect = RuntimeError("Anthropic API unavailable")

        resp = client.post("/api/query", json={"query": "What is MCP?"})

        assert resp.status_code == 500
        assert resp.json()["detail"] == "Anthropic API unavailable"

    def test_query_get_method_not_allowed(self, client):
        assert client.get("/api/query").status_code == 405


class TestCoursesEndpoint:
    def test_courses_returns_stats(self, client, sample_course_titles):
        resp = client.get("/api/courses")

        assert resp.status_code == 200
        assert resp.json() == {
            "total_courses": len(sample_course_titles),
            "course_titles": sample_course_titles,
        }

    def test_courses_empty_catalog(self, client, mock_rag_system):
        mock_rag_system.get_course_analytics.return_value = {
            "total_courses": 0,
            "course_titles": [],
        }

        resp = client.get("/api/courses")

        assert resp.status_code == 200
        assert resp.json() == {"total_courses": 0, "course_titles": []}

    def test_courses_failure_returns_500(self, client, mock_rag_system):
        mock_rag_system.get_course_analytics.side_effect = Exception("ChromaDB error")

        resp = client.get("/api/courses")

        assert resp.status_code == 500
        assert resp.json()["detail"] == "ChromaDB error"

    def test_courses_malformed_analytics_returns_500(self, client, mock_rag_system):
        mock_rag_system.get_course_analytics.return_value = {"total_courses": 1}

        resp = client.get("/api/courses")

        assert resp.status_code == 500

    def test_courses_post_method_not_allowed(self, client):
        assert client.post("/api/courses").status_code == 405


class TestRootEndpoint:
    def test_root_serves_html(self, client):
        resp = client.get("/")

        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/html")
        assert "Course Materials Assistant" in resp.text

    def test_unknown_route_returns_404(self, client):
        assert client.get("/api/does-not-exist").status_code == 404
