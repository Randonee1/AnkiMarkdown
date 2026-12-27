// Formatting commands for Markdown source. Each one takes the text and the
// selection, and returns a single edit {from, to, text, start, stop} so that one
// undo reverts it. start and stop are the new selection. No DOM access here.
function createFormat() {
    function fenceAt(line, fence) {
        const m = line.match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
        if (!m) return fence;
        if (fence) return m[1].startsWith(fence) && !m[2].trim() ? "" : fence;
        return m[1][0] === "`" && m[2].includes("`") ? "" : m[1];
    }

    // The fence still open where the line containing pos starts.
    function fenceBefore(text, pos) {
        return text.slice(0, pos).split("\n").slice(0, -1)
            .reduce((fence, line) => fenceAt(line, fence), "");
    }

    // Whole lines touched by a selection. A final newline selects no further line.
    function lineRange(text, a, b) {
        if (b > a && text[b - 1] === "\n") --b;
        const to = text.indexOf("\n", b);
        return [a ? text.lastIndexOf("\n", a - 1) + 1 : 0, to < 0 ? text.length : to];
    }

    const CODE = /(?<!`)(`+)(?!`)(.*?[^`])\1(?!`)/g;
    const INLINE = {
        bold: {marks: ["**", "**"], find: [/(\*\*|__)(?=\S)(.*?\S)\1/g]},
        italic: {
            marks: ["*", "*"],
            find: [/(\*)(?=\S)([^*]*?[^\s*])\*/g, /(?<!\w)(_)(?=\S)([^_]*?[^\s_])_(?!\w)/g],
        },
        strike: {marks: ["~~", "~~"], find: [/(~~)(?=\S)(.*?\S)~~/g]},
        underline: {marks: ["<u>", "</u>"], find: [/(<u>)(.*?)<\/u>/g]},
    };
    const PREFIX = /^\s*(?:(?:>|[-*+]|\d{1,9}[.)]|#{1,6})\s+)*/;

    // Formatted ranges on one line, with the length of both marks.
    function spans(kind, line) {
        const hide = s => "\0".repeat(s.length);
        if (kind === "code") {
            return Array.from(line.matchAll(CODE), ({0: all, 1: mark, 2: body, index}) => {
                const pad = /^ .*`.* $/.test(body) ? 1 : 0;
                const size = mark.length + pad;
                return {start: index, end: index + all.length, open: size, close: size};
            });
        }
        // Marks inside code, formulas and escapes are ordinary characters.
        line = line.replace(CODE, hide).replace(/\$[^$]+\$|\\[^\w\s]/g, hide);
        if (kind === "italic") {
            for (const s of spans("bold", line)) {
                line = line.slice(0, s.start) + "\0\0" + line.slice(s.start + 2, s.end - 2) +
                    "\0\0" + line.slice(s.end);
            }
        }
        const {marks, find} = INLINE[kind];
        return find.flatMap(pattern => Array.from(line.matchAll(pattern), m => ({
            start: m.index, end: m.index + m[0].length,
            open: marks[0].length, close: marks[1].length,
        })));
    }

    // Remove the marks of some spans, moving the selection along.
    function drop(line, list, a, b) {
        const cuts = list.flatMap(s => [[s.start, s.start + s.open], [s.end - s.close, s.end]])
            .sort((x, y) => y[0] - x[0]);
        for (const [from, to] of cuts) {
            const move = pos => pos >= to ? pos - to + from : Math.min(pos, from);
            line = line.slice(0, from) + line.slice(to);
            [a, b] = [move(a), move(b)];
        }
        return {line, a, b};
    }

    function wrap(kind, line, a, b) {
        ({line, a, b} = drop(line, spans(kind, line).filter(s => a <= s.start && s.end <= b), a, b));
        const body = line.slice(a, b);
        let [open, close] = INLINE[kind]?.marks || [];
        if (kind === "code") {
            const longest = Math.max(0, ...Array.from(body.matchAll(/`+/g), m => m[0].length));
            const mark = "`".repeat(longest + 1), pad = /^`|`$/.test(body) ? " " : "";
            [open, close] = [mark + pad, pad + mark];
        }
        return {
            line: line.slice(0, a) + open + body + close + line.slice(b),
            a: a + open.length, b: b + open.length,
        };
    }

    // Leave out spaces, block markers and one half of a longer cloze.
    function trim(line, a, b) {
        a = Math.max(a, line.match(PREFIX)[0].length);
        const text = () => line.slice(a, b);
        const half = text().match(/^\s*\{\{c[\d,]+::/);
        if (half && !text().includes("}}")) a += half[0].length;
        if (/\}\}\s*$/.test(text()) && !text().includes("{{c")) b = a + text().lastIndexOf("}}");
        while (a < b && /\s/.test(line[a])) ++a;
        while (a < b && /\s/.test(line[b - 1])) --b;
        return [a, b];
    }

    // One press formats the selection, the next one restores it.
    function toggleOne(kind, line, a, b) {
        if (a !== b) {
            const [x, y] = trim(line, a, b);
            if (x < y) [a, b] = [x, y];
        }
        const caret = a === b;
        const inside = spans(kind, line).find(s =>
            caret ? s.start < a && a < s.end : s.start <= a && b <= s.end);
        if (inside) {
            // At the end of formatted text, continue typing after it.
            if (caret && a === inside.end - inside.close) return {line, a: inside.end, b: inside.end};
            return drop(line, [inside], a, b);
        }
        if (!caret) return wrap(kind, line, a, b);
        const [open, close] = kind === "code" ? ["`", "`"] : INLINE[kind].marks;
        const stars = line.slice(0, a).match(/\**$/)[0].length;
        if (line.slice(0, a).endsWith(open) && line.slice(a).startsWith(close) &&
            (kind !== "italic" || stars % 2)) {
            const [from, to] = [a - open.length, a + close.length];
            return {line: line.slice(0, from) + line.slice(to), a: from, b: from};
        }
        // Inside a Latin word or identifier, format the whole word.
        const left = line.slice(0, a).match(/\w+$/), right = line.slice(a).match(/^\w+/);
        if (left && right) {
            const from = a - left[0].length, to = a + right[0].length;
            const done = wrap(kind, line, from, to), at = done.a + a - from;
            return {line: done.line, a: at, b: at};
        }
        return {line: line.slice(0, a) + open + close + line.slice(a), a: a + open.length, b: a + open.length};
    }

    function toggleInline(kind, text, a, b) {
        if (fenceBefore(text, a)) return null;
        const [from, to] = lineRange(text, a, b);
        if (!text.slice(from, to).includes("\n")) {
            const done = toggleOne(kind, text.slice(from, to), a - from, Math.min(b, to) - from);
            return {from, to, text: done.line, start: from + done.a, stop: from + done.b};
        }
        if (kind === "code") return codeBlock(text, a, b);
        // Emphasis cannot cross blocks, so every line gets its own marks.
        let fence = "", pos = from;
        const lines = text.slice(from, to).split("\n").map(line => {
            const start = Math.max(0, a - pos), stop = Math.min(line.length, b - pos);
            pos += line.length + 1;
            const before = fence;
            fence = fenceAt(line, fence);
            const [x, y] = trim(line, start, stop);
            const plain = before || fence || x >= y || /^\s*\|/.test(line);
            const span = !plain && spans(kind, line).find(s => s.start <= x && y <= s.end);
            return {line, x, y, plain, span};
        });
        const work = lines.filter(item => !item.plain);
        if (!work.length) return null;
        const off = work.every(item => item.span);
        for (const item of work) {
            if (off) item.line = drop(item.line, [item.span], 0, 0).line;
            else if (!item.span) item.line = wrap(kind, item.line, item.x, item.y).line;
        }
        const out = lines.map(item => item.line).join("\n");
        return {from, to, text: out, start: from, stop: from + out.length};
    }

    const BLOCK = /^((?: {0,3}> ?)*)(\s*)(#{1,6}(?:\s+|$)|[-*+]\s+|\d{1,9}[.)]\s+)?(.*)$/;

    // Headings, lists and quotes apply to whole lines. Repeating one removes it.
    function toggleBlock(kind, text, a, b) {
        if (fenceBefore(text, a)) return null;
        const [from, to] = lineRange(text, a, b);
        let fence = "";
        const lines = text.slice(from, to).split("\n").map(line => {
            const before = fence;
            fence = fenceAt(line, fence);
            const [, quote, indent, marker = "", body] = line.match(BLOCK);
            return {line, quote, indent, marker, body, plain: !!(before || fence)};
        });
        const single = lines.length === 1;
        const level = kind.match(/^heading_(\d)$/)?.[1];
        const wanted = level ? "#".repeat(level) + " " : kind === "bullet_list" ? "- " : "";
        const same = {
            quote: item => !!item.quote,
            bullet_list: item => /^[-*+]/.test(item.marker),
            numbered_list: item => /^\d/.test(item.marker),
            paragraph: () => true,
        }[kind] || (item => item.marker.trim() === wanted.trim());
        const work = lines.filter(item => kind === "quote" ||
            !item.plain && (single || item.marker || item.body.trim()));
        const off = work.every(same);
        const counts = [];
        for (const item of work) {
            if (kind === "quote") {
                item.line = off ? item.line.replace(/^ {0,3}> ?/, "") : "> " + item.line;
                continue;
            }
            const depth = item.indent.length;
            counts.length = Math.min(counts.length, depth + 1);
            counts[depth] = (counts[depth] || 0) + 1;
            const marker = off ? "" : kind === "numbered_list" ? counts[depth] + ". " : wanted;
            item.line = item.quote + (level ? "" : item.indent) + marker + item.body;
        }
        const out = lines.map(item => item.line).join("\n");
        if (!single) return {from, to, text: out, start: from, stop: from + out.length};
        const move = pos => Math.max(from, Math.min(pos, to) + out.length - (to - from));
        return {from, to, text: out, start: move(a), stop: move(b)};
    }

    // Put a selection on lines of its own between two marks. A formula is part of
    // its paragraph unless blank lines separate it, which adds an empty line.
    function surround(text, a, b, mark, breaks = 1) {
        if (b > a && text[b - 1] === "\n") --b;
        const left = text.slice(0, a), right = text.slice(b);
        const before = left && "\n".repeat(Math.max(0, breaks - left.match(/\n*$/)[0].length));
        const after = right && "\n".repeat(Math.max(0, breaks - right.match(/^\n*/)[0].length));
        return {
            from: a, to: b, at: a + before.length + mark.length,
            text: before + mark + "\n" + text.slice(a, b) + "\n" + mark + after,
        };
    }

    // The caret waits after the opening fence for a language name.
    function codeBlock(text, a, b) {
        let fence = "", open = 0, pos = 0;
        for (const line of text.split("\n")) {
            const next = fenceAt(line, fence), end = pos + line.length;
            if (!fence && next) open = pos;
            const last = fence && !next;
            if ((last || next && end === text.length) && open <= a && a <= end) {
                const from = text.indexOf("\n", open) + 1;
                const body = from ? text.slice(from, last ? Math.max(from, pos - 1) : end) : "";
                return {from: open, to: end, text: body, start: open, stop: open + body.length};
            }
            fence = next;
            pos = end + 1;
        }
        const ticks = Array.from(text.slice(a, b).matchAll(/`+/g), m => m[0].length);
        const {at, ...edit} = surround(text, a, b, "`".repeat(Math.max(2, ...ticks) + 1));
        return {...edit, start: at, stop: at};
    }

    function mathBlock(text, a, b) {
        if (fenceBefore(text, a)) return null;
        const {at, ...edit} = surround(text, a, b, "$$", 2);
        return {...edit, start: at + 1, stop: at + 1 + edit.to - edit.from};
    }

    // Web addresses and the card or note references copied from the browser.
    function address(text) {
        const old = text.match(/^([cn])idd([1-9][0-9]{0,18})$/);
        if (old) text = "anki://" + (old[1] === "n" ? "note/" : "card/") + old[2];
        if (/^anki:/i.test(text)) {
            const match = text.match(/^anki:\/\/(?:note|card)\/([1-9][0-9]{0,18})$/);
            return match && BigInt(match[1]) <= 9223372036854775807n ? text : "";
        }
        return /^(?:[a-z][\w+.-]*:\/\/\S+|mailto:\S+)$/i.test(text) ? text : "";
    }

    const links = /(?<![!\\])\[(?:\\.|[^\]\\\n])*\]\(([^)]*)\)/g;

    function paste(text, a, b, value) {
        if (fenceBefore(text, a)) return null;
        const raw = value.trim();
        const copied = [...raw.matchAll(links)].find(m => m[0] === raw && m[1].startsWith("anki:"));
        const url = address(copied ? copied[1] : raw);
        if (!url) return null;
        const selected = text.slice(a, b);
        if (text.slice(0, a).endsWith("](") && text[b] === ")" && !selected.includes("\n")) {
            return {from:a, to:b, text:url, start:a + url.length, stop:a + url.length};
        }
        if (a === b || address(selected.trim())) return null;
        return link(text, a, b, url);
    }

    function link(text, a, b, url = "") {
        if (fenceBefore(text, a)) return null;
        const [from, to] = lineRange(text, a, b);
        const line = text.slice(from, to);
        if ([...line.matchAll(CODE)].some(m => from + m.index < a && a < from + m.index + m[0].length)) return null;
        const old = Array.from(line.matchAll(links)).find(m =>
            from + m.index < b + (a === b) && a < from + m.index + m[0].length);
        if (old) {
            const stop = from + old.index + old[0].length - 1;
            if (url) {
                const start = stop - old[1].length;
                const value = /[\s()<>]/.test(url) ? "<" + url + ">" : url;
                const end = start + value.length;
                return {from:start, to:stop, text:value, start:end, stop:end};
            }
            return {from: a, to: a, text: "", start: stop - old[1].length, stop};
        }
        let label = text.slice(a, b);
        if (label.includes("\n")) return null;
        if (!url && address(label)) [url, label] = [address(label), ""];
        if (url) url = address(url);
        label = label.replace(/([\\\[\]])/g, "\\$1");
        const target = /[\s()<>]/.test(url) ? "<" + url + ">" : url;
        const out = "[" + label + "](" + target + ")";
        // Continue with whichever half is still missing.
        const at = !label ? a + 1 : url ? a + out.length : a + out.length - 1;
        return {from: a, to: b, text: out, start: at, stop: at};
    }

    // Nest a list item under the one above it, or move it back out. Children
    // start where the text of their parent does: 2 columns for "-", 3 for "1.".
    function indentList(text, a, b, out) {
        const [from, to] = lineRange(text, a, b);
        const item = line => line.match(/^(\s*)([-*+]|\d{1,9}[.)])(\s+)/);
        const lines = text.slice(from, to).split("\n"), first = item(lines[0]);
        if (!first || fenceBefore(text, a)) return null;
        const depth = first[1].length;
        const above = text.slice(0, from).split("\n").slice(0, -1).reverse();
        const items = [];
        for (const line of above) {
            const found = item(line);
            if (found) items.push(found);
            else if (line.trim() && !/^\s/.test(line)) break;
        }
        const near = items.find(m => m[1].length <= depth - (out ? 1 : 0));
        if (out ? !depth : near?.[1].length !== depth) return null;
        const target = out ? near?.[1].length || 0 : near[0].length;
        const number = n => {
            const previous = items.find(m => m[1].length <= target);
            return previous?.[1].length === target ? parseInt(previous[2]) + 1 || n : 1;
        };
        const moved = lines.map((line, i) => {
            const rest = line.replace(/^\s*/, ""), old = line.length - rest.length;
            const text = " ".repeat(Math.max(0, old + target - depth)) + rest;
            return i ? text : text.replace(/^(\s*)(\d{1,9})/, (_, space, n) => space + number(n));
        });
        const result = moved.join("\n");
        if (a !== b && lines.length > 1)
            return {from, to, text: result, start: from, stop: from + result.length};
        const move = pos => Math.max(from, pos + moved[0].length - lines[0].length);
        return {from, to, text: result, start: move(a), stop: move(b)};
    }

    function run(action, text, a, b, value) {
        if (action === "paste") return paste(text, a, b, value);
        if (action === "code" || INLINE[action]) return toggleInline(action, text, a, b);
        if (action === "code_block") return codeBlock(text, a, b);
        if (action === "math_block") return mathBlock(text, a, b);
        if (action === "link") return link(text, a, b);
        return toggleBlock(action, text, a, b);
    }

    return {run, link, paste, indentList, fenceAt, fenceBefore};
}
