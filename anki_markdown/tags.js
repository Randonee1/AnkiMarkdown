// One row per face. Bind to that row only, so old views never share handlers.
(() => {
    const row = document.querySelector(".md-sheet > .tags[data-md-tags]");
    if (!row || row.dataset.bound) return;
    row.dataset.bound = "1";
    const tr = (en, zh) => row.dataset.lang === "zh" ? zh : en;
    const delay = Number(row.dataset.delay);
    const active = delay > 0 && typeof pycmd === "function";
    const keys = [...row.querySelectorAll("kbd")];
    const prefix = "md-tags:";
    let pending, timer, completed;
    function cancel() {
        clearTimeout(timer);
        pending = null;
    }
    function send(action, part) {
        cancel();
        if (row.isConnected && active) {
            pycmd(prefix + action + ":" + row.dataset.mdTags + ":" + part.dataset.pos);
        }
    }
    function hit(event) {
        const key = event.target.closest("kbd[data-tag]");
        return event.target.closest("[data-pos]") ||
            (event.target === key || event.type === "contextmenu" ? key?.lastElementChild : null);
    }
    for (const [index, key] of keys.entries()) {
        const path = key.dataset.tag;
        key.className = "tag";
        key.title = path;
        key.replaceChildren();
        const parts = path.split("::");
        for (const [level, label] of parts.entries()) {
            if (level) {
                const sep = document.createElement("span");
                sep.className = "sep";
                sep.textContent = "›";
                sep.setAttribute("aria-hidden", "true");
                key.append(sep);
            }
            const part = document.createElement("a");
            part.textContent = label;
            part.dataset.pos = index + ":" + level;
            if (active) {
                part.tabIndex = 0;
                part.setAttribute("role", "button");
                part.setAttribute("aria-label", tr("Search tag ", "搜索标签 ") + parts.slice(0, level + 1).join("::"));
                part.title = path + "\n" + tr("Click to search all decks · Double-click for this deck and subdecks · Right-click to copy the full path", "单击搜索全部 · 双击限本牌组及子牌组 · 右键复制完整路径");
            }
            key.append(part);
        }
    }
    row.replaceChildren(...keys);
    function stop(event) {
        event.preventDefault();
        event.stopPropagation();
    }
    row.addEventListener("click", event => {
        stop(event);
        const part = hit(event);
        if (!active || !part || event.button !== 0) return;
        completed = null;
        if (pending === part) {
            completed = part;
            send("deck", part);
        } else {
            cancel();
            pending = part;
            timer = setTimeout(() => send("all", part), delay);
        }
    });
    // WebEngine normally sends click, click, dblclick. Some devices send just
    // click, dblclick. Consume a completed pair without dispatching twice.
    row.addEventListener("dblclick", event => {
        stop(event);
        const part = hit(event);
        if (active && part && part !== completed) send("deck", part);
        completed = null;
    });
    if (!active) return;
    row.addEventListener("contextmenu", event => {
        const part = hit(event);
        if (!part) return;
        stop(event);
        send("copy", part);
    });
    // Qt normally assigns Space and Return to flipping/rating before the page sees them.
    let focused = false;
    function release() {
        if (focused) pycmd(prefix + "blur");
        focused = false;
    }
    row.addEventListener("focusin", event => {
        const part = hit(event);
        if (!part) return;
        focused = true;
        pycmd(prefix + "focus:" + row.dataset.mdTags + ":" + part.dataset.pos);
    });
    row.addEventListener("focusout", release);
    row.addEventListener("keydown", event => {
        const part = hit(event);
        if (!part || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.key === "Enter" || event.key === " ") {
            stop(event);
            if (!event.repeat) send(event.shiftKey ? "deck" : "all", part);
        }
    });
    const unmount = new MutationObserver(() => {
        if (row.isConnected) return;
        cancel();
        release();
        unmount.disconnect();
    });
    unmount.observe(row.closest("#qa") || document.body, {childList: true, subtree: true});
})();
