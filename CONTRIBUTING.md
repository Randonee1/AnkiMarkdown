# Contributing to AnkiMarkdown

Use Python 3.13 and uv. Run these commands from the repository root.

```bash
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

Add a regression test for a bug fix. For editor, browser or reviewer changes, run the relevant [installed add-on tests](README.md#run-the-tests) as well. Use disposable profiles and invented notes. Keep collection data, logs, local settings and build output out of Git. Check screenshots for identifiers.

Keep documentation in English. Describe the change, tested Anki version and commands you ran. When adding a dependency, update the lockfile, package allowlist and [third-party notices](THIRD_PARTY.md). Check `git diff --cached` before committing.
