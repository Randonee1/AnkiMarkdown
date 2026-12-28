# AnkiMarkdown

Write Markdown in Anki Desktop's **Add** and **Browse** windows. Click **MD** beside a field to edit the source and see the formatted text update above it.

**[Download AnkiMarkdown 0.7.2](https://github.com/Randonee1/AnkiMarkdown/releases/download/v0.7.2/AnkiMarkdown-0.7.2.ankiaddon)** · [Release notes and checksums](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.7.2) · [Installation](#install-and-make-your-first-card) · [Build from source](#build-from-source)

![Anki's Add window showing a Python list slice above its Markdown source, with the result marked as a cloze](docs/markdown-editor.png)

In review, you can read the code and predict the result before choosing **Show Answer**.

![The same Python card in review, with a blue placeholder where the result will appear](docs/cloze-review.png)

## Install and make your first card

Use **Anki Desktop 26.11** with its default Qt editor. This is the version tested on Linux. The add-on declares 26.11 as the minimum and depends on the editor's internal structure. Newer versions need testing. The experimental editor opened with Shift is unsupported. Menus, editor controls and messages follow Anki's language. Chinese locales use Chinese and all other locales use English. Changing the interface language does not rewrite notes or templates.

The older [v0.4.0 preview](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.4.0) includes the cloze tools and checks from [v0.3.0](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.3.0). These versions share a package ID, note type and templates with 0.7.2. Install only one at a time.

1. Start with a fresh Anki profile or back up your existing collection. Download [AnkiMarkdown-0.7.2.ankiaddon](https://github.com/Randonee1/AnkiMarkdown/releases/download/v0.7.2/AnkiMarkdown-0.7.2.ankiaddon). Installing the package requires no separate Python environment, custom template, media script or other add-on.
2. In **Tools → Add-ons**, choose **Install from file**, select the package and confirm. Check that **AnkiMarkdown** is enabled, then quit and restart Anki. Installing an update uses the same package ID. Startup does not migrate notes or change sync settings.
3. Open **Tools** and choose **AnkiMarkdown · Create Note Type** to create the note type in this collection. Run it once per collection. It leaves an existing type of that name untouched, even if the fields differ.
4. Choose **Add**, select the **AnkiMarkdown** note type and pick a deck. Click **MD** beside **Content** and enter the following question.

   ```markdown
   What is **two plus three**?
   ```

5. Put `Five.` in **Extra** and click **Add**. Close the Add window. Open the deck and choose **Study Now**. On a fresh deck the question should show **two plus three** in bold. Choose **Show Answer** to see *Five.* below the question. Rate the card to finish the review.
6. For a cloze card, enter `A triangle has {{c1::three}} sides.` in the **Content** Markdown pane of a new note. Leave **Extra** blank. Add it and check in **Browse → Preview** that the front hides the word and the back reveals it. Turn off **Back Side Only** if necessary.

**Can't see MD?** Check that the add-on loaded after restart and that you selected the generated type. Built-in Basic and Cloze notes do not get a Markdown pane. Typing literal asterisks into the rich-text editor does not apply Markdown formatting. By default the source pane starts closed. To open it automatically, see [Configuration](anki_markdown/config.md).

## Write and edit

Click **MD** for Markdown or **<>** for HTML. Click the active button again to close the source pane. Each field can use a different mode.

You can also edit the rendered text directly. It uses the note type's card CSS for fonts, spacing, headings, code and theme colors. Editor styling stays out of your fields. Cloze markers remain visible while editing.

An optional first line beginning with `# ` sets the title. The body supports tables, strikethrough, code, images and MathJax. Use `<u>key point</u>`, `2<sup>10</sup>` or `H<sub>2</sub>O` for underline, superscript or subscript. Other raw HTML tags display as text. Bold text can end in Chinese punctuation immediately before the next word.

````markdown
# C++ vectors

A vector stores values in a **dynamic array**.

```cpp
std::vector<int> values{1, 2, 3};
```

How do you count the elements? {{c1::`values.size()`}}
````

### Clozes in text and code

Select an answer in **Content** and press `Ctrl+Shift+C`. The same number hides multiple answers on one card. Different numbers create separate cards. Select both deletions in `{{c1::red}} and {{c2::blue}}` and press `Ctrl+Shift+G` to reveal them together. Place the cursor in *blue* and press `Ctrl+Shift+U` to remove just that deletion. Check the intended card grouping before merging numbers on notes you have studied.

Try selecting `std::vector<int>`, an entire fenced block or a few lines inside it. The shortcut wraps single-line code containing a scope operator in backticks and places markers outside a whole fence. Inside a fence it escapes conflicting characters as `\::` and `\}`. The card shows the original characters. Handwritten clozes inside code can still use Anki hints. Syntax highlighting continues on both sides of the deletion.

A fence language such as `cpp` or `python` appears at the top right of the block. Both editor and reviewer read `data-language` on `pre.md-code`. Omit the language for plain code. For older blocks from *Syntax Highlighting for Code*, the Markdown view infers a language from the token colors. Correct the fence if needed. Saving an edit in Markdown converts the block. Adjacent inline code spans gain a space so that Markdown can distinguish them.

### Clozes in math

Use `$x^2$` or `\(x^2\)` inline and `$$x^2$$` or `\[x^2\]` for display math. Select the complete command and arguments, such as `\sqrt{x}` in `$y=\sqrt{x}+5$`, and press `Ctrl+Shift+C`. The result is `$y={{c1::\sqrt{x} }}+5$`. Keep the space between the TeX brace and the closing cloze braces when typing by hand. Try `$x={{c1::3::one_two}}+{{c2::5}}$` for a text hint and two cards.

With the add-on enabled, review and browser preview hide the typeset answer for the current number and underline its position. Long hints reserve space on both sides. The back emphasizes the answer with the usual cloze color, weight and a faint line. A deletion across alignment cells or rows gets a line in each cell. The full note preview reveals every answer.

This effect reads **Content** at display time on supported templates. It requires no migration or changes to existing media. Unsupported templates, embedded HTML in math or a mismatch between the field and the card can fall back to native rendering. If MathJax cannot mark the answer reliably, a line masks it. Disabling the add-on restores the template's normal behavior. Existing backticks stay in the note.

### Keyboard shortcuts

The formatting keys follow [Typora](https://support.typora.io/Shortcut-Keys/) conventions where possible. For macOS key names, read Ctrl as Command and Alt as Option. The quote command avoids the system shortcut on `Q`. While the Markdown pane has focus, its commands take priority over browser actions such as flagging, marking and changing note type.

| Action | Default in the Markdown pane |
| --- | --- |
| Show or hide Markdown for this field | `Ctrl+Alt+M` |
| Switch to HTML | `Ctrl+Shift+X` |
| Bold, italic, underline | `Ctrl+B`, `Ctrl+I`, `Ctrl+U` |
| Strikethrough | `Alt+Shift+5` |
| Inline code | `Ctrl+/` or <code>Ctrl+Shift+`</code>. A multiline selection becomes a block. The shortcut also works in rich text on other note types. |
| Insert or edit a link | `Ctrl+K` |
| Heading level 1–6, paragraph | `Ctrl+1` through `Ctrl+6`, `Ctrl+0` |
| Numbered list, bullet list | `Ctrl+Shift+[`, `Ctrl+Shift+]` |
| Block quote | `Ctrl+Shift+.` |
| Fenced code, display math | `Ctrl+Shift+K`, `Ctrl+Shift+M` |
| New cloze, reuse a number | `Ctrl+Shift+C`, `Ctrl+Alt+Shift+C` in **Content** |
| Remove a cloze | `Ctrl+Shift+U` removes the innermost one at the cursor or complete deletions in the selection. |
| Group clozes | `Ctrl+Shift+G` assigns the first selected number to the selected independent deletions. Other numbers stay as they are. |
| Edit the current hint | `Ctrl+Shift+H`. Enter saves, an empty hint removes it and Esc cancels. |
| Remove all clozes from Content | `Ctrl+Alt+U` keeps the answers and removes the markers and hints. Undo with `Ctrl+Z`. |
| Find in this field | `Ctrl+F` starts with a single-line selection. Enter finds the next match, Shift+Enter finds the previous one and Esc closes the bar. |
| Replace | `Ctrl+H`. In the replacement box, Enter replaces one literal, case-sensitive match and Shift+Enter replaces all in the field. Ctrl+Enter stays available for Add. |
| Undo, redo | `Ctrl+Z`, `Ctrl+Y` or `Ctrl+Shift+Z`. Replace All takes one undo. |

- Repeat a formatting command inside a span to remove the formatting. At its end, move outside the markers to keep typing. With no selection, the command acts on an English word under the cursor or inserts an empty pair elsewhere.
- Format several lines at once. Inline commands skip list markers, blank lines, tables and code blocks. Type `*`, `_`, `~`, `$` or a backtick around selected text to wrap it. Press `*` twice for bold.
- Press Enter to continue a list. An empty item moves up one level or ends the list. Shift+Enter adds a line break. Tab nests an item under the previous one and Shift+Tab promotes it. When a level change is unavailable, Anki can move to the next field.
- Opening brackets and backticks insert a matching character. Backspace removes empty pairs. Three backticks at the start of a line insert the closing fence. Type a language and press Enter to start the code. Enter continues indentation. Tab and Shift+Tab indent or outdent one or more lines.
- Paste a PNG screenshot to save it in the current collection's media folder. Use the rich-text editor for other formats.

Customize formatting, cloze and toggle keys under **Tools → Add-ons → AnkiMarkdown → Config**. [Configuration](anki_markdown/config.md) lists the settings and action names.

## Link notes and cards

In **Browse**, right-click a single row. The last two commands are **Copy Note Link** followed by **Copy Card Link**. In cards mode, the latter targets the selected card, including its cloze number. In notes mode, a single card is copied directly. For multiple cards, select by cloze number and card ID and confirm. Canceling, selecting nothing or selecting multiple rows leaves the clipboard unchanged.

The **Notes** menu also has an AnkiMarkdown submenu for all cards of the note. It marks the current card in cards mode and preserves gaps in the original numbering.

Paste into any visible Markdown field and edit the caption in brackets. These IDs illustrate the syntax. Copy links from your own collection to try them.

```markdown
[Shapes](anki://note/10001)
[Triangles](anki://card/20001)
```

- Select text and paste a link or address to keep the selection as its caption. Alternatively press `Ctrl+K` and paste between the parentheses. Inside an existing link, the shortcut selects its target.
- Click a note link in rich text, preview or review to open a read-only window showing the last saved title, content, supporting fields and tags with answers revealed. Follow links from there. Opening the same note reuses the window. Esc closes it.
- Ctrl-click or Command-click a note link to search the browser by `nid:`. A card link searches by `cid:` and switches to cards mode if needed. Links resolve only within the open collection. A missing target produces a message.
- The caption uses the title when suitable. A missing title or a title with a cloze gets a generic label and ID. The answer fields are never used. Brackets are escaped. Code spans, fenced code and escaped examples remain literal.
- Older `[label](cidd…)` and `nidd…` links, fragments and common Link Cards HTML are recognized. New links use markup such as `<a class="go" data-anki-ref="anki://note/10001" href="#anki://note/10001">Shapes</a>`. The fragment keeps navigation on the page. Without the add-on, the text remains readable. New destinations omit legacy prefixes to avoid a second conversion. Installation does not rewrite old notes.

## Search by tag

In review or preview, a tag such as `Science::Space::Planets` appears as **Science › Space › Planets**. Each segment searches its path and descendants. For example, **Space** finds `Science::Space` and all tags below it.

- Click to search the collection in the browser. The search waits for the double-click interval. Flipping or switching cards cancels a pending click.
- Double-click the same segment to restrict the search to the card's deck and subdecks. A filtered card uses its original deck. In a full note window, the first card by ordinal supplies the deck.
- Hover for the full path or right-click any segment to copy the full `::` path. Use Tab to focus a segment, then Enter or Space to search. Hold Shift to restrict the search to the deck. Review shortcuts resume when focus leaves the tags.
- Set `clickable_tags` to `false` to keep the labels without the interaction. Reopen the preview or change cards to apply it.

These features work without Clickable Tags or Link Cards Notes. Tag controls apply only to recognized tag bars on the supported six-field types. Older `{{clickable::Tags}}` and `{{Tags}}` bars are adapted for display without changing the saved template, tags, notes or custom CSS.

## Storage and compatibility

The **AnkiMarkdown** note type is based on Cloze. It comes with both card faces, styles and scripts. Leave the six fields in this order.

| Field | Purpose |
| --- | --- |
| `Content` | Question or cloze text, rendered as HTML on both sides |
| `Extra` | Answer or further explanation on the back |
| `Memory Aid` | Optional reminder on the back |
| `Reference` | Optional sources on the back |
| `Title` | Sort field derived from the optional opening heading |
| `Markdown` | Encoded source and checksums for edited fields, kept separate from cloze and media detection |

- The first four fields hold HTML. Saved cards can be reviewed without the add-on. Internal link navigation, interactive tags and enhanced math clozes require it. Editing internal fields on another device can affect card generation.
- **Browse** saves automatically. **Add** creates a note only when you click **Add**. Ordinary questions use a hidden `{{c1::}}` marker. The editor hides it and starts real deletions at `c1`.
- Opening a pane leaves the original HTML intact. After rich-text or HTML edits, the add-on derives Markdown from the new HTML. A cached source cannot silently replace changed HTML from another device. Complex tables and custom layouts can lose formatting during conversion. If a warning appears, use the restore HTML control before switching notes to recover the HTML from before the Markdown edit.
- After a short pause, the pane warns about unfinished fences or clozes, empty answers, some C++ hint conflicts, unrecognized numbering, possible empty cards and missing local images. These checks do not block saving, delete cards or fetch remote images. Check handwritten `::` hints in preview. After removing numbers, inspect **Tools → Empty Cards** for leftover cards before discarding any study history.
- New templates place `{{Tags}}` inside a final `<plaintext` section to keep special characters literal. Add custom template content **before** this section. Without the add-on, new templates show plain tags and older templates retain their previous behavior.

### Existing development setups

A pre-existing cloze type named `Anki` also works if it has the exact field names and order above. Only that type gets the additional empty-question guard. It requires a question on Add and retains the last valid question in Browse while saving other fields. Types such as `Anki-Basic`, `Anki-Cloze` and `Function` keep their usual editors.

The optional development split editor shares link editing, live preview and tag navigation. A deck search uses the current cloze's deck and asks you to save an unsaved card first. The installable package uses Anki's native editor. It includes no split editor or bulk migration tools.

## Build from source

See the [contribution guide](CONTRIBUTING.md) and [changelog](CHANGELOG.md).

Use **Python 3.13** and **uv** in the directory containing `pyproject.toml`, `uv.lock` and `build.py`. The lockfile pins Anki and `aqt[qt]` to 26.11. The default development group provides Qt and Qt WebEngine for integration tests. On Linux, the host also needs their system libraries.

```bash
uv sync --locked
uv run --locked python build.py
```

After building, install `dist/AnkiMarkdown-0.7.2.ankiaddon` using the [installation steps](#install-and-make-your-first-card). The source directory uses a different import layout. Copying it directly into Anki's add-ons folder skips the package entry point and bundled libraries.

[build.py](build.py) follows [Anki's packaging instructions](https://docs.ankiweb.net/addons/sharing). It maps `anki_markdown/addon.py` to the archive's root `__init__.py`, checks locked versions, compiles Python sources for validation and writes a sorted allowlist. It omits the development editor, widgets, migrations, tests and screenshots. Keep the package ID, manifest version, project version and lockfile consistent when preparing a build.

| Library | Version | Packaging |
| --- | --- | --- |
| markdown-it-py | 4.4.0 | Bundled under `vendor/` with the MIT notices for markdown-it-py and markdown-it |
| mdurl | 0.1.2 | Bundled, MIT |
| markdownify | 1.2.4 | Bundled, MIT |
| Pygments | 2.21.1 | Bundled, BSD-2-Clause |
| Beautiful Soup | 4.15.0 in the lockfile | Supplied by Anki Desktop at runtime |

The build rewrites imports into the add-on's namespace and includes the bundled libraries' license files under `licenses/`. These notices cover their respective libraries. For older templates with a recognized loader, the math display code substitutes the bundled `legacy.js` in the rendered copy to wait for the old `_card.js`. The generated standalone type needs no external script.

## Licensing

The original AnkiMarkdown code and documentation are licensed under the [GNU Affero General Public License](LICENSE), version 3 or, at your option, any later version (`AGPL-3.0-or-later`). The [project notice](NOTICE.md) and [third-party notices](THIRD_PARTY.md) are included in the installer. Bundled libraries retain their original licenses and attributions.

Download the [corresponding source for 0.7.2](https://github.com/Randonee1/AnkiMarkdown/releases/download/v0.7.2/AnkiMarkdown-0.7.2-source.zip), extract the archive and follow [Build from source](#build-from-source).

## Run the tests

After `uv sync --locked`, run these commands from the project root. Each integration script builds its own temporary package and leaves existing installers untouched.

```bash
uv run --locked python -m unittest discover -s tests -v
uv run --locked python tests/installed_smoke.py
uv run --locked python tests/browser_links_smoke.py
ANKIMARKDOWN_TEST_LANG=zh_CN uv run --locked python tests/browser_links_smoke.py
ANKIMARKDOWN_TEST_LANG=zh_CN ANKIMARKDOWN_TEST_THEME=LIGHT uv run --locked python tests/installed_smoke.py
uv run --locked python tests/tags_smoke.py
ANKIMARKDOWN_TEST_LANG=zh_CN ANKIMARKDOWN_TEST_THEME=LIGHT uv run --locked python tests/tags_smoke.py
```

The unit tests create temporary collections. The Qt scripts use offscreen windows, temporary profiles and synthetic notes. They install the package through Anki, restart, then exercise the editor, browser, previews and reviewer. The default profile uses English and the dark theme. The overrides for Chinese and the light theme use POSIX shell syntax. See the [design comparisons](docs/research.md) and [test coverage](docs/research.md#test-coverage) for details. Mobile review, Windows, macOS and combinations with other add-ons remain unverified.

## Prepare a local release

1. Pick an unused version. Update `anki_markdown/manifest.json` and `pyproject.toml`, run `uv lock`, then update this guide and the [changelog](CHANGELOG.md). Commit the complete source and tests.
2. Start from a clean checkout of that commit. Run `uv sync --locked` and the [test suite](#run-the-tests).
3. Run the following commands for 0.7.2. The release command checks Git status, any matching local version tag, package identity, all three versions, the file list and archive integrity. It also creates a source archive from that commit and writes a SHA-256 checksum for each artifact.

```bash
uv run --locked python build.py --release
uv run --locked python -m zipfile -l dist/AnkiMarkdown-0.7.2.ankiaddon
(cd dist && sha256sum -c AnkiMarkdown-0.7.2.ankiaddon.sha256 AnkiMarkdown-0.7.2-source.zip.sha256)
```

Repeat the build in a second clean checkout and compare the digests. Rebuilding identical bytes is safe. Different contents under an existing filename are rejected. Review the archive listing and try the installer in a fresh profile. The command creates local files only. When distributing a build, provide the matching source archive alongside the installer.
