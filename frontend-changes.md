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

## Quality feature: Code Quality Tooling

### Overview

Added code quality tooling to the frontend workflow (`frontend/`). Black only formats Python, so the
frontend uses **Prettier**, its HTML/CSS/JS counterpart: an opinionated formatter that leaves no
style choices to argue about. **ESLint** handles JavaScript linting. The backend is unchanged.

### New files

| File                           | Purpose                                                                                                                                                                 |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `frontend/package.json`        | Dev dependencies (`prettier`, `eslint`, `@eslint/js`, `globals`) and npm scripts for quality checks.                                                                    |
| `frontend/package-lock.json`   | Locked dependency versions.                                                                                                                                             |
| `frontend/.prettierrc.json`    | Formatter settings that match the existing code style: 4-space indent, single quotes, semicolons, 100-column width, LF endings, trailing commas (ES5). JSON/MD use 2 spaces. |
| `frontend/.prettierignore`     | Excludes `node_modules/` and the lockfile.                                                                                                                              |
| `frontend/eslint.config.mjs`   | ESLint flat config: `eslint:recommended` plus `eqeqeq`, `no-var`, `prefer-const`, `curly`, and `no-unused-vars`. Declares browser globals and the CDN-loaded `marked` global. |
| `frontend/.editorconfig`       | Editor-level consistency (UTF-8, LF, final newline, trailing whitespace trimmed, 4-space indent).                                                                     |
| `frontend/.gitattributes`      | Forces LF line endings so Git's `autocrlf` on Windows does not break `format:check`.                                                                                  |
| `frontend/scripts/quality.sh`  | Wrapper script: installs deps if missing, then runs the checks (`--fix` applies fixes).                                                                                 |

### Modified files

- `frontend/index.html`, `frontend/script.js`, `frontend/style.css`: reformatted with Prettier.
  Only whitespace and style changed: trailing whitespace and extra blank lines removed, consistent
  indentation, parentheses around arrow-function parameters, trailing commas in multi-line
  objects/calls, and long HTML attributes wrapped. Behavior is unchanged.
- `.gitignore`: added `frontend/node_modules/`.

### Development scripts

Run these from `frontend/`:

```bash
npm install              # first time only

npm run format           # format all frontend files (like `black .`)
npm run format:check     # check formatting without writing (like `black --check .`)
npm run lint             # run ESLint
npm run lint:fix         # apply ESLint autofixes
npm run quality          # format:check + lint (use in CI / before committing)
npm run quality:fix      # format + lint:fix

./scripts/quality.sh         # same as `npm run quality`, installs deps if needed
./scripts/quality.sh --fix   # same as `npm run quality:fix`
```

### Verification

`npm run quality` passes: all files match Prettier style and ESLint reports no problems.
