# Frontend Changes

This feature changed only the backend testing setup. No files under `frontend/` were changed.

## What was changed

### `pyproject.toml`
- Added `pytest` and `httpx` as dev dependencies with `uv add --dev`. FastAPI's `TestClient` needs `httpx`.
- Added `[tool.pytest.ini_options]`:
  - `testpaths = ["backend/tests"]`
  - `pythonpath = ["backend"]`
  - `addopts = "-v --tb=short"`
  - a filter that ignores `DeprecationWarning`

### `backend/tests/conftest.py` (new)
- Sample test data: course titles, an answer, sources and a session id.
- `create_test_app(rag_system)` builds a FastAPI app with the same endpoints as `backend/app.py`: `POST /api/query`, `GET /api/courses` and `GET /`. It does **not** mount `../frontend` as static files and does not load documents at startup. Instead, `/` returns a small stand-in HTML page. Importing `backend/app.py` would start a real `RAGSystem` (ChromaDB, embeddings, Anthropic) and fail on the missing static folder.
- Fixtures: `mock_rag_system` (a `MagicMock` that returns normal successful results), `test_app`, `client` (a `TestClient`), `sample_course_titles` and `sample_sources`.

### `backend/tests/test_api.py` (new): 15 tests
- **`/api/query`**: creating a session when none is given; reusing a given `session_id`; an empty sources list; 422 for a missing field, a wrong type or bad JSON; 500 with the error detail when the RAG system fails; 405 for GET.
- **`/api/courses`**: stats come back correctly; an empty catalog; 500 when analytics fail or return bad data; 405 for POST.
- **`/`**: returns HTML; unknown routes return 404.

## Running

```
uv run pytest
```
