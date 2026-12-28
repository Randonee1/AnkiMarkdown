# Contributing to AnkiMarkdown

To change your own shortcuts, edit [`shortcuts`](anki_markdown/config.md#shortcuts) under **Tools → Add-ons → AnkiMarkdown → Config**, save and reopen the editor.

For source changes, use Python 3.13 and uv. From the repository root, set up the environment with `uv sync --locked` and run the unit tests after edits.

```bash
uv run --locked python -m unittest discover -s tests -v
```

For UI changes, also run the relevant [integration tests](README.md#run-the-tests). Each script builds its own temporary package. No separate build or version bump is needed.

- Tools menu, editor shortcuts or math preview — `uv run --locked python tests/installed_smoke.py`
- Browser link menus and clipboard — `uv run --locked python tests/browser_links_smoke.py`
- Tags in previews and review — `uv run --locked python tests/tags_smoke.py`

Add a regression test for a bug fix. Use disposable profiles and invented notes. Keep collection data, logs, local settings and build output out of Git. Check screenshots for identifiers.

Keep documentation in English. Describe the change, tested Anki version and commands you ran. When adding a dependency, update the lockfile, package allowlist and [third-party notices](THIRD_PARTY.md). Check `git diff --cached` before committing.

For releases, follow [Prepare a local release](README.md#prepare-a-local-release).
