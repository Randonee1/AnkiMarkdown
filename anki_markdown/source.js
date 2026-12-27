// One instance per native field. The textarea is always the authoritative
// input. Neither the highlighting layer nor the search bar is sent to Anki.
function enhanceSource(area, config, replace, format, apply) {
    const editor = document.createElement("div");
    editor.className = "workspace-md-input";
    const paint = document.createElement("div");
    paint.className = "workspace-md-ink";
    paint.setAttribute("aria-hidden", "true");
    area.replaceWith(editor);
    editor.append(paint, area);

    const unit = " ".repeat(config.width);
    const pairs = {"(": ")", "[": "]", "{": "}", "`": "`"};
    // These wrap a selection. Without one they are often plain characters.
    const wrappers = ["*", "_", "~", "$"];
    const forcedColors = window.matchMedia("(forced-colors: active)");
    let composing = false, previous = null, search = null;

    // Colour only source syntax. No HTML interpolation or changes to font
    // metrics, so text wrapping, selections and the caret stay native.
    function tokens(line, fence, put) {
        const next = format.fenceAt(line, fence);
        if (next !== fence) {
            put(line, "marker");
            return next;
        }
        const base = fence ? "code" : /^ {0,3}#{1,6}\s/.test(line) ? "title" : "";
        const syntax = fence ? /\{\{c[\d,]+::|\}\}/g :
            /\{\{c[\d,]+::|\}\}|^ {0,3}(?:#{1,6}|>|[-+*]|\d+[.)])(?=\s)|`+[^`\n]*`+|!?\[(?:\\.|[^\]\\\n])*\]\([^)\n]*\)|\$\$?[^$\n]+\$\$?|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\*[^*\n]+\*|^`+|^~{3,}/g;
        let pos = 0;
        for (const match of line.matchAll(syntax)) {
            put(line.slice(pos, match.index), base);
            const token = match[0], first = token[0];
            const kind = first === "{" || first === "}" ? "cloze" :
                first === "`" || first === "$" ? "code" :
                first === "[" || first === "!" ? "link" : "marker";
            put(token, kind);
            pos = match.index + token.length;
        }
        put(line.slice(pos), base);
        return next;
    }

    function syncScroll() {
        paint.scrollTop = area.scrollTop;
        paint.scrollLeft = area.scrollLeft;
    }
    function refresh() {
        const text = area.value;
        const active = !composing && !forcedColors.matches && !!text &&
            (config.highlight || search?.query) && text.length <= 100000;
        editor.classList.toggle("show-ink", !!active);
        if (!active) {
            previous = null;
            paint.replaceChildren();
            return;
        }
        paint.style.width = area.clientWidth + "px";
        paint.style.height = area.clientHeight + "px";
        if (previous !== text) {
            previous = text;
            const fragment = document.createDocumentFragment();
            function put(value, kind) {
                if (!value) return;
                const node = document.createElement("span");
                if (kind) node.className = "md-" + kind;
                node.textContent = value;
                fragment.append(node);
            }
            if (search?.query) {
                let pos = 0;
                // Large fields can have thousands of matches for one letter.
                // Only the current match needs a DOM node in that case.
                const few = search.matches.length <= 1000;
                search.matches.forEach((at, i) => {
                    if (!few && i !== search.index) return;
                    put(text.slice(pos, at));
                    pos = at + search.query.length;
                    put(text.slice(at, pos), i === search.index ? "current" : "match");
                });
                put(text.slice(pos));
            } else {
                let fence = "";
                const lines = text.split("\n");
                for (let i = 0; i < lines.length; ++i) {
                    if (i) put("\n");
                    fence = tokens(lines[i], fence, put);
                }
            }
            if (text.endsWith("\n")) put("\u200b");
            paint.replaceChildren(fragment);
        }
        syncScroll();
    }
    area.addEventListener("scroll", syncScroll);
    area.addEventListener("compositionstart", () => {
        composing = true;
        refresh();
    });
    area.addEventListener("compositionend", () => {
        composing = false;
        refresh();
    });
    area.addEventListener("focus", () => {
        if (search && !search.replacing) closeSearch();
    });

    function closeSearch() {
        if (!search) return;
        search.bar.remove();
        search = null;
        previous = null;
        refresh();
    }

    // Search is literal and local to this field. A bulk edit is a single
    // insertText operation so Ctrl+Z can undo all its replacements together.
    function openSearch(replacing) {
        if (search) return search.find.focus();
        const bar = document.createElement("div");
        bar.className = "workspace-md-find";
        bar.setAttribute("role", "search");
        editor.before(bar);
        const input = name => {
            const field = document.createElement("input");
            field.type = "text";
            field.placeholder = name;
            field.setAttribute("aria-label", name);
            field.spellcheck = false;
            bar.append(field);
            return field;
        };
        const action = (name, desc, run) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = name;
            button.title = desc;
            button.setAttribute("aria-label", desc);
            button.onmousedown = e => e.preventDefault();
            button.onclick = run;
            bar.append(button);
        };
        const tr = (en, zh) => config.chinese ? zh : en;
        const find = input(tr("Find", "查找"));
        const counter = document.createElement("span");
        counter.setAttribute("role", "status");
        bar.append(counter);
        action("↑", tr("Previous (Shift+Enter)", "上一处 (Shift+Enter)"), () => move(-1));
        action("↓", tr("Next (Enter)", "下一处 (Enter)"), () => move(1));
        const substitute = input(tr("Replace with", "替换为"));
        action(tr("Replace", "替换"), tr("Replace current match", "替换当前匹配"), () => change(false));
        action(tr("Replace All", "全部替换"), tr("Replace all matches in this field (Shift+Enter)", "替换当前字段内的所有匹配 (Shift+Enter)"), () => change(true));
        action("×", tr("Close (Esc)", "关闭 (Esc)"), done);
        const selection = area.value.slice(area.selectionStart, area.selectionEnd);
        if (!selection.includes("\n")) find.value = selection;
        const state = search = {bar, find, matches: [], index: 0, query: "", replacing: false};
        function show() {
            if (search !== state) return;
            const count = state.matches.length;
            counter.textContent = count ? (state.index + 1) + "/" + count : "0/0";
            previous = null;
            refresh();
            if (!count) return;
            const at = state.matches[state.index];
            area.setSelectionRange(at, at + state.query.length);
            const current = paint.querySelector(".md-current");
            if (current) {
                area.scrollTop = Math.max(0, current.offsetTop - area.clientHeight / 2);
                syncScroll();
            }
        }
        function scan(start = area.selectionStart) {
            state.query = find.value;
            state.matches = [];
            if (state.query) {
                const text = area.value;
                for (let p = text.indexOf(state.query); p !== -1;
                     p = text.indexOf(state.query, p + state.query.length))
                    state.matches.push(p);
            }
            state.index = Math.max(0, state.matches.findIndex(at => at >= start));
            show();
        }
        function move(step) {
            const n = state.matches.length;
            if (!n) return;
            state.index = (state.index + step + n) % n;
            show();
        }
        function change(all) {
            if (!state.matches.length || !state.query) return;
            const text = area.value, value = substitute.value;
            const at = state.matches[state.index];
            if (text.slice(at, at + state.query.length) !== state.query) return scan();
            state.replacing = true;
            if (all) replace(0, text.length, text.split(state.query).join(value));
            else replace(at, at + state.query.length, value);
            state.replacing = false;
            substitute.focus({preventScroll: true});
            scan(all ? 0 : at + value.length);
        }
        function done() {
            closeSearch();
            area.focus({preventScroll: true});
        }
        bar.addEventListener("keydown", e => {
            e.stopPropagation();
            if (e.isComposing || e.keyCode === 229) return;
            if (e.key === "Escape") done();
            else if (e.key === "Enter" && e.target === find) move(e.shiftKey ? -1 : 1);
            else if (e.key === "Enter" && e.target === substitute) change(e.shiftKey);
            else return;
            e.preventDefault();
        });
        find.addEventListener("input", () => scan(0));
        scan();
        const focus = replacing ? substitute : find;
        focus.focus();
        focus.select();
    }

    function indent(text, start, stop, reverse, inCode) {
        const begin = start ? text.lastIndexOf("\n", start - 1) + 1 : 0;
        const end = text.indexOf("\n", Math.max(start, stop - 1));
        const lines = text.slice(begin, end < 0 ? text.length : end);
        const step = inCode ? unit : "  ";
        if (!reverse && start === stop) {
            replace(start, stop, step);
            return;
        }
        const out = lines.split("\n").map(line => reverse
            ? line.replace(new RegExp("^(?:\\t| {1," + step.length + "})"), "")
            : step + line).join("\n");
        if (out === lines) return;
        replace(begin, begin + lines.length, out);
        if (start !== stop) area.setSelectionRange(begin, begin + out.length);
        else {
            const caret = Math.max(begin, start + out.length - lines.length);
            area.setSelectionRange(caret, caret);
        }
    }

    function handleKey(e) {
        if (e.altKey) return false;
        const key = e.key;
        if (e.ctrlKey || e.metaKey) {
            if (e.shiftKey && key.toLowerCase() === "z") {
                document.execCommand("redo");
                return true;
            }
            if (!e.shiftKey && ["f", "h"].includes(key.toLowerCase())) {
                openSearch(key.toLowerCase() === "h");
                return true;
            }
            return false;
        }
        const text = area.value, start = area.selectionStart, stop = area.selectionEnd;
        const left = text[start - 1], right = text[stop];
        if (config.pairs) {
            if (start === stop && key === "Backspace" && left && pairs[left] === right && right) {
                replace(start - 1, start + 1, "");
                return true;
            }
            if (start === stop && right === key && Object.values(pairs).includes(key)) {
                area.setSelectionRange(start + 1, start + 1);
                return true;
            }
            if (Object.hasOwn(pairs, key)) {
                if (start !== stop && key === "`") apply("code");
                else if (key === "`" && start === stop &&
                         /(?:^|\n) {0,3}``$/.test(text.slice(0, start)) && (!right || right === "\n")) {
                    replace(start, stop, "`\n\n```", 5);
                } else {
                    replace(start, stop, key + text.slice(start, stop) + pairs[key], 1);
                }
                return true;
            }
            // The selection stays, so typing ** adds both characters.
            if (start !== stop && wrappers.includes(key)) {
                replace(start, stop, key + text.slice(start, stop) + key);
                area.setSelectionRange(start + 1, stop + 1);
                return true;
            }
        }
        if (key === "Tab" && config.lists && apply("indent", e.shiftKey)) return true;
        if (!config.indent || (key !== "Enter" && key !== "Tab")) return false;
        const line = text.slice(text.lastIndexOf("\n", start - 1) + 1, start);
        const fence = format.fenceBefore(text, start);
        if (key === "Tab") {
            if (!fence && start === stop) return false;
            indent(text, start, stop, e.shiftKey, !!fence);
            return true;
        }
        if (e.shiftKey) return false;
        if (!fence && format.fenceAt(line, "") && /^\n\n(?:`{3,}|~{3,})/.test(text.slice(stop))) {
            area.setSelectionRange(stop + 1, stop + 1);
            return true;
        }
        if (!fence || !format.fenceAt(line, fence)) return false;
        const lead = line.match(/^[ \t]*/)[0];
        const nested = /[({\[:]\s*$/.test(line);
        const after = nested && pairs[left] === right && right ? "\n" + lead : "";
        replace(start, stop, "\n" + lead + (nested ? unit : "") + after, after.length);
        return true;
    }
    return {editor, refresh, handleKey, closeSearch, get composing() { return composing; }};
}
