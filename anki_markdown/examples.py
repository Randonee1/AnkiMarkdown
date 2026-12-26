"""Unsaved examples. Nothing is inserted in the collection on startup."""

EXAMPLES = {
    "挖空 · 列表排序": (
        (
            "# Python 列表排序\n\n"
            "`sorted()` 与 `list.sort()` 有什么区别？\n\n"
            "```python\nvalues = [3, 1, 2]\nresult = sorted(values)\n```\n\n"
            "`sorted()` 返回{{c1::新列表}}，原列表{{c1::不变}}。"
        ),
        "`list.sort()` 会**原地排序**，返回 `None`。",
        "想保留原顺序时，选 `sorted()`。",
        "[Python 数据结构](https://docs.python.org/zh-cn/3/tutorial/datastructures.html)",
    ),
    "普通问答 · 列表推导式": (
        "# Python 列表推导式\n\n如何用一行代码取出 `0` 到 `9` 之间所有偶数的平方？",
        "```python\n[x**2 for x in range(10) if x % 2 == 0]\n```\n\n结果为 `[0, 4, 16, 36, 64]`。",
        "先写结果表达式，再写遍历和过滤条件。",
        "",
    ),
    "多张卡 · 数据类型": (
        (
            "# Python 序列类型\n\n比较两种常用序列的可变性。\n\n"
            "| 类型 | 写法 | 特性 |\n|---|---|---|\n"
            "| `list` | `[1, 2]` | {{c1::可变}} |\n| `tuple` | `(1, 2)` | {{c2::不可变}} |"
        ),
        "元组内可以包含列表。元组中保存的引用不变，列表本身仍可修改。",
        "相同编号一起挖空，不同编号分别出卡。",
        "",
    ),
    "公式 · Softmax": (
        r"""# Softmax 函数

给定向量 $z$，第 $i$ 个分量对应的概率为

$$
p_i = \frac{e^{z_i}}{\sum_{j=1}^{n}e^{z_j}}
$$

所有分量的概率之和为 {{c1::1}}。""",
        r"计算时可以先减去 $\max_j z_j$，避免指数溢出。",
        "先取指数，再除以总和。",
        "",
    ),
    "无标题 · 简短问答": (
        "怎样在 Python 中交换 `a` 和 `b` 的值？",
        "`a, b = b, a`",
        "",
        "",
    ),
}
