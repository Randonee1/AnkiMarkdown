# AnkiMarkdown

在 Anki 桌面端的「添加」和「浏览」窗口里写 Markdown。上方保留原生富文本编辑器，下方共用一个源码区。点 `MD` 写 Markdown，点 `<>` 切换到原生 HTML，点已选中的按钮收起源码区。每个字段可以单独切换。

[下载 v0.4.0 预览版](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.4.0) · [v0.3.0 挖空版](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.3.0) · [设计参考和验证范围](docs/research.md)

v0.4.0 包含 v0.3.0 的全部挖空和检查功能，安装时选择一个版本即可。两版使用相同的插件标识、笔记类型和卡片模板。

## 安装与试用

在 Linux 的 Anki Desktop 26.11、默认 Qt 编辑器中验证。macOS 和 Windows 尚未实机验证。按住 Shift 打开的实验编辑器暂不支持。

1. 下载 `AnkiMarkdown-0.2.1.ankiaddon`。在 Anki 中选择「工具 → 插件 → 从文件安装」，然后重启。旧版用户可直接升级，沿用现有笔记类型和卡片。
2. 首次使用时，点击「工具 → AnkiMarkdown · 创建笔记类型」。该操作只创建新类型。安装和启动不会自动迁移笔记或更改同步设置。
3. 在「添加」里选择 `AnkiMarkdown`，点 `Content` 右上角的 `MD`，在下方写 Markdown。上方实时显示渲染结果，也能直接编辑。直接在富文本区打星号仍按普通文本处理。空字段保持空白。
4. 普通问答直接在 `Content` 写问题，把答案写在 `Extra`。需要挖空时，在 Markdown 区选中答案按 `Ctrl+Shift+C`。多个相同编号一起揭示，不同编号分别出卡。

使用已有的 `Anki` 开发笔记类型时，如果字段顺序和类型匹配，也可以直接使用插件。`Anki-Basic`、`Anki-Cloze`、`Function` 和内置笔记类型均保持原有编辑方式。安装包没有批量迁移工具。

## 写一条笔记

首行的 `# 标题` 可省略。正文支持普通 Markdown、表格、删除线、反引号代码块、图片和 MathJax。以下示例用四个反引号包围，方便直接复制内部的代码块。

````markdown
# C++ 向量

用 **动态数组** 存储一组整数。

```cpp
std::vector<int> values{1, 2, 3};
```

如何获取元素个数？ {{c1::`values.size()`}}
````

在下方选中 `std::vector<int>`、整个代码块或块内几行，按 `Ctrl+Shift+C`。插件给含作用域符的单行代码加反引号，整段代码的挖空标记会放在围栏外。块内局部挖空时，源码用 `\::` 和 `\}` 保护可能与提示和结束标记冲突的字符，复习时显示原字符。块内手写挖空仍支持 Anki 提示语法，此时整块暂停语法高亮。

例如选择 `{{c1::甲}} 和 {{c2::乙}}` 后按 `Ctrl+Shift+G`，两个答案会在同一张卡片上揭示。只需要取消第二处挖空时，把光标放在「乙」字旁按 `Ctrl+Shift+U`，第一处编号会保留。给学过的笔记合并编号前，请先确认要合并的是同一道题。

| 操作 | 在 Markdown 区的用法 |
| --- | --- |
| 开关当前字段的 Markdown | 点 `MD` 或按 `Ctrl+Alt+M` |
| 从 Markdown 切到 HTML | 点 `<>` 或按 `Ctrl+Shift+X` |
| 格式 | `Ctrl+B` 加粗，`Ctrl+I` 斜体 |
| 自动补全 | 输入左括号或反引号补全另一半，退格可以删除空括号对。选中文字后输入反引号可包裹行内或多行代码 |
| 代码围栏 | 在行首连续输入三个反引号，补全结束围栏。输入 `cpp` 等语言名后按回车进入代码区 |
| 缩进 | 在代码块内回车延续缩进。`Tab` 增加缩进，`Shift+Tab` 减少缩进。支持选择多行操作。普通段落没有选区时保留 Anki 的 Tab 跳转 |
| 查找 | 源码框内按 `Ctrl+F`，选中的单行文本会带入查找框。回车查找下一处，`Shift+Enter` 查找上一处，Esc 关闭 |
| 替换 | 在同一面板的替换框按回车替换一处，`Shift+Enter` 替换当前字段内全部匹配。按字面、区分大小写。`Ctrl+Enter` 仍属于 Anki 的添加操作 |
| 撤销和重做 | `Ctrl+Z` 撤销，`Ctrl+Y` 或 `Ctrl+Shift+Z` 重做。一次全部替换可一次撤销 |
| 代码 | `Ctrl+Shift+K` 将单行选区设为行内代码。多行或空选区插入代码块 |
| 在 `Content` 新建挖空 / 复用编号 | `Ctrl+Shift+C` / `Ctrl+Alt+Shift+C` |
| 局部取消挖空 | `Ctrl+Shift+U` 只取消光标所在的最内层挖空，或选区内的完整挖空 |
| 合并挖空编号 | `Ctrl+Shift+G` 将选区内的多个独立挖空统一为第一处的编号。没有选中的编号保持不变 |
| 编辑挖空提示 | `Ctrl+Shift+H` 编辑当前位置的提示。回车保存，留空删除，Esc 取消 |
| 取消 `Content` 的全部挖空 | `Ctrl+Alt+U` 移除全部挖空标记和提示，保留答案文字。按 `Ctrl+Z` 可撤销 |
| 续写列表 | 行尾回车续写，空列表项回车结束。`Shift+Enter` 只换行 |
| 图片 | 粘贴 PNG 截图，图片写入当前收藏库媒体目录。其他格式可使用原生富文本区 |
| 公式 | 行内 `$x^2$`，独立公式 `$$x^2$$`，也支持 `\(…\)` 和 `\[…\]` |

macOS 的快捷键按 Command 和 Option 映射。可在「工具 → 插件 → AnkiMarkdown → 配置」中设置 `open_markdown`（例如 `["Content", "Extra"]`）、`continue_lists` 和 `toggle_shortcut`。v0.4.0 还支持分别关闭 `source_highlight`、`auto_pairs` 和 `code_indent`，调整 `indent_width`（默认 4 个空格）。[配置说明](anki_markdown/config.md)

语法高亮只作用于下方的 MD 源码框，支持标题、强调、代码、链接、行内公式和挖空等常用标记。中文输入法组字期间、系统强制颜色模式下和单字段超过 100000 个 UTF-16 单元时停用着色。着色结果不会写入字段。

## 保存和兼容性

打开 MD 后，停止输入约半秒会检查未闭合的代码围栏或挖空、空白答案、部分 C++ 提示冲突、未识别的编号、可能遗留的空卡和缺失的本地图片。提示只出现在源码区，不会阻止 Anki 自动保存、删除旧卡或下载远程图片。手写的 `::` 有时也代表正常提示，请通过「预览」核对。

- 四个可见字段 `Content`、`Extra`、`Memory Aid`、`Reference` 保存 HTML。卡片复习无需安装本插件。`Title` 用于排序，`Markdown` 保存已编辑的源码和校验值，内容经编码，避免被识别为额外的挖空或媒体。
- 直接修改富文本或 HTML 后，插件按照新 HTML 推导该字段的 Markdown。旧源码不会覆盖来自其他设备的修改。仅展开源码不会重写原 HTML。自定义排版或复杂表格不能保证无损往返。看到提示时，可在切换笔记前点「还原 HTML」恢复本轮 Markdown 编辑前的内容。
- 「浏览」自动保存，「添加」须点「添加」才会创建笔记。模板基于 Anki 的填空类型，普通卡在存储时附带一个隐藏的 `{{c1::}}`。插件在编辑时隐藏它，首次挖空从 `c1` 开始。未安装插件的设备适合复习，直接修改内部字段可能影响卡片生成。
- 去掉多张卡的部分编号时，Anki 可能保留对应旧卡。可在「工具 → 空卡片」里检查，插件不会自动删除学习记录。

## 开发与验证

使用 Python 3.13 和 uv。在仓库根目录运行以下命令，测试会创建临时账户和合成笔记。

```bash
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv run --locked python tests/installed_smoke.py
ANKIMARKDOWN_TEST_THEME=LIGHT uv run --locked python tests/installed_smoke.py
uv run --locked python build.py
```

产物在 `dist/`。构建脚本按[官方打包规范](https://docs.ankiweb.net/addons/sharing)写入清单和安装入口。包内有独立命名空间下的 markdown-it-py、mdurl、markdownify、Pygments 和相应许可文件。Beautiful Soup 由 Anki Desktop 提供。安装包使用 `addon.py` 作为入口。`editor.py`、`widgets.py`、`migrate.py` 和 `legacy.js` 只用于工作区开发，不会随包运行。
