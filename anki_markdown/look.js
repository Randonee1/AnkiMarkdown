// Show rich text with the card's own CSS, so changing a card also changes the
// editor. Only Anki's shadow roots are touched. Nothing enters the field HTML.
function createLook() {
    // A card nests these elements. In the editor they are one and the same.
    const roles = ["card", "sheet", "basic", "more", "extra", "text", "val"];
    const any = `\\.(?:nightMode|${roles.join("|")})`;
    const nested = new RegExp(`(${any})\\s+(?=${any}(?![\\w-]))`, "g");
    const theme = /\.nightMode(?![\w-])/g;
    const fontFace = /@font-face\s*{[^}]*}/g;
    // Drop the page layout of a card and cover the padding Anki puts around a
    // field. Formulas are images of a fixed size, equal to about 23.5px on a card,
    // where they take 104% of the text size. A block formula sits between two
    // lines that only hold the caret.
    const editor = `
        anki-editable.card.sheet {display: block; max-width: none; margin: -6px; padding: 10px 14px; border: 0;}
        anki-editable.card.sheet img.mathjax {
            display: inline; max-height: none; margin: 0; border-radius: 0; filter: none;
            zoom: tan(atan2(1.04em, 23.5px));
        }
        anki-editable.card.sheet img.mathjax.empty {width: var(--font-size); height: var(--font-size);}
        anki-editable.card.sheet img.mathjax.block {display: block; margin: 0 auto; transform: none;}
        anki-editable.card.sheet anki-frame[block="true"] {
            display: block; margin: var(--formula, 1em) 0; line-height: 0;
        }`;
    const faces = document.createElement("style");
    document.head.append(faces);
    const fields = new Map();
    let css = "", names = [], basic = false;

    function use(source, fieldNames) {
        faces.textContent = (source.match(fontFace) || []).join("\n");
        css = source.replace(fontFace, "")
            .replace(nested, "$1")
            // On a card the theme sits above the fields, so it must not outrank them.
            .replace(theme, ":where(.nightMode)") + editor;
        names = fieldNames;
        basic = false;
    }

    function mark(root, i) {
        const extra = names[i] === "Extra";
        const wanted = {
            card: true, sheet: true, text: i === 0, val: i > 0, more: i > 0,
            extra, basic: extra && basic,
        };
        const editable = root.querySelector("anki-editable");
        for (const role of roles) editable?.classList.toggle(role, wanted[role]);
    }

    function apply() {
        document.querySelectorAll(".rich-text-editable").forEach((host, i) => {
            const root = host.shadowRoot;
            if (!root) return;
            let field = fields.get(root);
            if (!field) {
                // Anki adds the editable element once its own styles are loaded.
                const observer = new MutationObserver(() => mark(root, i));
                observer.observe(root, {childList: true});
                const style = root.appendChild(document.createElement("style"));
                fields.set(root, field = {style, observer});
            }
            if (field.style.textContent !== css) field.style.textContent = css;
            mark(root, i);
        });
    }

    // Without clozes, the answer in Extra is as large as the question.
    function content(html) {
        const plain = !/\{\{c\d+(?:,\d+)*::/.test(html);
        if (plain === basic) return;
        basic = plain;
        apply();
    }

    function clear() {
        for (const [root, {style, observer}] of fields) {
            observer.disconnect();
            style.remove();
            root.querySelector("anki-editable")?.classList.remove(...roles);
        }
        fields.clear();
    }

    return {use, apply, content, clear};
}
