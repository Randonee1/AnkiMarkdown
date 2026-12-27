// One capture handler per webview, including Anki's shadow-DOM rich editor.
// Never hand an internal destination (even an invalid one) to the OS.
(function () {
    if (window.ankiMarkdownLinks) return;
    window.ankiMarkdownLinks = true;
    function follow(event) {
        const path = event.composedPath();
        const a = path.find(el => el.localName === "a");
        if (!a || !path.some(el => el.matches?.(".md-sheet, .rich-text-editable, anki-editable"))) return;
        const href = (a.getAttribute("href") || "").trim();
        const cmd = (a.getAttribute("onclick") || href).match(
            /^(?:javascript:)?pycmd\((['"\x60])(?:1423933177_)?([cn]idd)_?([0-9]{13})\1\);?$/);
        let ref = href.replace(/^#/, "") || a.dataset.ankiRef;
        if (cmd) ref = cmd[2] + cmd[3];
        if (!ref || !/^(?:anki:|[cn]idd\d|anki-invalid)/i.test(ref)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (event.type === "click" && !a.closest(".mask") && typeof pycmd === "function") {
            const command = event.ctrlKey || event.metaKey ? "md-browse:" : "md-ref:";
            pycmd(command + (ref.length < 64 ? ref : "invalid"));
        }
    }
    for (const name of ["click", "auxclick", "contextmenu"]) {
        document.addEventListener(name, follow, true);
    }
})();
