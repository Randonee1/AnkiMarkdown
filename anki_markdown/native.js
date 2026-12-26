// Runs in Anki's own editor webview. Both native inputs share the same store.
function createMarkdown(css) {
    const style = document.createElement("style");
    style.textContent = css;
    document.head.append(style);
    let active = null;
    const visible = new Set();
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
        const panel = document.createElement("div");
        panel.className = "workspace-source";
        panel.hidden = true;
        const bar = document.createElement("div");
        bar.className = "workspace-source-bar";
        const label = document.createElement("span");
        label.textContent = "Markdown";
        label.title = "下方是可编辑的原生富文本，<> 可查看 HTML。修改源码会重新生成该字段的格式。";
        bar.append(label);
        const area = document.createElement("textarea");
        area.rows = 2;
        area.spellcheck = false;
        area.autocomplete = "off";
        area.setAttribute("aria-label", name + " Markdown");
        area.placeholder = index === 0 ? "# 标题（可选）\n\n正文或 {{c1::挖空}}" : "输入 Markdown";
        area.value = session.sources[index];
        panel.append(bar, area);
        const toggle = button("MD", "编辑 Markdown 源码", () => open(panel.hidden, true));
        toggle.className = "workspace-md-toggle";
        toggle.setAttribute("aria-pressed", "false");
        container.querySelector(".field-state").prepend(toggle);
        container.querySelector(".editor-field").prepend(panel);
        // Limit preview styling to Anki's shadow root. It never enters the field HTML.
        const rich = container.querySelector(".rich-text-editable")?.shadowRoot;
        const previewCSS = document.createElement("style");
        previewCSS.textContent = `
          anki-editable > .title:first-child { font-weight: bold; margin-bottom: .4em; }
          anki-editable pre.md-code { white-space: pre-wrap; tab-size: 4; }
          anki-editable p { margin: 0 0 .45em; }
          anki-editable p:last-child { margin-bottom: 0; }`;
        rich?.append(previewCSS);
        let revision = 0;
        let lastSource = area.value;
        let pending = false;
        let timer;
        const send = (action, ...args) => session.send([action, index, ...args]);

        function fit() {
            if (panel.hidden) return;
            const top = area.scrollTop;
            area.style.height = "auto";
            area.style.height = Math.min(340, Math.max(74, area.scrollHeight + 3)) + "px";
            area.scrollTop = top;
        }

        function open(show, focus) {
            panel.hidden = !show;
            toggle.setAttribute("aria-pressed", String(show));
            if (show) {
                visible.add(index);
                const fold = container.querySelector('.collapse-label[aria-expanded="false"]');
                fold?.click();
                fit();
                if (focus) area.focus();
            } else {
                visible.delete(index);
                if (document.activeElement === area) area.blur();
            }
        }

        function flush() {
            clearTimeout(timer);
            session.send(["flush"]);
        }

        function update() {
            if (area.value === lastSource) return;
            lastSource = area.value;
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
        area.addEventListener("blur", flush);
        area.addEventListener("focus", () => {
            if (pending) return;
            const seq = revision;
            session.send(["read", index, read(store)], source => {
                if (seq === revision && source != null && area.value !== source) {
                    lastSource = area.value = source;
                    fit();
                }
            });
        });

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

        if (index === 0) {
            bar.append(button("挖空", "选中文字挖空 (Ctrl/⌘+Shift+C)", () => cloze(false)));
            bar.append(button("取消挖空", "移除本字段的所有挖空，保留答案", () => {
                const seq = revision;
                session.send(["uncloze", index, area.value], value => {
                    if (seq === revision && value != null && value !== area.value)
                        replace(0, area.value.length, value);
                });
            }));
        }

        area.addEventListener("keydown", e => {
            const key = e.key.toLowerCase();
            if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                open(false, false);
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

        const observer = new ResizeObserver(fit);
        observer.observe(panel);
        if (visible.has(index) || (session.example && index === 0))
            open(true, session.example && index === 0);
        return {
            current: () => read(store),
            setSource(seq, value) {
                if (seq === revision && value !== area.value) {
                    lastSource = area.value = value;
                    fit();
                }
            },
            remove() {
                clearTimeout(timer);
                observer.disconnect();
                toggle.remove();
                panel.remove();
                previewCSS.remove();
            },
        };
    }

    function mount(config) {
        const session = active = {
            ...config, views: [],
            send(args, done) {
                if (session !== active) return;
                pycmd("workspace-md:" + JSON.stringify([session.token, ...args]), value => {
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

    function nativeEdit(token, index, revision, source) {
        if (active?.token === token) active.views[index]?.setSource(revision, source);
    }

    return { mount, dispose, nativeEdit };
}
