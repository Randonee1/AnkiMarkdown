# AnkiMarkdown settings

Open **Tools → Add-ons**, select **AnkiMarkdown** and choose **Config**. Edit the JSON, save it and reopen the editor. The default settings work with the AnkiMarkdown note type created from the Tools menu.

## Editor and cards

- `open_markdown` defaults to `[]`. New editors start in rich text. Use `["Content", "Extra"]` to open those two Markdown panes automatically. The other supported names are `"Memory Aid"` and `"Reference"`. Match the field names exactly.
- `clickable_tags` defaults to `true`. Set it to `false` to display tags without mouse or keyboard actions. Change cards or reopen the preview to see the change.
- `continue_lists` defaults to `true`. Enter continues a Markdown list. Shift+Enter inserts a line break.
- `source_highlight` defaults to `true`. It colors headings, emphasis, code, links, inline math and cloze markers in the Markdown pane. It pauses during input method composition, in forced-color mode or when a field exceeds 100,000 UTF-16 code units. The colors are never saved in the field.
- `auto_pairs` defaults to `true`. It completes parentheses, brackets, braces and backticks. With text selected, type `*`, `_`, `~`, `$` or a backtick to wrap it.
- `code_indent` defaults to `true`. Enter continues indentation inside a code block. Tab and Shift+Tab indent and outdent the current line or selected lines.
- `indent_width` takes a whole number from 1 to 8. The default is 4 spaces. Outside code blocks, Tab indents selected paragraphs by two spaces.

## Shortcuts

Edit entries inside `shortcuts`. Omitted actions keep their defaults. Use a string such as `"Ctrl+Shift+K"` for one key combination, a list such as `["Ctrl+/", "Ctrl+E"]` for alternatives or `""` to disable an action. Letters, digits and punctuation are supported. In the configuration, use Ctrl for Command and Alt for Option on macOS.

For example, this configuration opens the question in Markdown, assigns two shortcuts to inline code and disables strikethrough. To keep other custom settings, merge these entries into your existing JSON.

    {
        "open_markdown": ["Content"],
        "shortcuts": {
            "code": ["Ctrl+/", "Ctrl+E"],
            "strike": ""
        }
    }

### Action names

- `toggle_markdown` shows or hides the current field's Markdown pane.
- `bold`, `italic`, `underline` and `strike` apply or remove text formatting.
- `code` toggles inline code. `link` inserts a link or selects its destination.
- `paragraph` returns to body text. `heading_1` through `heading_6` set the heading level.
- `numbered_list`, `bullet_list` and `quote` change the selected lines into a list or quotation.
- `code_block` and `math_block` insert fenced code and display math.
- `cloze_new` creates a deletion. `cloze_reuse` reuses a number. `cloze_hint` edits the hint.
- `cloze_group` groups selected deletions under their first number. `cloze_local` removes the current or selected deletions. `cloze_all` removes all deletions and hints while keeping the answers.

Cloze actions work in **Content**. Find, replace, undo, redo and the switch to HTML have fixed keys. If you upgraded from 0.4 or earlier, a saved `"toggle_shortcut": false` still disables the Markdown toggle shortcut.
