# Comparing Markdown add-ons for Anki

On December 26, 2026, we used Anki's installer on Linux to test four other add-ons alongside [AnkiMarkdown v0.2.1](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.2.1). Each run used a separate temporary profile and the same synthetic notes. After restarting Anki, we entered and saved each note in the native Add window, reopened it in Browse and inspected both sides in review. The screenshots show those runs. The results describe the versions, templates and input methods listed here.

## Rendering

We tried the same formula with `$…$` and `\(…\)` delimiters. Widths and font sizes are in CSS pixels. The wide review area was 952 px across and the narrow one was about 488 px. Each add-on used its default or recommended template.

| Add-on and source | Anki | Appearance in the test | Math rendering | Screenshots |
| --- | --- | --- | --- | --- |
| AnkiMarkdown v0.2.1 | 26.11 | Body text was 19 px. Dark code blocks blended into the page and short tables stretched to full width. | Both forms | [Browser](comparison/current-browser.png) · [Review](comparison/current.png) |
| [Anki Markdown](https://github.com/terkelg/anki-markdown/releases/tag/v1.5.0) | 26.11 | A centered 480 px column clearly distinguished inline code, blocks and table headers. Code was about 13 px. | Only `\(…\)` | [Editor](comparison/terkelg-editor.png) · [Review](comparison/terkelg.png) |
| [Better Markdown for Anki](https://github.com/alexthillen/better-markdown-anki/releases/tag/v1.0.2) | 26.11 | Code, tables and quotes looked similar in preview and review. For long notes, reaching the preview meant scrolling past all fields. | Both forms | [Preview](comparison/better-preview.png) · [Review](comparison/better.png) |
| [Markdown input](https://ankiweb.net/shared/info/904999275) | 2.1.66 | The source had syntax highlighting. Review used the default template, with a heading around 40 px and left-aligned code. | Neither form rendered completely | [Editor](comparison/input-editor.png) · [Review](comparison/input.png) |
| [Markdown Support](https://ankiweb.net/shared/info/1259478414) 3.3 | 2.1.49 | The Add window offered a side-by-side preview. After entry through the HTML editor, code appeared on one line and table pipes remained visible. | Neither form | [Editor](comparison/support-editor.png) · [Review](comparison/support.png) |

### Installation and test conditions

- Anki 26.11 accepted all five packages. In Markdown input, pressing Ctrl+M produced console errors about restricted inline scripts and an undefined `MDI`. The [prerelease](https://github.com/triaeiou/markdown-input/releases/tag/prerelease-v2.3.4) showed the same errors on 26.11. The screenshots of a successful mode switch used the AnkiWeb package on 2.1.66.
- Markdown Support could not import PyQt5 on 26.11. On the older Anki version we wrapped the template fields in `<amd>…</amd>` and used Anki's HTML editor to preserve line breaks and escape angle brackets, as the package suggested. Pasting directly into rich text converted line breaks to `<br>` and exposed tags in preview. Some runs also reported errors inserting nodes in the editor.
- We installed Anki Markdown from the v1.5.0 release page. Its manifest reported 1.4.4. Before the test we cached the Shiki grammars for C++ and Python and the default light and dark themes using the add-on's loading mechanism. For Better Markdown v1.0.2 we disabled the unrelated MCP service. The test runs had no external network access.

## A whole C++ block in one cloze

All five add-ons produced two cards from `{{c1::size()}}` and `{{c2::capacity()}}`. When we enclosed a complete code block containing `std::vector<int>` in a single cloze, only AnkiMarkdown hid the full answer on the front and preserved all the code on the back in this test.

| Add-on | Front | Back |
| --- | --- | --- |
| AnkiMarkdown | [Placeholder only](comparison/current-question.png) | [Complete code](comparison/current-answer.png) |
| Anki Markdown | [Part of the code visible](comparison/terkelg-question.png) | [Truncated near std, with stray tags](comparison/terkelg-answer.png) |
| Better Markdown | [HTML fragments and loop visible](comparison/better-question.png) | [Truncated near std, with stray tags](comparison/better-answer.png) |
| Markdown input | [Part of the code visible](comparison/input-question.png) | [Only std visible](comparison/input-answer.png) |
| Markdown Support | [Part of the code visible](comparison/support-question.png) | [Only std visible](comparison/support-answer.png) |

Removing just `std::` and saving again restored the loop on the back in all five cases. The direction-array example also restored the loop, although Markdown Support still put the lines together. This is consistent with a conflict between Anki's `::` hint separator and the C++ scope operator. [AnkiMarkdown's renderer](../anki_markdown/engine.py) separates adjacent colons in the generated HTML while preserving the source and the visible code.

<details>
<summary>Sample Markdown for reproducing the comparison</summary>

These examples translate the sample text in the screenshots. The code, cloze structure and formulas follow the original tests.

### Ordinary question

````markdown
# C++ vectors

A **dynamic array** grows as needed. Use `size()` to count the elements.

```cpp
std::vector<int> v{1, 2, 3};
for (int i = 0; i < 3; ++i) {
    v[i] += 1;
}
```

| Method | Return value |
| --- | --- |
| `size()` | Number of elements |
| `capacity()` | Allocated capacity |

> Indexing starts at zero.

Inline math $x^2 + y^2 = z^2$
````

### Multiple cloze numbers

````markdown
# Vector size and capacity

To count the elements, use {{c1::size()}}.

To check the allocated capacity, use {{c2::capacity()}}.
````

### Direction array

````markdown
# Iteration

Complete the code.

{{c1::

```cpp
vector<int> direction{-1, 0, 1, 0, -1};
for (int i = 0; i < 4; ++i) {
    x += direction[i];
}
```

}}
````

### Whole block with a scope operator

````markdown
# Iteration

Complete the code.

{{c1::

```cpp
std::vector<int> v{1, 2, 3};
for (int i = 0; i < 3; ++i) {
    v[i] += 1;
}
```

}}
````

### Formulas and code

````markdown
# Formulas and code

Inline math $x^2 + y^2 = z^2$

Native math \(x^2 + y^2 = z^2\)

Inline code `size()` and `capacity()`
````

</details>

## Styling experiment

We loaded experimental CSS into the native editor and review page of a temporary profile. The left side shows the default v0.2.1 note type and the right side shows the experiment. Saved fields stayed byte-for-byte identical in both light and dark samples. The experiment left the add-on, templates and original notes untouched.

![Default v0.2.1 styling and the experimental CSS](comparison/style-trial.png)

1. We kept the native toolbar, shared Markdown and HTML pane, and keyboard shortcuts. Drawing on Anki Markdown's treatment of inline and block code, we added a thin neutral border to distinguish a dark code block from a page with the same `#2c2c2c` background.
2. Better Markdown's consistent preview inspired matching headings, table headers and quotes in the rich-text editor and review page. Short tables shrank to fit their contents. In this example, editor and reviewer table widths changed from 267 and 836 px to 269 and 256 px, respectively.
3. The trial left source highlighting for a later step. Markdown input suggested a lightweight treatment for headings, fences and cloze markers, with checks for Chinese text composition, undo and cursor position. The current preview offers [source highlighting](../anki_markdown/config.md).

## Design references

| Project | Reference | AnkiMarkdown design |
| --- | --- | --- |
| [Markdown input](https://github.com/TRIAEIOU/markdown-input) | The [release notes](https://github.com/TRIAEIOU/markdown-input/releases) and documentation discuss field editing, image paste, shortcuts, continuing lists and HTML conversion risks. | Keep native fields and the toolbar. Allow default open fields, a toggle shortcut, list continuation, PNG paste and restoration of complex HTML. |
| [Anki Markdown](https://github.com/terkelg/anki-markdown) | The [release notes](https://github.com/terkelg/anki-markdown/releases) discuss highlighting, native MathJax, shared clozes and whitespace. | Use local Pygments and Anki's MathJax, store code languages, support both themes and test actual cards with `c1,2` and C++ scope operators. |
| [Better Markdown for Anki](https://github.com/alexthillen/better-markdown-anki) | The documentation distinguishes editing from review and discusses protecting fences before storage. | Protect special characters in inline and block code during HTML generation. Create the portable note type on demand and support the earlier development type. |
| [Markdown Support](https://github.com/ssricardo/anki-plugins/blob/master/anki-markdown/README.md) | The project documents editing modes, plain-text paste and HTML conversion. | Switch each field independently, retain native HTML editing, store HTML for review and allow keyboard shortcuts to be disabled. |

## Test coverage

See [Run the tests](../README.md#run-the-tests) for commands. The following checks describe the current source tree. The historical comparisons above used v0.2.1.

- Unit tests use temporary Anki collections to check hints, shared numbers, code, formulas, source checksums, restoration of original HTML, card IDs, links, tags and repeatable packaging.
- The installation test uses Anki's installer and restarts with imports of the four top-level bundled libraries blocked. In the real Qt editor it checks empty fields, switching between Markdown and HTML, focus, shortcuts, paste and saving. Qt pointer events test hover behavior and the geometry of buttons, fields and neighboring controls. The browser preview tests math clozes on both sides.
- Browser link tests cover selection, card choice and clipboard behavior. Tag tests exercise previews, filtered decks, the reviewer, keyboard and pointer activation, disabled controls and safe mode.
- The add-on uses [editor and WebView hooks](https://docs.ankiweb.net/addons/hooks-and-filters) and [Anki's configuration API](https://docs.ankiweb.net/addons/addon-config). Field controls also depend on the default editor's internal layout in Anki 26.11. Retest after Anki upgrades.
- The comparisons ran the add-ons separately. Coexistence with other add-ons, mobile review, macOS and Windows remain unverified.
