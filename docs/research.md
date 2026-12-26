# Anki Markdown 插件实测

2026 年 12 月 26 日，在 Linux 上通过 Anki 的插件安装器分别安装四个上游插件和 [AnkiMarkdown v0.2.1](https://github.com/Randonee1/AnkiMarkdown/releases/tag/v0.2.1)。每组使用独立的临时账户和相同的合成笔记。重启后，在原生「添加」窗口输入并保存，在「浏览」中重新打开，再检查复习正反面。下面的图片来自实际窗口。

## 显示对比

| 插件与来源 | 实测 Anki 版本 | 复习效果 | 公式排版 | 实际截图 |
| --- | --- | --- | --- | --- |
| AnkiMarkdown v0.2.1 | 26.11 | 正文 19 px，深色下代码块和页面背景同色，短表拉伸到整行 | 两种均可 | [浏览](comparison/current-browser.png) · [复习](comparison/current.png) |
| [Anki Markdown](https://github.com/terkelg/anki-markdown/releases/tag/v1.5.0) | 26.11 | 内容在 480 px 宽的居中栏内。行内代码、代码块和表头层次清楚，代码约 13 px | 仅 `\(…\)` | [编辑](comparison/terkelg-editor.png) · [复习](comparison/terkelg.png) |
| [Better Markdown for Anki](https://github.com/alexthillen/better-markdown-anki/releases/tag/v1.0.2) | 26.11 | 预览与复习的代码、表格和引用样式接近。长笔记需要滚过所有字段才能看到预览 | 两种均可 | [预览](comparison/better-preview.png) · [复习](comparison/better.png) |
| [Markdown input](https://ankiweb.net/shared/info/904999275) | 2.1.66 | 源码有语法颜色。复习沿用默认模板，标题约 40 px，代码靠左 | 两种均未完整排版 | [编辑](comparison/input-editor.png) · [复习](comparison/input.png) |
| [Markdown Support](https://ankiweb.net/shared/info/1259478414) 3.3 | 2.1.49 | 添加时可并排预览。原生 HTML 编辑器输入后，代码显示为一行，表格仍有竖线 | 两种均未排版 | [编辑](comparison/support-editor.png) · [复习](comparison/support.png) |

公式对照使用同一表达式的 `$…$` 和 `\(…\)` 写法。宽度和字号均为本次窗口中的 CSS 像素，宽屏复习区为 952 px，窄屏为约 488 px。各插件使用自己的默认或推荐模板。表中结论只覆盖所列版本、输入方式和样例。

- 26.11 的安装器接受了五个安装包。Markdown input 在按 Ctrl+M 后，控制台提示内联脚本受限及 `MDI` 未定义。[预发布包](https://github.com/triaeiou/markdown-input/releases/tag/prerelease-v2.3.4)在 26.11 上复现同样的问题。表中成功切换的截图使用 AnkiWeb 版。
- Markdown Support 在 26.11 上无法导入 PyQt5。旧版测试在模板中用 `<amd>…</amd>` 包裹相应字段，按照安装包提示使用原生 HTML 编辑器保留换行并转义尖括号。另测直接粘贴进富文本区，换行变成 `<br>`，预览中出现标签。旧版部分运行还报告编辑器插入节点错误。
- Anki Markdown 使用 v1.5.0 发布页的安装包，包内清单仍标记 1.4.4。测试前按插件的加载方式缓存 Shiki 的 C++、Python 语法与默认明暗主题。Better Markdown 使用 v1.0.2，关闭了与显示无关的 MCP 服务。运行插件时隔离外网。

## C++ 整段挖空

五个插件都能用 `{{c1::size()}}` 和 `{{c2::capacity()}}` 生成两张卡。单独把包含 `std::vector<int>` 的完整代码块放在一个挖空内时，只有此次测试的 AnkiMarkdown 既隐藏了整个答案，又在翻面后保留了完整代码。

| 整段挖空 | 正面 | 背面 |
| --- | --- | --- |
| AnkiMarkdown | [仅占位符](comparison/current-question.png) | [完整代码](comparison/current-answer.png) |
| Anki Markdown | [显示部分代码](comparison/terkelg-question.png) | [在 std 附近截断，有标签残留](comparison/terkelg-answer.png) |
| Better Markdown | [显示 HTML 片段和循环](comparison/better-question.png) | [在 std 附近截断，有标签残留](comparison/better-answer.png) |
| Markdown input | [露出部分代码](comparison/input-question.png) | [只显示 std](comparison/input-answer.png) |
| Markdown Support | [露出部分代码](comparison/support-question.png) | [在 std 附近截断](comparison/support-answer.png) |

保持其余字符完全一致，只删除 `std::` 再保存，五个插件的背面都能看到循环内容。方向数组样例也能恢复循环，Markdown Support 仍把多行代码排成一行。结果符合 Anki 挖空提示分隔符 `::` 与 C++ 作用域符冲突的表现。[当前转换逻辑](../anki_markdown/engine.py)在代码的 HTML 中隔开相邻的冒号，保留原始 Markdown 和复习时显示的字符。

<details>
<summary>复现用的 Markdown 输入</summary>

普通问答

````markdown
# C++ 向量

**动态数组** 会按需扩容。用 `size()` 查看元素个数。

```cpp
std::vector<int> v{1, 2, 3};
for (int i = 0; i < 3; ++i) {
    v[i] += 1;
}
```

| 方法 | 返回值 |
| --- | --- |
| `size()` | 元素个数 |
| `capacity()` | 已分配容量 |

> 注意：下标从 0 开始。

行内公式 $x^2 + y^2 = z^2$
````

多编号挖空

````markdown
# 向量与容量

获取当前元素个数，用 {{c1::size()}}。

获取分配的容量，用 {{c2::capacity()}}。
````

方向数组

````markdown
# 循环遍历

补全这段代码。

{{c1::

```cpp
vector<int> direction{-1, 0, 1, 0, -1};
for (int i = 0; i < 4; ++i) {
    x += direction[i];
}
```

}}
````

含作用域符的整段挖空

````markdown
# 循环遍历

补全这段代码。

{{c1::

```cpp
std::vector<int> v{1, 2, 3};
for (int i = 0; i < 3; ++i) {
    v[i] += 1;
}
```

}}
````

公式

````markdown
# 公式与代码

行内公式 $x^2 + y^2 = z^2$

原生公式 \(x^2 + y^2 = z^2\)

行内代码 `size()` 与 `capacity()`
````

</details>

## 样式试验

在临时账户的原生编辑区和复习页加载一份试验 CSS。图左为默认笔记类型的 v0.2.1，图右为试版。明暗两组样例保存的所有字段与基线逐字节相同。试版未写入插件、卡片模板或原有笔记。

![当前版本与样式试版的对比](comparison/style-trial.png)

1. 保留现有原生工具栏、共用的 MD / HTML 源码区和快捷键。借鉴 Anki Markdown 的行内代码底色与代码分区，用中性细边框区分同为 `#2c2c2c` 的深色代码块和页面。
2. 参考 Better Markdown 的预览一致性，统一上方富文本区和复习页的标题、表头与引用样式。让小表按内容收窄。本例编辑区与复习区的表格宽度从 267 / 836 px 变为 269 / 256 px。
3. 后续可参考 Markdown input 对标题、围栏和挖空标记做轻量语法提示。先验证中文输入、撤销与光标位置。这项尚未加入试版。

## 上游设计参考

| 上游项目 | 参考依据 | 在 AnkiMarkdown 中的取舍 |
| --- | --- | --- |
| [Markdown input](https://github.com/TRIAEIOU/markdown-input) | [发行记录](https://github.com/TRIAEIOU/markdown-input/releases)和项目说明涵盖字段内编辑、图片粘贴、快捷键、列表续写和 HTML 转换风险。 | 保留原生字段和工具栏。加入默认展开字段、开关快捷键、列表续写、PNG 粘贴和复杂 HTML 的还原入口。 |
| [Anki Markdown](https://github.com/terkelg/anki-markdown) | [发布记录](https://github.com/terkelg/anki-markdown/releases)讨论语法高亮、原生 MathJax、共享挖空与空白字符。 | 使用本地 Pygments 和 Anki MathJax，记录代码语言，适配明暗模式。添加 `c1,2` 和 C++ 作用域符的实际出卡测试。 |
| [Better Markdown for Anki](https://github.com/alexthillen/better-markdown-anki) | 项目说明区分编辑与复习阶段，并指出围栏代码在存储前需要保护。 | 在 HTML 生成时保护行内、整段代码中的特殊字符。新笔记类型按需创建，兼容旧开发类型。 |
| [Markdown Support](https://github.com/ssricardo/anki-plugins/blob/master/anki-markdown/README.md) | 项目说明介绍了编辑模式开关、纯文本粘贴和转换为 HTML 的用法。 | 将开关限定到字段，允许保留原生 HTML 编辑。保存后的卡片沿用 HTML，并提供可关闭的键盘入口。 |

## 测试边界

- 单元测试直接使用临时 Anki 收藏库，检查提示、共享编号、代码、公式、源码校验、原始 HTML 恢复、卡片 ID 和可重复打包。
- 安装测试使用 Anki 原生安装器，重启后禁止导入环境中同名 Markdown 和 Pygments 库，检查本地依赖是否齐全。随后在真实的 Qt 编辑器里测试空字段、Markdown 和 HTML 原位切换、焦点、快捷键、粘贴及保存。通过 Qt 发送鼠标移动事件，确认按钮进入悬停状态，对比按钮、编辑区和相邻字段的坐标和尺寸。
- 插件使用 [Anki 编辑器和 WebView 钩子](https://docs.ankiweb.net/addons/hooks-and-filters) 和[插件配置](https://docs.ankiweb.net/addons/addon-config)。字段组件依赖 Anki 26.11 的默认编辑器结构。升级 Anki 后应复测插件。
- 移动端复习、macOS、Windows 和第三方插件共存情况未实机验证。
