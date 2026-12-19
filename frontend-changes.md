# Frontend Changes: Code Quality Tooling

## Overview

Added code quality tooling to the frontend workflow (`frontend/`). Black only formats Python, so the
frontend uses **Prettier**, its HTML/CSS/JS counterpart: an opinionated formatter that leaves no
style choices to argue about. **ESLint** handles JavaScript linting. The backend is unchanged.

## New files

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

## Modified files

- `frontend/index.html`, `frontend/script.js`, `frontend/style.css`: reformatted with Prettier.
  Only whitespace and style changed: trailing whitespace and extra blank lines removed, consistent
  indentation, parentheses around arrow-function parameters, trailing commas in multi-line
  objects/calls, and long HTML attributes wrapped. Behavior is unchanged.
- `.gitignore`: added `frontend/node_modules/`.

## Development scripts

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

## Verification

`npm run quality` passes: all files match Prettier style and ESLint reports no problems.
