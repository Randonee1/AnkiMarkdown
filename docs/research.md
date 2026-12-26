# Anki Markdown 插件调研

对比时间为 2026 年 12 月 26 日。优先阅读有公开源码、发行记录或长期使用说明的项目。以下比较基于上游文档和发布记录，功能验证只针对 AnkiMarkdown。没有将第三方插件的代码或安装包放进本项目。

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
