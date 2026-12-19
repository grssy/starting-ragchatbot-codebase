# Frontend Changes

## Testing feature (backend API tests)

This feature changed only the backend testing setup. No files under `frontend/` were changed.

### What was changed

#### `pyproject.toml`
- Added `pytest` and `httpx` as dev dependencies with `uv add --dev`. FastAPI's `TestClient` needs `httpx`.
- Added `[tool.pytest.ini_options]`:
  - `testpaths = ["backend/tests"]`
  - `pythonpath = ["backend"]`
  - `addopts = "-v --tb=short"`
  - a filter that ignores `DeprecationWarning`

#### `backend/tests/conftest.py` (new)
- Sample test data: course titles, an answer, sources and a session id.
- `create_test_app(rag_system)` builds a FastAPI app with the same endpoints as `backend/app.py`: `POST /api/query`, `GET /api/courses` and `GET /`. It does **not** mount `../frontend` as static files and does not load documents at startup. Instead, `/` returns a small stand-in HTML page. Importing `backend/app.py` would start a real `RAGSystem` (ChromaDB, embeddings, Anthropic) and fail on the missing static folder.
- Fixtures: `mock_rag_system` (a `MagicMock` that returns normal successful results), `test_app`, `client` (a `TestClient`), `sample_course_titles` and `sample_sources`.

#### `backend/tests/test_api.py` (new): 15 tests
- **`/api/query`**: creating a session when none is given; reusing a given `session_id`; an empty sources list; 422 for a missing field, a wrong type or bad JSON; 500 with the error detail when the RAG system fails; 405 for GET.
- **`/api/courses`**: stats come back correctly; an empty catalog; 500 when analytics fail or return bad data; 405 for POST.
- **`/`**: returns HTML; unknown routes return 404.

### Running

```
uv run pytest
```

## UI feature: Dark/Light Theme Toggle

### Summary
Added a sun/moon toggle button in the top-right corner that switches the UI between the existing dark theme and a new light theme. Theme switching is driven by CSS custom properties and a `data-theme` attribute on the `<html>` element.

### Files Changed

#### `frontend/index.html`
- `<html>` now starts with `data-theme="dark"`.
- Added a small inline script in `<head>` that applies the saved theme (`localStorage.theme`), or the OS preference (`prefers-color-scheme`) when nothing is saved, **before first paint**, so the page doesn't flash.
- Added the `#themeToggle` button (fixed top-right) with inline SVG sun and moon icons (`aria-hidden`). The button is a native `<button>`, so it can be reached with Tab and activated with Enter/Space. It has a dynamic `aria-label` and `title`.
- Bumped the cache-busting versions of `style.css` and `script.js` to `v=10`.

#### `frontend/style.css`
- **New variables** in `:root` (dark): `--code-bg`, `--welcome-shadow`, `--error-text`, `--success-text`, `--toggle-shadow`, plus `color-scheme: dark`.
- **Light theme** block `[data-theme="light"]` overrides every color variable:
  - Background `#f8fafc`, surface `#ffffff`, surface-hover `#eef2f7`
  - Text primary `#0f172a`, text secondary `#475569` (both WCAG AA on light surfaces)
  - Border `#e2e8f0`, primary `#2563eb` / hover `#1d4ed8`
  - Softer shadows, lighter code background, darker error (`#b91c1c`) and success (`#15803d`) text for contrast
- **Smooth transitions**: while switching, the `html.theme-transition` class briefly animates background, text, border, shadow and SVG colors (0.3s). It is only active while switching, so it doesn't interfere with existing hover animations or page load.
- **Toggle button styles**: a 44px round button that uses the theme variables and matches the existing hover, lift and focus-ring style. The sun and moon icons cross-fade with a rotate/scale animation.
- `prefers-reduced-motion: reduce` turns off the toggle and theme-transition animations.
- Replaced hard-coded colors with variables: inline/block code background, welcome-message shadow, error and success message text.
- Fix: blockquote border used an undefined `var(--primary)`; it now uses `var(--primary-color)`.

#### `frontend/script.js`
- `applyTheme(theme)`: sets `data-theme` on `<html>` and updates the button's `aria-label`/`title` ("Switch to light theme" / "Switch to dark theme").
- `setupThemeToggle()`: runs on `DOMContentLoaded`. It syncs the label with the current theme. On click it adds the temporary `theme-transition` class (removed after 350ms), toggles the theme and saves the choice to `localStorage`.

### Behavior
- Dark theme shows a **sun** icon (click to go light). Light theme shows a **moon** icon (click to go dark).
- The choice is remembered between visits. On a first visit the OS color-scheme preference is used.
- Checked in a browser: both themes render correctly, keyboard activation (Tab + Enter) switches the theme, and the focus ring is visible.
