# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A RAG chatbot that answers questions about course transcripts. It has a FastAPI backend, a ChromaDB vector store (`all-MiniLM-L6-v2` embeddings) and Claude, used through the `anthropic` SDK with tool use. The frontend is vanilla HTML/JS, served by the same FastAPI app. Requires Python 3.13 and `uv`.

## Commands

```bash
uv sync                                   # install dependencies into .venv
cd backend && uv run uvicorn app:app --reload --port 8000   # run the server
./run.sh                                  # same as above, from repo root (Git Bash on Windows)
```

- **Always use `uv` for all dependency management, never `pip` directly.**
  - Add or remove packages with `uv add <pkg>` / `uv remove <pkg>` (`uv add --dev <pkg>` for dev-only tools).
  - Sync the environment with `uv sync`; after changing `pyproject.toml`, update the lockfile with `uv lock`.
  - Always run Python files with uv: `uv run <file>.py` (or `uv run python <file>.py`), never `python <file>.py`. The same goes for tools and modules, e.g. `uv run uvicorn ...`, `uv run python -m ...`.
  - Do not use `pip install`, `python -m pip` or bare `python`. Do not create a `requirements.txt`. Do not edit dependency lists in `pyproject.toml` by hand when `uv add` / `uv remove` can do it.
  - Commit `uv.lock` together with any `pyproject.toml` change.
- UI: http://localhost:8000; API docs: http://localhost:8000/docs
- Requires `ANTHROPIC_API_KEY` in `.env` at the repo root (see `.env.example`).
- **Always start the server from `backend/`.** `app.py` uses the relative paths `../docs` and `../frontend`, and `config.py` uses `./chroma_db`. Those resolve against the working directory.
- There are no tests, linter or formatter configured. Root `main.py` is an unused placeholder.

## Architecture

All backend modules live in `backend/` and import each other as top-level modules (`from config import config`), so they only resolve when run from that directory.

`RAGSystem` (`rag_system.py`) is the composition root. It builds `DocumentProcessor`, `VectorStore`, `AIGenerator` and `SessionManager`, and registers `CourseSearchTool` in a `ToolManager`. `app.py` creates one global `RAGSystem` and exposes two endpoints: `POST /api/query` and `GET /api/courses`.

### Query flow (tool-based, not classic RAG)

Retrieval is **not** done before calling the model. Claude decides whether to search:

1. `RAGSystem.query()` wraps the user query in a prompt and gets the session history as a plain string.
2. `AIGenerator.generate_response()` calls Claude with the `search_course_content` tool (`tool_choice: auto`). The conversation history is appended to the **system prompt**, not sent as message turns.
3. If `stop_reason == "tool_use"`, `_handle_tool_execution()` runs the tool through `ToolManager`. It then makes a **second call without tools**, so only one tool round is possible per query. The system prompt also tells the model to do at most one search.
4. Sources reach the API through side-channel state: `CourseSearchTool._format_results()` sets `self.last_sources`. `RAGSystem` reads it with `tool_manager.get_last_sources()` and then calls `reset_sources()`. Any new tool that should report sources must expose a `last_sources` attribute.

To add a tool, subclass `Tool` (`search_tools.py`), implement `get_tool_definition()` (Anthropic tool schema) and `execute(**kwargs)`, and register it in `RAGSystem.__init__`.

### Vector store: two collections

- `course_catalog`: one record per course. The embedded document is the course **title**, which is also the ID. Lesson metadata is stored as a JSON string (`lessons_json`), because Chroma metadata must be flat.
- `course_content`: one record per chunk, with metadata `course_title`, `lesson_number` and `chunk_index`.

`VectorStore.search()` first resolves a fuzzy `course_name` to an exact title, using semantic search on `course_catalog` (top-1, no threshold). It then queries `course_content` with a `where` filter on title and/or lesson.

### Ingestion

On startup, `app.py` calls `add_course_folder("../docs")`. Courses whose title already exists in ChromaDB are skipped. **To pick up edits to a course file, delete `backend/chroma_db/`** (or call with `clear_existing=True`).

`DocumentProcessor` expects this text format. `.pdf` and `.docx` are accepted by extension but read as plain UTF-8 text:

```
Course Title: <title>
Course Link: <url>
Course Instructor: <name>

Lesson 0: <lesson title>
Lesson Link: <url>
<transcript...>
```

Chunking is sentence-based. Whole sentences are packed up to `CHUNK_SIZE` (800 chars), with sentence-level overlap up to `CHUNK_OVERLAP` (100). The "finalize lesson" logic is duplicated: once inside the line loop and once after it for the last lesson. The two copies add different context prefixes to chunks, so keep them in sync when changing either.

### Sessions

`SessionManager` is in memory only, with IDs `session_N` from a counter, and is lost on restart. It keeps the last `MAX_HISTORY` exchanges. The frontend stores the `session_id` returned by the first `/api/query` response and sends it on later requests.

## Configuration

All tunables are in `backend/config.py`: model (`ANTHROPIC_MODEL`), embedding model, chunk size and overlap, `MAX_RESULTS`, `MAX_HISTORY`, `CHROMA_PATH`. `AIGenerator` hardcodes `temperature=0` and `max_tokens=800`.
