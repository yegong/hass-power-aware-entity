# Contributing

Thank you for helping improve Power Aware Entity.

## Before opening a change

For defects, include the Home Assistant version, integration version, target
domain, relevant diagnostic state, and sanitized logs. For larger behavior
changes, open an issue first so the state semantics can be agreed before code
is written.

## Development workflow

1. Fork the repository and create a focused branch.
2. Install the development dependencies with `pip install -e '.[dev]'`.
3. Add tests for every behavior change.
4. Run `pytest`, `ruff check .`, `ruff format --check .`, and `mypy`.
5. Update `README.md` and `CHANGELOG.md` when user-visible behavior changes.
6. Open a pull request describing the problem, solution, and verification.

Code, comments, tests, documentation, issues, and pull requests use English.
User-facing localization belongs in translation JSON files.

Do not include credentials, private entity names, network addresses, or other
personal Home Assistant data in commits or issue reports.
