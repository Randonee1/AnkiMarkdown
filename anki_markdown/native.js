// Runs in Anki's own editor webview. Both native inputs share the same store.
function createMarkdown(css, enhanceSource, look, format) {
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

    // Shortcuts come from the add-on settings. Ctrl also stands for Command.
    let shortcuts = [];
    const shifted = '~!@#$%^&*()_+{}|:"<>?', base = "`1234567890-=[]\\;',./";
    const codes = {
        "`": "Backquote", "-": "Minus", "=": "Equal", "[": "BracketLeft", "]": "BracketRight",
        "\\": "Backslash", ";": "Semicolon", "'": "Quote", ",": "Comma", ".": "Period", "/": "Slash",
    };
    function setShortcuts(map) {
        shortcuts = Object.entries(map).flatMap(([action, keys]) => keys.map(text => {
            const parts = text.toLowerCase().split("+");
            return {action, text, key: parts.pop(), mods: parts};
        }));
    }

    function actionOf(e) {
        if (e.isComposing || e.keyCode === 229 || e.getModifierState("AltGraph")) return;
        const typed = e.key.toLowerCase();
        const plain = e.shiftKey && shifted.includes(e.key) ? base[shifted.indexOf(e.key)] : typed;
        return shortcuts.find(({key, mods}) => {
            if (mods.includes("ctrl") !== (e.ctrlKey || e.metaKey) ||
                mods.includes("alt") !== e.altKey || mods.includes("shift") !== e.shiftKey) return false;
            // Option and other keyboard layouts change e.key, not the physical key.
            const letter = /^[a-z]$/.test(key);
            const code = letter ? "Key" + key.toUpperCase() : codes[key] || "Digit" + key;
            return plain === key || e.code === code && !(letter && /^[a-z]$/.test(typed));
        })?.action;
    }

    // Rich text keeps Anki's own keys. Only inline code has none, so provide it
    // for every note type.
    function toggleRichCode(root) {
        const selection = root.getSelection();
        const node = selection.rangeCount && selection.getRangeAt(0).commonAncestorContainer;
        const code = (node?.nodeType === Node.TEXT_NODE ? node.parentNode : node)?.closest?.("code");
        if (code?.closest("pre")) return;
        if (!code) return wrap("<code>", "</code>");
        // Edit the nodes directly, as Anki does when it removes its own formats.
        const range = document.createRange(), content = document.createDocumentFragment();
        content.append(...code.childNodes);
        const [first, last] = [content.firstChild, content.lastChild];
        code.replaceWith(content);
        if (!first) return;
        range.setStartBefore(first);
        range.setEndAfter(last);
        selection.removeAllRanges();
        selection.addRange(range);
    }
    document.addEventListener("keydown", e => {
        const host = e.target.closest?.(".rich-text-editable, .plain-text-input .CodeMirror");
        if (!host || actionOf(e) !== "code") return;
        e.preventDefault();
        e.stopPropagation();
        if (host.shadowRoot) toggleRichCode(host.shadowRoot);
        else wrap("<code>", "</code>");
    });

    function addSource(session, index, field, container) {
        const tr = (en, zh) => session.chinese ? zh : en;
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
        const restore = button(tr("Restore HTML", "还原 HTML"), tr("Restore the content and formatting from before this Markdown edit", "恢复本次 Markdown 编辑前的内容和样式"), () => {
            if (original !== null) replace(0, area.value.length, original);
        });
        const error = document.createElement("div");
        error.className = "workspace-md-warning";
        error.setAttribute("role", "alert");
        error.hidden = true;
        const issues = document.createElement("div");
        issues.className = "workspace-md-warning";
        issues.setAttribute("role", "status");
        issues.hidden = true;
        let checkTimer;
        function scheduleCheck() {
            clearTimeout(checkTimer);
            issues.hidden = true;
            if (panel.hidden || !area.value.trim()) return;
            const seq = revision;
            checkTimer = setTimeout(() => session.send(["check", index], messages => {
                if (!messages || seq !== revision || panel.hidden) return;
                issues.textContent = messages.join(tr(" · ", "。"));
                issues.hidden = !messages.length;
            }), 420);
        }
        function warn(message) {
            error.textContent = message;
            error.hidden = false;
        }
        function updateControls() {
            const empty = !area.value.trim();
            restore.hidden = panel.hidden || original === null || area.value === original;
            warning.hidden = original === null || empty;
            warning.textContent = warning.hidden ? "" : restore.hidden
                ? tr("This field contains custom HTML. Editing Markdown may change its formatting.", "此字段含自定义 HTML，编辑 Markdown 可能改变样式。")
                : tr("Rendered again. You can restore the original formatting before switching notes.", "已重新渲染。切换笔记前可还原原始格式。");
            error.hidden = true;
        }
        updateControls();
        panel.append(warning, error, issues, area);
        const key = shortcuts.find(({action}) => action === "toggle_markdown");
        const shortcut = key ? " (" + key.text + ")" : "";
        const toggle = button("MD", tr("Toggle Markdown editor", "打开/关闭 Markdown 编辑器") + shortcut, toggleMarkdown);
        toggle.className = "workspace-md-toggle";
        toggle.setAttribute("aria-pressed", "false");
        toggle.setAttribute("aria-controls", panel.id);
        restore.className = "workspace-md-restore";
        header.prepend(restore);
        htmlBadge.before(toggle);
        // One native collapsible, two mutually exclusive source views. Keep
        // Markdown out of CodeMirror, whose content is bound to Anki's HTML.
        html.append(panel);
        const rich = container.querySelector(".rich-text-editable")?.shadowRoot;
        let revision = 0;
        let lastSource = area.value;
        let pending = false;
        let timer;
        const send = (action, ...args) => session.send([action, index, ...args]);
        const sourceView = enhanceSource(area, session, replace, format, apply);

        function fit() {
            if (panel.hidden || !area.clientWidth) return;
            const top = area.scrollTop;
            area.style.height = "auto";
            area.style.height = Math.min(340, area.scrollHeight) + "px";
            area.scrollTop = top;
            sourceView.refresh();
        }

        function showMarkdown(show) {
            closePrompt();
            sourceView.closeSearch();
            panel.hidden = !show;
            toggle.setAttribute("aria-pressed", String(show));
            updateControls();
            scheduleCheck();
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
                if (focus) {
                    area.focus({preventScroll: true});
                    if (area.getBoundingClientRect().top >= window.innerHeight)
                        area.scrollIntoView({block: "nearest"});
                }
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
            scheduleCheck();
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
        area.addEventListener("blur", () => {
            session.send(["focus", null]);
            flush();
        });
        area.addEventListener("focus", () => {
            session.send(["focus", index]);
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
            scheduleCheck();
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

        function edit(change) {
            if (!change) return false;
            const {from, to, text, start, stop} = change;
            if (area.value.slice(from, to) !== text) replace(from, to, text);
            area.setSelectionRange(start, stop);
            return true;
        }

        function apply(action, reverse) {
            const selection = [area.value, area.selectionStart, area.selectionEnd];
            return edit(action === "indent" ? format.indentList(...selection, reverse) :
                format.run(action, ...selection));
        }

        let prompt = null;
        function closePrompt() {
            prompt?.remove();
            prompt = null;
        }

        function editHint(value, submit) {
            closePrompt();
            const label = document.createElement("label");
            label.className = "workspace-md-prompt";
            const input = document.createElement("input");
            input.type = "text";
            input.value = value;
            label.append(tr("Cloze hint", "挖空提示"), input, tr("Enter to save, leave blank to remove, Esc to cancel", "回车保存，留空删除，Esc 取消"));
            prompt = label;
            sourceView.editor.before(label);
            input.addEventListener("keydown", event => {
                event.stopPropagation();
                if (event.isComposing || event.keyCode === 229) return;
                if (event.key !== "Enter" && event.key !== "Escape") return;
                event.preventDefault();
                const next = input.value;
                area.focus({preventScroll: true});
                if (event.key === "Enter") submit(next);
            });
            input.addEventListener("blur", closePrompt);
            input.focus();
            input.select();
        }

        function editCloze(action) {
            const source = area.value, seq = revision;
            const a = area.selectionStart, b = area.selectionEnd;
            // DOM offsets count UTF-16 units. Python counts Unicode code points.
            const start = Array.from(source.slice(0, a)).length;
            const stop = start + Array.from(source.slice(a, b)).length;
            function apply(hint = null) {
                if (source !== area.value || revision !== seq) return;
                session.send(["cloze", index, source, start, stop, action, hint], edit => {
                    if (!edit || seq !== revision || source !== area.value ||
                        document.activeElement !== area || panel.hidden) return;
                    if (edit.error) return warn(edit.error);
                    if ("hint" in edit) return editHint(edit.hint, apply);
                    const chars = Array.from(source);
                    const from = chars.slice(0, edit.start).join("").length;
                    const to = from + chars.slice(edit.start, edit.stop).join("").length;
                    if (source.slice(from, to) !== edit.text)
                        replace(from, to, edit.text, edit.offset || 0);
                });
            }
            apply();
        }

        function continueList() {
            const pos = area.selectionStart;
            if (pos !== area.selectionEnd || (pos < area.value.length && area.value[pos] !== "\n"))
                return false;
            const before = area.value.slice(0, pos);
            const line = before.slice(before.lastIndexOf("\n") + 1);
            const match = line.match(/^(\s*)([-*+]|\d{1,9}[.)])\s+(\[[ xX]\]\s+)?(.*)$/);
            if (!match) return false;
            if (format.fenceBefore(before, pos)) return false;
            const [, indent, marker, checkbox, body] = match;
            if (!body.trim()) {
                // Leave a nested list one level at a time.
                if (!indent || !apply("indent", true)) replace(pos - line.length, pos, "");
            } else {
                const next = marker.replace(/^\d+/, n => String(Number(n) + 1));
                replace(pos, pos, "\n" + indent + next + (checkbox ? " [ ] " : " "));
            }
            return true;
        }

        area.addEventListener("paste", e => {
            const file = Array.from(e.clipboardData?.files || []).find(f => f.type === "image/png");
            if (!file) {
                // Pasting an address over some words turns them into a link.
                const url = e.clipboardData?.getData("text/plain").trim() || "";
                const [a, b] = [area.selectionStart, area.selectionEnd];
                if (!edit(format.paste(area.value, a, b, url))) return;
                e.preventDefault();
                e.stopPropagation();
                return;
            }
            e.preventDefault();
            e.stopPropagation();
            const seq = revision, start = area.selectionStart, end = area.selectionEnd;
            const reader = new FileReader();
            reader.onload = () => {
                if (seq !== revision || document.activeElement !== area) return;
                session.send(["image", index, reader.result.split(",")[1]], fileName => {
                    if (seq !== revision || document.activeElement !== area) return;
                    if (fileName) {
                        const line = area.value.slice(0, start).split("\n").pop();
                        const separate = /^ {0,3}(?:`{3,}|~{3,})[ \t]*$/.test(line);
                        replace(start, end, (separate ? "\n" : "") + "![](<" + fileName + ">)");
                    } else {
                        error.textContent = tr("Cannot paste this image. Use the rich-text editor.", "无法粘贴图片，请使用富文本区");
                        error.hidden = false;
                    }
                });
            };
            reader.readAsDataURL(file);
        });

        area.addEventListener("keydown", e => {
            if (e.isComposing || e.keyCode === 229 || sourceView.composing) return;
            if (sourceView.handleKey(e)) {
                e.preventDefault();
                e.stopPropagation();
                return;
            }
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
            } else {
                const action = actionOf(e);
                const cloze = action?.match(/^cloze_(.*)$/)?.[1];
                // Cards are only made from Content. Elsewhere Anki handles these keys.
                if (!action || action === "toggle_markdown" || cloze && index) return;
                if (cloze) editCloze(cloze);
                else apply(action);
                e.preventDefault();
                e.stopPropagation();
            }
        });

        function toggleKey(e) {
            if (e.isComposing || e.repeat) return;
            if ((e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey && e.code === "KeyX")
                return switchToHtml(e);
            if (actionOf(e) !== "toggle_markdown") return;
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
                sourceView.closeSearch();
                clearTimeout(timer);
                clearTimeout(checkTimer);
                container.removeEventListener("keydown", toggleKey, true);
                htmlBadge.removeEventListener("click", switchToHtml, true);
                visibility.disconnect();
                observer.disconnect();
                restore.remove();
                toggle.remove();
                panel.remove();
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
            const stop = fields[0].editingArea.content.subscribe(look.content);
            look.apply();
            const containers = document.querySelectorAll(".field-container");
            session.views = config.names.map((_, i) => addSource(session, i, fields[i], containers[i]));
            session.send(["mounted", session.views.map(view => view.current())]);
            session.views.push({ remove: stop });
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

    function contentStatus(token, message) {
        if (active?.token !== token) return;
        const host = document.querySelector(".field-container");
        if (!host) return;
        if (!active.notice) {
            const notice = active.notice = document.createElement("div");
            notice.className = "workspace-content-required";
            notice.setAttribute("role", "alert");
            host.prepend(notice);
            active.views.push({remove: () => notice.remove()});
        }
        active.notice.textContent = message;
        active.notice.hidden = !message;
    }

    return { mount, dispose, nativeEdit, look, setShortcuts, contentStatus };
}
