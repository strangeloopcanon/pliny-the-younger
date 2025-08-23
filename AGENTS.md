# Repository Guidelines

## Project Structure & Module Organization
- Current files: `idea.md` (vision/notes), `workflows.docx` (process draft).
- Add new planning docs under `docs/` (Markdown preferred). Binary assets (images, diagrams) go in `assets/`.
- When code is introduced, use `src/` for implementation and `tests/` mirroring the `src/` layout. Example: `src/pliny/module.py` → `tests/pliny/test_module.py`.

## Build, Test, and Development Commands
- No build system is configured yet. When adding code, include a `Makefile` with:
  - `make setup`: install dependencies.
  - `make lint`: run linters/formatters.
  - `make test`: run the test suite with coverage.
- If a language-specific toolchain is adopted, document exact commands in `README.md` (e.g., `pytest -q`, `npm test`).

## Coding Style & Naming Conventions
- Markdown: one sentence per line, use `kebab-case` filenames (e.g., `research-notes.md`). Prefer `# Title Case` headings.
- Python (if used): 4-space indent, type hints, `black` + `ruff` + `mypy`. Package name `pliny_the_younger`.
- JavaScript/TypeScript (if used): `eslint` + `prettier`; use `camelCase` for variables, `PascalCase` for components/classes.
- Keep functions small and pure; prefer explicit names (verbs for functions, nouns for modules).

## Testing Guidelines
- Place tests under `tests/` with clear, deterministic unit tests. Name tests `test_*.py` (Python) or `*.spec.ts` (TS).
- Aim for ≥80% line coverage; include integration tests for critical flows.
- Provide fixtures under `tests/fixtures/` and use factories/builders to reduce duplication.

## Commit & Pull Request Guidelines
- Use Conventional Commits: `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`, `ci:`.
- Commits: small, focused, and imperative mood. Example: `feat: add quote parsing to letters`.
- PRs: include purpose, scope, screenshots (if UI), and linked issues. Add notes on testing and potential risks.

## Security & Configuration Tips
- Never commit secrets. Use `.env` and commit a redacted `.env.example`.
- Use Git LFS for binaries larger than ~5 MB (e.g., images, diagrams).
- Add `.editorconfig` to enforce basics (indentation, newline).

## Agent-Specific Instructions
- Prefer incremental changes with clear diffs. Update relevant docs alongside code.
- Before large restructures, open an issue proposing the plan and impact.
