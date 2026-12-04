"use strict";

// Turns a note's text into blocks and back. A block is an ordinary line,
//   { type: "line", prefix, parts: [{ text, code, href, colour, bold, italic, file }] }
// where prefix is what makes it a heading, list item or checklist item ("## ", "  - ", "3. ", "- [x] ") or "",
// (href is there only for a link with a name, written [name](https://...), colour only for
// coloured words, written {red}words{/red}, bold and italic only for words written **bold** and _italic_,
// and file only for a photo or file, written {file:id}), or a box of code,
//   { type: "code", language, text }
// Code is written between `single` or ``double`` backticks, or between fences of three or more.

// Finds the boxes, and where a fence that is never closed starts (-1 if there is none).
function findFences(text) {
  const boxes = [];
  const runs = /`{3,}/g;
  for (let run; (run = runs.exec(text)); ) {
    const start = run.index;
    const size = run[0].length;
    const last = boxes[boxes.length - 1];
    const startsLine = start === 0 || text[start - 1] === "\n" || last?.end === start;
    let close;
    if (size === 3) {
      close = text.indexOf("```", start + 3);
    } else if (startsLine) {
      // A longer fence can hold shorter ones; it closes at a line of exactly its own length.
      const line = new RegExp("\\n`{" + size + "}(?=\\n|$)", "g");
      line.lastIndex = start + size;
      close = line.exec(text) ? line.lastIndex - size : -1;
    } else {
      continue; // just a row of backticks
    }
    if (close === -1) return { boxes, open: start };

    const content = text.slice(start + size, close);
    // A single word straight after the opening fence names the language.
    const opening = content.match(/^([\w+#.-]*[ \t]*)\n/);
    const code = content.slice(opening ? opening[0].length : 0).replace(/\n$/, "");
    boxes.push({ start, end: close + size, language: opening ? opening[1] : "", text: code });
    runs.lastIndex = close + size;
  }
  return { boxes, open: -1 };
}

const insideOpenFence = (text) => findFences(text).open !== -1;

const LINE_PREFIX = /^(?:#{1,3}| *(?:[-*](?: \[[ xX]\])?|\d{1,3}\.)) /;

const COLOURS = ["red", "orange", "green", "blue", "purple", "pink"];

const CODE_OR_LINK = /(`{1,2})(?!`)([^`]+)\1(?!`)|\[([^[\]`]+)\]\((https?:\/\/(?:[^\s()`]|\([^\s()`]*\))+)\)/gi;
// Coloured words hold no other colour, so what is written one way is always read one way.
const COLOURED = new RegExp(`\\{(${COLOURS.join("|")})\\}((?:(?!\\{/?(?:${COLOURS.join("|")})\\}).)+)\\{/\\1\\}`, "gi");
const FILE = /\{file:([a-z0-9]+)\}/gi;
// Bold words hold no **, and italic ones start and end away from letters, so snake_case stays as typed.
const BOLD = /\*\*(?=[^\s*])((?:(?!\*\*).)*?[^\s*])\*\*/g;
const ITALIC = /(?<!\w)_(?=[^\s_])(.*?[^\s_])_(?!\w)/g;
const MARKED_UP = new RegExp(`${CODE_OR_LINK.source}|${COLOURED.source.replace("\\1", "\\5")}|${FILE.source}|${BOLD.source}|${ITALIC.source}`, "gi");
const LOOKS = ["colour", "bold", "italic"];
const isPlain = (part) => !part.code && !part.href && !part.file && LOOKS.every((look) => !part[look]);

// The ids of the photos and files in a note's text.
const filesIn = (text) => [...new Set([...text.matchAll(FILE)].map((match) => match[1]))];
const fileTag = (id) => `{file:${id}}`;

const withoutTags = (text) => text.replace(COLOURED, "$2").replace(FILE, "").replace(BOLD, "$1").replace(ITALIC, "$1");

// Text that stays as typed, apart from the photos and files in it.
function plainParts(text) {
  const parts = [];
  let at = 0;
  for (const match of text.matchAll(FILE)) {
    if (match.index > at) parts.push({ text: text.slice(at, match.index), code: false });
    parts.push({ text: match[0], code: false, file: match[1] });
    at = match.index + match[0].length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), code: false });
  return parts;
}

// Web addresses written out in text, without the punctuation that follows them.
function urlsIn(text) {
  const urls = [];
  for (const match of text.matchAll(/\bhttps?:\/\/[^\s<>"`]+/gi)) {
    let url = match[0];
    const count = (letter) => url.split(letter).length;
    while (/[.,;:!?'\]}]$/.test(url) || (url.endsWith(")") && count(")") > count("("))) url = url.slice(0, -1);
    if (/:\/\/./.test(url)) urls.push({ at: match.index, url });
  }
  return urls;
}

// A link with a name, as a part of a line. Leaves out what could not be saved.
function namedLink(name, url) {
  const text = name.replace(/\[/g, "(").replace(/\]/g, ")").replace(/`/g, "'").replace(/\s+/g, " ").trim();
  const href = url.replace(/[()]/g, (c) => (c === "(" ? "%28" : "%29"));
  return text && text !== url ? { text, code: false, href } : { text: url, code: false };
}

function parseLine(text) {
  const parts = [];
  // Plain text next to plain text is one part.
  const add = (...more) => {
    for (const part of more) {
      const last = parts[parts.length - 1];
      if (last && isPlain(last) && isPlain(part)) last.text += part.text;
      else parts.push({ ...part });
    }
  };
  let at = 0;
  for (const match of text.matchAll(MARKED_UP)) {
    const [whole, , code, name, href, colour, words, file, bold, italic] = match;
    // Two links to one address with nothing between them would run together, so the second stays as typed.
    if (href && (!name.trim() || (match.index === at && parts[parts.length - 1]?.href === href))) continue;
    // Code, links and files among coloured, bold or italic words keep their own look.
    const [look, value, inner] = colour ? ["colour", colour.toLowerCase(), words] : bold ? ["bold", true, bold] : italic ? ["italic", true, italic] : [];
    let inside = look && parseLine(inner).map((part) => (part.code || part.href || part.file ? part : { ...part, [look]: value }));
    if (inside && !inside.some((part) => part[look])) {
      if (look === "colour") continue; // nothing here that can have a colour
      // Bold or italic around only code, links or files: those keep their look, and the marks show as typed.
      const mark = { text: look === "bold" ? "**" : "_", code: false };
      inside = [mark, ...parseLine(inner), mark];
    }
    if (inside?.[0].href && match.index === at && parts[parts.length - 1]?.href === inside[0].href) continue;
    if (match.index > at) add({ text: text.slice(at, match.index), code: false });
    if (file) add({ text: whole, code: false, file });
    else add(...(inside || [href ? { text: name, code: false, href } : { text: code, code: true }]));
    at = match.index + whole.length;
  }
  if (at < text.length) add({ text: text.slice(at), code: false });
  return parts;
}

function parseBody(text) {
  const { boxes, open } = findFences(text);
  const blocks = [];
  const addLines = (from, to) => {
    // Everything after a fence that is never closed stays as typed.
    const plainFrom = open === -1 ? text.length : open;
    let start = from;
    for (const line of text.slice(from, to).split("\n")) {
      const formatted = Math.max(0, Math.min(line.length, plainFrom - start));
      const prefix = line.slice(0, formatted).match(LINE_PREFIX)?.[0] || "";
      const parts = parseLine(line.slice(prefix.length, formatted));
      const rest = plainParts(line.slice(formatted));
      const last = parts[parts.length - 1];
      if (rest.length && !rest[0].file && last && isPlain(last)) last.text += rest.shift().text;
      parts.push(...rest);
      blocks.push({ type: "line", prefix, parts });
      start += line.length + 1;
    }
  };

  let at = 0;
  for (const box of boxes) {
    // A newline just before or after a fence belongs to the fence.
    if (box.start > at) addLines(at, text[box.start - 1] === "\n" ? box.start - 1 : box.start);
    blocks.push({ type: "code", language: box.language, text: box.text });
    at = box.end + (text[box.end] === "\n" ? 1 : 0);
  }
  const last = boxes[boxes.length - 1];
  if (!last || last.end < text.length) addLines(at, text.length);
  return blocks;
}

// Parts next to each other with the same look are written inside one pair of marks:
// colour outside, then bold, then italic, so **a _b_** rather than **a**_**b**_.
function writeParts(parts, looks = LOOKS) {
  if (!looks.length) {
    return parts.map(({ text, code, href }) => (href ? `[${text}](${href})` : code ? "`" + text + "`" : text)).join("");
  }
  const [look, ...inner] = looks;
  let written = "";
  for (let i = 0; i < parts.length; ) {
    const value = parts[i][look];
    let end = i;
    while (end < parts.length && (parts[end][look] || undefined) === (value || undefined)) end++;
    const run = writeParts(parts.slice(i, end), inner);
    if (!value) written += run;
    else if (look === "colour") written += `{${value}}${run}{/${value}}`;
    else written += look === "bold" ? `**${run}**` : `_${run}_`;
    i = end;
  }
  return written;
}

const withoutLooks = (part, looks = LOOKS) => ({ ...part, ...Object.fromEntries(looks.map((look) => [look, undefined])) });

// Looks that would be read back as something else, such as a colour starting between two backticks
// or italic in the middle of a word, are left out. The words always stay.
function writeLine(parts) {
  if (parts.every((part) => LOOKS.every((look) => !part[look]))) return writeParts(parts);
  const words = (list) => list.map((part) => part.text).join("");
  const shown = (list) => words(parseLine(writeParts(list)));
  if (shown(parts) === words(parts)) return writeParts(parts);
  // Marks around each part on its own, as one pair around several could end up inside a word.
  const each = parts.map((part) => writeParts([part])).join("");
  if (words(parseLine(each)) === words(parts)) return each;
  let kept = parts.map((part) => withoutLooks(part));
  const expected = shown(kept);
  if (shown(parts) === expected) return writeParts(parts);
  parts.forEach((part, i) => {
    for (const tried of [part, ...LOOKS.map((look) => withoutLooks(part, LOOKS.filter((other) => other !== look)))]) {
      const more = kept.map((other, j) => (j === i ? tried : other));
      if (LOOKS.some((look) => tried[look]) && shown(more) === expected) {
        kept = more;
        break;
      }
    }
  });
  return writeParts(kept);
}

function serializeBody(blocks) {
  return blocks.map((block) => {
    if (block.type === "line") return block.prefix + writeLine(block.parts);
    const longest = Math.max(2, ...(block.text.match(/`+/g) || []).map((run) => run.length));
    const fence = "`".repeat(longest + 1);
    return `${fence}${block.language}\n${block.text}\n${fence}`;
  }).join("\n");
}

// For titles and previews in the list.
const plainText = (text) =>
  withoutTags(text.replace(/`{3,}[\w+#.-]*\n|`+/g, "")).replace(CODE_OR_LINK, "$3").split("\n").map((line) => line.replace(LINE_PREFIX, "")).join("\n");
