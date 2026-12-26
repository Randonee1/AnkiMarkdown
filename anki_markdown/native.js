// Runs in Anki's own editor webview. Both native inputs share the same store.
function createMarkdown(css) {
    const style = document.createElement("style");
    style.textContent = css;
    document.head.append(style);
    let active = null;
    const visible = new Set();
    let defaults;
    // Anki invokes saveNow before selecting another row, adding or closing.
    // Flush source-only changes even if the native HTML store did not change.
    const saveNow = window.saveNow;
    window.saveNow = function (...args) {
        active?.send(["flush"]);
        return saveNow.apply(this, args);
    };

    function read(store) {
        let value;
        store.subscribe(html => { value = html; })();
        return value.replace(/ data-editor-shrink="(true|false)"/g, "");
    }

    function button(text, title, click) {
        const el = document.createElement("button");
        el.type = "button";
        el.textContent = text;
        el.title = title;
        el.setAttribute("aria-label", title);
        el.onmousedown = e => e.preventDefault();
        el.onclick = e => {
            e.stopPropagation();
            click();
        };
        return el;
    }

    function addSource(session, index, field, container) {
        const name = session.names[index];
        const store = field.editingArea.content;
        const html = container.querySelector(".plain-text-input");
        const htmlBadge = container.querySelector(".plain-text-badge");
        const richInput = container.querySelector(".rich-text-input");
        const header = container.querySelector(".field-state");
        // For fields configured as plain text, Anki's badge toggles the
        // *rich* input. The HTML input itself is always available there.
        const htmlFirst = session.plain[index];
        const panel = document.createElement("div");
        panel.className = "workspace-source";
        panel.id = "anki-md-source-" + index;
        panel.hidden = true;
        const bar = document.createElement("span");
        bar.className = "workspace-source-bar";
        bar.setAttribute("role", "group");
        bar.setAttribute("aria-label", name + " Markdown 操作");
        const area = document.createElement("textarea");
        area.rows = 1;
        area.spellcheck = false;
        area.autocomplete = "off";
        area.setAttribute("aria-label", name + " Markdown");
        area.value = session.sources[index];
        let original = session.originals[index];
        const warning = document.createElement("div");
        warning.className = "workspace-md-warning";
        warning.setAttribute("role", "status");
        const restore = button("还原 HTML", "恢复本次 Markdown 编辑前的内容和样式", () => {
            if (original !== null) replace(0, area.value.length, original);
        });
        const error = document.createElement("div");
        error.className = "workspace-md-warning";
        error.setAttribute("role", "alert");
        error.hidden = true;
        function updateControls() {
            const empty = !area.value.trim();
            bar.hidden = panel.hidden || empty;
            restore.hidden = panel.hidden || original === null || area.value === original;
            warning.hidden = original === null || empty;
            warning.textContent = warning.hidden ? "" : restore.hidden
                ? "此字段含自定义 HTML，编辑 Markdown 可能改变样式。"
                : "已重新渲染。切换笔记前可还原原始格式。";
            error.hidden = true;
        }
        updateControls();
        panel.append(warning, error, area);
        const shortcut = session.shortcut ? " (Ctrl/⌘ + Alt/Option + M)" : "";
        const toggle = button("MD", "打开/关闭 Markdown 编辑器" + shortcut, toggleMarkdown);
        toggle.className = "workspace-md-toggle";
        toggle.setAttribute("aria-pressed", "false");
        toggle.setAttribute("aria-controls", panel.id);
        restore.className = "workspace-md-restore";
        header.prepend(restore, bar);
        htmlBadge.before(toggle);
        // One native collapsible, two mutually exclusive source views. Keep
        // Markdown out of CodeMirror, whose content is bound to Anki's HTML.
        html.append(panel);
        // Limit preview styling to Anki's shadow root. It never enters the field HTML.
        const rich = container.querySelector(".rich-text-editable")?.shadowRoot;
        const previewCSS = document.createElement("style");
        previewCSS.textContent = `
          anki-editable > .title:first-child { font-weight: bold; margin-bottom: .4em; }
          anki-editable pre.md-code {
            white-space: pre-wrap; tab-size: 4; padding: .55em .7em; font-size: .88em;
            border-radius: var(--border-radius); background: var(--canvas-code); color-scheme: light;
          }
          anki-editable.nightMode pre.md-code {color-scheme: dark;}
          .md-code :is(.k,.kt,.kc,.kn,.kd) {color: light-dark(#7144bb,#c6a5ff);}
          .md-code :is(.s,.s1,.s2,.mi,.mf) {color: light-dark(#107052,#89d7b9);}
          .md-code :is(.c,.c1,.cm) {color: var(--fg-subtle);font-style:italic;}
          anki-editable table:has(thead) {border-collapse: collapse;}
          anki-editable table:has(thead) :is(th,td) {border: 1px solid var(--border); padding: .2em .55em;}
          anki-editable p { margin: 0 0 .45em; }
          anki-editable p:last-child { margin-bottom: 0; }`;
        rich?.append(previewCSS);
        let revision = 0;
        let lastSource = area.value;
        let pending = false;
        let timer;
        const send = (action, ...args) => session.send([action, index, ...args]);

        function fit() {
            if (panel.hidden || !area.clientWidth) return;
            const top = area.scrollTop;
            area.style.height = "auto";
            area.style.height = Math.min(340, area.scrollHeight) + "px";
            area.scrollTop = top;
        }

        function showMarkdown(show) {
            panel.hidden = !show;
            toggle.setAttribute("aria-pressed", String(show));
            updateControls();
            if (show) {
                visible.add(index);
            } else {
                visible.delete(index);
                if (document.activeElement === area) area.blur();
            }
        }

        function openMarkdown(focus) {
            container.querySelector('.collapse-label[aria-expanded="false"]')?.click();
            // Use the native toggle to keep field state, folding and keyboard
            // navigation in sync. Its own focus callback runs asynchronously.
            if (htmlFirst ? richInput.hidden : html.hidden) htmlBadge.click();
            showMarkdown(true);
            fit();
            requestAnimationFrame(() => {
                if (session !== active || panel.hidden) return;
                fit();
                if (focus) area.focus();
            });
        }

        function toggleMarkdown() {
            if (panel.hidden) return openMarkdown(true);
            showMarkdown(false);
            if (!htmlFirst && !html.hidden) htmlBadge.click();
            else field.editingArea.refocus();
        }

        function switchToHtml(event) {
            if (panel.hidden) return;
            // Anki would close the already open source pane. Swap its editor
            // instead, then recompute the native line layout at visible width.
            event.preventDefault();
            event.stopImmediatePropagation();
            showMarkdown(false);
            const cm = html.querySelector(".CodeMirror")?.CodeMirror;
            cm?.refresh();
            cm?.focus();
        }
        htmlBadge.addEventListener("click", switchToHtml, true);
        const visibility = new MutationObserver(() => {
            if (html.hidden && !panel.hidden) showMarkdown(false);
        });
        visibility.observe(html, {attributes: true, attributeFilter: ["hidden"]});

        function flush() {
            clearTimeout(timer);
            session.send(["flush"]);
        }

        function update(event) {
            if (event?.isComposing) return;
            if (area.value === lastSource) return;
            lastSource = area.value;
            updateControls();
            fit();
            const seq = ++revision;
            pending = true;
            session.send(["input", index, area.value, seq], html => {
                if (seq !== revision || html == null) return;
                pending = false;
                // Closing the HTML pane may refocus the rich input while the
                // render is in flight. Anki pauses its store mirror on focus.
                const focused = rich?.activeElement;
                focused?.blur();
                store.set(html);
                send("shown", read(store));
                focused?.focus({preventScroll: true});
            });
            // Two different Markdown spellings can produce identical HTML, in
            // which case the native store won't schedule a save on its own.
            clearTimeout(timer);
            timer = setTimeout(flush, 650);
        }

        area.addEventListener("input", update);
        area.addEventListener("compositionend", update);
        area.addEventListener("blur", flush);
        area.addEventListener("focus", () => {
            if (pending) return;
            const seq = revision;
            session.send(["read", index, read(store)], result => {
                if (result) setSource(seq, ...result);
            });
        });

        function setSource(seq, value, baseline) {
            if (seq !== revision) return;
            original = baseline;
            if (value !== area.value) {
                lastSource = area.value = value;
                fit();
            }
            updateControls();
        }

        function replace(from, to, text, offset = 0) {
            area.focus();
            area.setSelectionRange(from, to);
            // Chromium's insertText also records the edit in the native undo stack.
            if (!document.execCommand(text ? "insertText" : "delete", false, text)) {
                area.setRangeText(text, from, to, "end");
                update();
            }
            const end = from + text.length - offset;
            area.setSelectionRange(end, end);
        }

        function wrap(prefix, suffix) {
            const a = area.selectionStart, b = area.selectionEnd;
            replace(a, b, prefix + area.value.slice(a, b) + suffix, suffix.length);
        }

        function cloze(same) {
            let number = 0;
            for (const match of area.value.matchAll(/\{\{c(\d+(?:,\d+)*)::/g)) {
                number = Math.max(number, ...match[1].split(",").map(Number));
            }
            wrap("{{c" + Math.max(1, same ? number : number + 1) + "::", "}}");
        }

        function insertCode() {
            const selected = area.value.slice(area.selectionStart, area.selectionEnd);
            const longest = Math.max(0, ...Array.from(selected.matchAll(/`+/g), m => m[0].length));
            if (selected && !selected.includes("\n")) {
                const mark = "`".repeat(longest + 1);
                const pad = /^`|`$/.test(selected) ? " " : "";
                wrap(mark + pad, pad + mark);
            } else {
                const mark = "`".repeat(Math.max(3, longest + 1));
                const newline = area.selectionStart && area.value[area.selectionStart-1] !== "\n";
                wrap((newline ? "\n" : "") + mark + "\n", "\n" + mark + "\n");
            }
        }

        function continueList() {
            const pos = area.selectionStart;
            if (pos !== area.selectionEnd || (pos < area.value.length && area.value[pos] !== "\n"))
                return false;
            const before = area.value.slice(0, pos);
            const line = before.slice(before.lastIndexOf("\n") + 1);
            const match = line.match(/^(\s*)([-*+]|\d{1,9}[.)])\s+(\[[ xX]\]\s+)?(.*)$/);
            if (!match) return false;
            let fence = "";
            for (const m of before.matchAll(/^ {0,3}(`{3,}|~{3,})(.*)$/gm)) {
                if (!fence) fence = m[1];
                else if (m[1].startsWith(fence) && !m[2].trim()) fence = "";
            }
            if (fence) return false;
            const [, indent, marker, checkbox, body] = match;
            if (!body.trim()) {
                replace(pos - line.length, pos, "");
            } else {
                const next = marker.replace(/^\d+/, n => String(Number(n) + 1));
                replace(pos, pos, "\n" + indent + next + (checkbox ? " [ ] " : " "));
            }
            return true;
        }

        area.addEventListener("paste", e => {
            const file = Array.from(e.clipboardData?.files || []).find(f => f.type === "image/png");
            if (!file) return;
            e.preventDefault();
            e.stopPropagation();
            const seq = revision, start = area.selectionStart, end = area.selectionEnd;
            const reader = new FileReader();
            reader.onload = () => {
                if (seq !== revision || document.activeElement !== area) return;
                session.send(["image", index, reader.result.split(",")[1]], fileName => {
                    if (seq !== revision || document.activeElement !== area) return;
                    if (fileName) replace(start, end, "![](<" + fileName + ">)");
                    else {
                        error.textContent = "无法粘贴图片，请使用富文本区";
                        error.hidden = false;
                    }
                });
            };
            reader.readAsDataURL(file);
        });
        const codeButton = button("代码", "将选区设为代码，空选区插入代码块", insertCode);

        if (index === 0) {
            bar.append(button("挖空", "选中文字挖空 (Ctrl/⌘+Shift+C)", () => cloze(false)));
            bar.append(codeButton);
            bar.append(button("取消挖空", "移除本字段的所有挖空，保留答案", () => {
                const seq = revision;
                session.send(["uncloze", index, area.value], value => {
                    if (seq === revision && value != null && value !== area.value)
                        replace(0, area.value.length, value);
                });
            }));
        } else bar.append(codeButton);

        area.addEventListener("keydown", e => {
            if (e.isComposing || e.keyCode === 229) return;
            const key = e.key.toLowerCase();
            if (session.lists && e.key === "Enter" && !e.ctrlKey && !e.metaKey &&
                !e.altKey && !e.shiftKey && continueList()) {
                e.preventDefault();
                e.stopPropagation();
            } else if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                toggleMarkdown();
                toggle.focus();
            } else if (e.ctrlKey || e.metaKey) {
                if (index === 0 && e.shiftKey && key === "c") cloze(e.altKey);
                else if (!e.shiftKey && !e.altKey && key === "b") wrap("**", "**");
                else if (!e.shiftKey && !e.altKey && key === "i") wrap("*", "*");
                else return;
                e.preventDefault();
                e.stopPropagation();
            }
        });

        function toggleKey(e) {
            if (e.isComposing || e.repeat || !(e.ctrlKey || e.metaKey)) return;
            if (e.shiftKey && !e.altKey && e.code === "KeyX") return switchToHtml(e);
            if (!session.shortcut || !e.altKey || e.shiftKey || e.code !== "KeyM") return;
            e.preventDefault();
            e.stopPropagation();
            toggleMarkdown();
        }
        container.addEventListener("keydown", toggleKey, true);

        const observer = new ResizeObserver(fit);
        observer.observe(panel);
        if (visible.has(index) || (session.example && index === 0))
            openMarkdown(session.example && index === 0);
        return {
            current: () => read(store),
            setSource,
            remove() {
                clearTimeout(timer);
                container.removeEventListener("keydown", toggleKey, true);
                htmlBadge.removeEventListener("click", switchToHtml, true);
                visibility.disconnect();
                observer.disconnect();
                restore.remove();
                bar.remove();
                toggle.remove();
                panel.remove();
                previewCSS.remove();
            },
        };
    }

    function mount(config) {
        const next = JSON.stringify(config.open);
        if (defaults !== next) {
            visible.clear();
            config.names.forEach((name, i) => { if (config.open.includes(name)) visible.add(i); });
            defaults = next;
        }
        const session = active = {
            ...config, views: [],
            send(args, done) {
                if (session !== active) return;
                pycmd("ankimarkdown:" + JSON.stringify([session.token, ...args]), value => {
                    if (session === active && done) done(value);
                });
            },
        };
        // Let Anki create its field widgets and finish normalizing loaded HTML.
        setTimeout(() => {
            if (active !== session) return;
            const fields = require("anki/NoteEditor").instances[0].fields;
            const containers = document.querySelectorAll(".field-container");
            session.views = config.names.map((_, i) => addSource(session, i, fields[i], containers[i]));
            session.send(["mounted", session.views.map(view => view.current())]);
        }, 0);
    }

    function dispose() {
        const old = active;
        active = null;
        old?.views.forEach(v => v.remove());
    }

    function nativeEdit(token, index, revision, source, baseline) {
        if (active?.token === token) active.views[index]?.setSource(revision, source, baseline);
    }

    return { mount, dispose, nativeEdit };
}
