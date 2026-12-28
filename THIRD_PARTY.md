# Third-party software

The [AnkiMarkdown license notice](NOTICE.md) applies to the original project code and documentation. The third-party components below retain their respective licenses and copyright notices.

AnkiMarkdown bundles Python sources from the following distributions. The build rewrites imports and Pygments registry paths to use the private `ankimarkdown.vendor` namespace. It omits the Pygments command-line entry point and Sphinx extension. Original license texts and attribution files are copied verbatim from the locked distributions into the package.

| Source | License | Files under `licenses/` in the package |
| --- | --- | --- |
| [markdown-it-py](https://github.com/executablebooks/markdown-it-py) 4.4.0 and its [markdown-it](https://github.com/markdown-it/markdown-it) upstream | MIT | `markdown-it-py-4.4.0/LICENSE` and `LICENSE.markdown-it` in the same directory |
| [markdownify](https://github.com/matthewwithanm/python-markdownify) 1.2.4 | MIT | `markdownify-1.2.4/LICENSE` |
| [mdurl](https://github.com/executablebooks/mdurl) 0.1.2, including the Node.js notice | MIT | `mdurl-0.1.2/LICENSE` |
| [Pygments](https://github.com/pygments/pygments) 2.21.1 | BSD-2-Clause | `pygments-2.21.1/LICENSE` and `AUTHORS` in the same directory |

[Anki Desktop](https://github.com/ankitects/anki) supplies the Anki and aqt APIs (AGPL-3.0-or-later), Qt, MathJax and [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) (MIT). They are external runtime dependencies. The add-ons discussed in the design comparisons are separate projects and are not bundled.
