"use strict";

// The note's text editor, built on ProseMirror. It knows nothing about notes or
// storage: it is given text, and reports the new text after each edit.

// What a line's prefix says about it as a list item, or null if it is not one.
// check is " " or "x" for a checklist item, else null.
function listItem(node) {
  const match = node.attrs.prefix?.match(/^( *)([-*]|(\d+)\.)(?: \[([ xX])\])? $/);
  return match && {
    indent: match[1].length, marker: match[2], number: match[3] === undefined ? null : Number(match[3]),
    check: match[4] === undefined ? null : match[4].trim() ? "x" : " ",
  };
}

// Stands for a photo or file where a line is read as text, so places in the two stay the same.
const FILE_CHAR = "\ufffc";

const schema = new PM.Schema({
  nodes: {
    doc: { content: "(line | code_block)+" },
    line: {
      content: "(text | file)*",
      whitespace: "pre",
      attrs: { prefix: { default: "" } }, // see code-text.js
      parseDOM: [{ tag: "p" }],
      toDOM(node) {
        const { prefix } = node.attrs;
        if (prefix.startsWith("#")) return ["h" + prefix.length, 0]; // "# " is h2, "## " h3, …
        const item = listItem(node);
        if (!item) return ["p", 0];
        const style = `--level: ${item.indent / 2}`;
        if (item.check) return ["p", { class: `item check${item.check === "x" ? " done" : ""}`, style }, 0]; // the box is a widget (see checkBoxes)
        return ["p", { class: "item", "data-marker": item.number === null ? "•" : item.marker, style }, 0];
      },
    },
    code_block: {
      content: "text*",
      marks: "",
      code: true,
      defining: true,
      attrs: { language: { default: "" } },
      parseDOM: [{ tag: "pre", preserveWhitespace: "full" }],
      toDOM: () => ["pre", ["code", 0]],
    },
    text: {},
    // A photo or file among the text. What it looks like is the app's business (see drawFile).
    file: {
      inline: true,
      draggable: true,
      attrs: { id: {} },
      leafText: () => FILE_CHAR,
      parseDOM: [{ tag: "span[data-file]", getAttrs: (dom) => ({ id: dom.dataset.file }) }],
      toDOM: ({ attrs: { id } }) => ["span", { class: "file", "data-file": id }],
    },
  },
  marks: {
    // A link with a name. Addresses written out are only coloured (see linksIn).
    link: {
      attrs: { href: {} },
      inclusive: false,
      excludes: "_",
      parseDOM: [{ tag: "span[data-href]", getAttrs: (dom) => ({ href: dom.dataset.href }) }],
      toDOM: ({ attrs: { href } }) => ["span", { class: "link", title: href, "data-href": href }, 0],
    },
    code: {
      excludes: "_",
      parseDOM: [{ tag: "code" }],
      toDOM: () => ["code", { class: "code-inline", spellcheck: "false" }, 0],
    },
    bold: {
      parseDOM: [{ tag: "strong" }, { tag: "b" }],
      toDOM: () => ["strong", 0],
    },
    italic: {
      parseDOM: [{ tag: "em" }, { tag: "i" }],
      toDOM: () => ["em", 0],
    },
    colour: {
      attrs: { name: {} },
      parseDOM: [{ tag: "span[data-colour]", getAttrs: (dom) => COLOURS.includes(dom.dataset.colour) && { name: dom.dataset.colour } }],
      toDOM: ({ attrs: { name } }) => ["span", { class: `colour-${name}`, "data-colour": name }, 0],
    },
  },
});

const isCode = (node) => Boolean(node) && node.marks.some((mark) => mark.type.name === "code");
const hrefOf = (node) => node.marks.find((mark) => mark.type.name === "link")?.attrs.href;
const colourOf = (node) => node.marks.find((mark) => mark.type.name === "colour")?.attrs.name;
const hasMark = (node, name) => node.marks.some((mark) => mark.type.name === name);

/* ---------- Between blocks (see code-text.js) and the editor's nodes ---------- */

function toInline({ text, code, href, colour, bold, italic, file }) {
  if (file) return schema.node("file", { id: file });
  if (code) return schema.text(text, [schema.mark("code")]);
  if (href) return schema.text(text, [schema.mark("link", { href })]);
  const marks = [colour && schema.mark("colour", { name: colour }), bold && schema.mark("bold"), italic && schema.mark("italic")];
  return schema.text(text, marks.filter(Boolean).reduce((set, mark) => mark.addToSet(set), []));
}

function toNode(block) {
  if (block.type === "code") {
    return schema.node("code_block", { language: block.language }, block.text ? [schema.text(block.text)] : []);
  }
  return schema.node("line", { prefix: block.prefix }, block.parts.map(toInline));
}

function toBlock(node) {
  if (node.type.name === "code_block") return { type: "code", language: node.attrs.language, text: node.textContent };
  const parts = [];
  node.forEach((child) => {
    const { id } = child.attrs;
    parts.push(child.isText
      ? { text: child.text, code: isCode(child), href: hrefOf(child), colour: colourOf(child), bold: hasMark(child, "bold"), italic: hasMark(child, "italic") }
      : { text: fileTag(id), code: false, file: id });
  });
  return { type: "line", prefix: node.attrs.prefix, parts };
}

const textOf = (nodes) => serializeBody(nodes.map(toBlock));

const childrenOf = (doc) => {
  const nodes = [];
  doc.forEach((node) => nodes.push(node));
  return nodes;
};

function toDoc(text) {
  const nodes = parseBody(text).map(toNode);
  // There is always a line to type on after a box.
  if (nodes[nodes.length - 1].type.name === "code_block") nodes.push(schema.node("line"));
  return schema.node("doc", null, nodes);
}

/* ---------- Turning finished backticks into code ---------- */

// Reads each stretch of lines between boxes again, as far as the position upTo,
// and replaces the part that now reads differently.
function formatFinished(view, upTo = view.state.doc.content.size) {
  const stretches = [];
  let stretch = null;
  view.state.doc.forEach((node, offset) => {
    if (node.type.name !== "line") stretch = null;
    else if (offset + node.nodeSize <= upTo) {
      if (!stretch) stretches.push((stretch = { from: offset, nodes: [] }));
      stretch.nodes.push(node);
    }
  });

  const tr = view.state.tr;
  for (const { from, nodes } of stretches.reverse()) {
    const fresh = parseBody(textOf(nodes)).map(toNode);
    let start = 0;
    while (start < nodes.length && start < fresh.length && nodes[start].eq(fresh[start])) start++;
    let end = 0;
    while (end < nodes.length - start && end < fresh.length - start
      && nodes[nodes.length - 1 - end].eq(fresh[fresh.length - 1 - end])) end++;
    if (start === nodes.length && start === fresh.length) continue;
    const size = (list) => list.reduce((sum, node) => sum + node.nodeSize, 0);
    const at = from + size(nodes.slice(0, start));
    tr.replaceWith(at, at + size(nodes.slice(start, nodes.length - end)), fresh.slice(start, fresh.length - end));
  }
  if (!tr.docChanged) return;
  // Its own step in the history: one Undo brings the backticks back, and
  // undoing what is typed next leaves the code alone.
  view.dispatch(PM.closeHistory(tr));
  view.dispatch(PM.closeHistory(view.state.tr));
}

/* ---------- Editing code in place ---------- */

// Whether what is typed at the cursor joins single-line code.
const typingInCode = (state) => isCode({ marks: state.storedMarks || state.selection.$from.marks() });

// At either end of single-line code, an arrow key first steps out of it without moving.
const stepOut = (side) => (state, dispatch) => {
  const { $from, empty } = state.selection;
  if (!empty || !typingInCode(state)) return false;
  const atEdge = side === "right" ? !isCode($from.nodeAfter) : !$from.parentOffset;
  if (!atEdge) return false;
  dispatch(state.tr.setStoredMarks([]));
  return true;
};

function removeInlineCode(state, dispatch) {
  let { $from, from, to, empty } = state.selection;
  if (empty) {
    if (!isCode($from.nodeBefore) && !isCode($from.nodeAfter)) return false;
    if (isCode($from.nodeBefore)) from -= $from.nodeBefore.nodeSize;
    if (isCode($from.nodeAfter)) to += $from.nodeAfter.nodeSize;
  }
  const tr = state.tr.removeMark(from, to, schema.marks.code);
  if (!tr.docChanged) return false;
  dispatch(tr.setStoredMarks([]));
  return true;
}

// Single-line code cannot hold a backtick, nor a link's name a backtick or bracket: they could not be saved.
function leaveOutUnsavable(view, from, to, text) {
  const inLink = hrefOf({ marks: view.state.selection.$from.marks() });
  if (!inLink && !typingInCode(view.state)) return false;
  const rest = text.replace(inLink ? /[`[\]]/g : /`/g, "");
  if (rest === text) return false;
  if (rest) view.dispatch(view.state.tr.insertText(rest, from, to));
  return true;
}

function lineAboveFirstBox(state, dispatch) {
  const { $from, empty } = state.selection;
  if (!empty || !$from.parent.type.spec.code || $from.index(0)) return false;
  if ($from.parent.textBetween(0, $from.parentOffset).includes("\n")) return false;
  const tr = state.tr.insert(0, schema.node("line"));
  dispatch(tr.setSelection(PM.TextSelection.create(tr.doc, 1)).scrollIntoView());
  return true;
}

function unformatBox(state, dispatch) {
  const { $from, empty } = state.selection;
  if (!empty || $from.parentOffset || !$from.parent.type.spec.code) return false;
  const start = $from.before(1);
  const lines = $from.parent.textContent.split("\n").map((text) => schema.node("line", null, text ? [schema.text(text)] : []));
  const tr = state.tr.replaceWith(start, $from.after(1), lines);
  dispatch(tr.setSelection(PM.TextSelection.create(tr.doc, start + 1)).scrollIntoView());
  return true;
}

// The lines above the cursor's, as far up as the nearest box.
function linesAbove($pos) {
  let above = [];
  for (let i = 0; i < $pos.index(0); i++) {
    const node = $pos.doc.child(i);
    above = node.type.name === "line" ? [...above, node] : [];
  }
  return above;
}

/* ---------- Coloured text ---------- */

const marksAtCursor = (state) => state.storedMarks || state.selection.$from.marks();

// Whether what is at this position comes after a fence that is not closed, where everything stays as typed.
const afterOpenFence = ($pos) =>
  insideOpenFence(textOf([...linesAbove($pos), ...($pos.parent.type.name === "line" ? [$pos.parent.cut(0, $pos.parentOffset)] : [])]));

// Whether text put at the start of the selection can have a colour.
function takesColour(state) {
  const { $from } = state.selection;
  const at = { marks: marksAtCursor(state) };
  return !$from.parent.type.spec.code && !isCode(at) && !hrefOf(at) && !afterOpenFence($from);
}

// The selected pieces of text that can have a colour.
function colourable({ doc, selection: { from, to } }) {
  const pieces = [];
  doc.nodesBetween(from, to, (node) => {
    if (node.isText && !isCode(node) && !hrefOf(node)) pieces.push(node);
    return node.type.name !== "code_block";
  });
  return pieces;
}

// The colour of the selected text, or of what is typed next. Null if it has none, or several.
function currentColour(state) {
  const pieces = state.selection.empty ? [{ marks: marksAtCursor(state) }] : colourable(state);
  const colours = new Set(pieces.map(colourOf));
  return (colours.size === 1 && [...colours][0]) || null;
}

// Gives the selected text, or what is typed next, a look: a mark of this type, or none if mark is null.
// Returns false if there is nothing here that can have it.
function setLook(view, type, mark) {
  const { state } = view;
  const { from, to, empty, $to } = state.selection;
  if (empty) {
    if (!takesColour(state)) return false;
    const others = marksAtCursor(state).filter((other) => other.type !== type);
    view.dispatch(state.tr.setStoredMarks(mark ? mark.addToSet(others) : others));
    return true;
  }
  if (!colourable(state).length || (mark && afterOpenFence($to))) return false;
  const tr = PM.closeHistory(state.tr).removeMark(from, to, type);
  if (mark) {
    tr.addMark(from, to, mark);
    tr.doc.nodesBetween(from, to, (node, pos) => {
      if (node.type.name === "file") tr.removeNodeMark(pos, mark);
    });
  }
  view.dispatch(tr);
  view.dispatch(PM.closeHistory(view.state.tr));
  return true;
}

// Colours the selected text, or what is typed next. Null takes colours away.
const setColour = (view, name) => setLook(view, schema.marks.colour, name && schema.mark("colour", { name }));

// Makes text bold or italic, or plain again if all of it already is.
function toggleLook(view, name) {
  const { state } = view;
  const has = state.selection.empty ? hasMark({ marks: marksAtCursor(state) }, name) : colourable(state).every((node) => hasMark(node, name));
  return setLook(view, schema.marks[name], has ? null : schema.mark(name));
}

/* ---------- Headings and lists ---------- */

const setPrefix = (tr, pos, prefix) => tr.setNodeMarkup(pos, null, { prefix });

const itemPrefix = (indent, marker, check = null) => " ".repeat(indent) + marker + (check === null ? "" : ` [${check || " "}]`) + " ";

// Ticks or unticks the checklist items in the selection: all of them if any is not ticked.
function toggleChecks(state, dispatch) {
  const { from, to } = state.selection;
  const lines = [];
  state.doc.forEach((node, offset) => {
    const item = offset <= to && offset + node.nodeSize >= from && listItem(node);
    if (item?.check) lines.push([offset, item]);
  });
  if (!lines.length) return false;
  const tick = lines.some(([, item]) => item.check !== "x") ? "x" : " ";
  const tr = state.tr;
  for (const [pos, { indent, marker }] of lines) setPrefix(tr, pos, itemPrefix(indent, marker, tick));
  dispatch(tr);
  return true;
}

// A box to tick at the start of each checklist item.
const checkBoxes = new PM.Plugin({
  props: {
    decorations(state) {
      const boxes = [];
      state.doc.forEach((node, offset) => {
        const check = listItem(node)?.check;
        if (!check) return;
        boxes.push(PM.Decoration.widget(offset + 1, (view, getPos) => {
          const box = document.createElement("button");
          box.type = "button";
          box.className = "check-box";
          box.setAttribute("role", "checkbox");
          box.setAttribute("aria-checked", String(check === "x"));
          box.setAttribute("aria-label", "Done");
          box.disabled = !view.editable;
          box.onmousedown = (event) => event.preventDefault(); // keeps the cursor where it is
          box.onclick = () => {
            const at = getPos() - 1;
            const item = listItem(view.state.doc.nodeAt(at));
            if (item?.check) view.dispatch(setPrefix(view.state.tr, at, itemPrefix(item.indent, item.marker, item.check === "x" ? " " : "x")));
          };
          return box;
        }, { side: -1, key: `check ${check}`, ignoreSelection: true, stopEvent: () => true }));
      });
      return PM.DecorationSet.create(state.doc, boxes);
    },
  },
});

// Typing the space after #, - or 1. at the start of a line turns it into a heading or list item,
// and after [ ] into a checklist item.
function prefixOnSpace(view, from, to, text) {
  const { $from, empty } = view.state.selection;
  const line = $from.parent;
  if (text !== " " || !empty || from !== $from.pos || line.type.name !== "line") return false;
  const typed = line.textBetween(0, $from.parentOffset) + " ";
  const item = listItem(line);
  const box = typed.match(/^\[([ xX]?)\] $/);
  const ticked = box && (box[1].trim() ? "x" : " ");
  let prefix = typed;
  if (box && !line.attrs.prefix) prefix = itemPrefix(0, "-", ticked);
  else if (box && item && item.number === null && !item.check) prefix = itemPrefix(item.indent, item.marker, ticked);
  else if (line.attrs.prefix || typed.match(LINE_PREFIX)?.[0] !== typed) return false;
  if (isCode(line.firstChild) || hrefOf(line.firstChild)) return false;
  // In code that is still being written, # and - belong to the code.
  if (insideOpenFence(textOf(linesAbove($from)))) return false;

  const marks = marksAtCursor(view.state);
  view.dispatch(view.state.tr.insertText(" ", from, to));
  const start = $from.before(1);
  const tr = view.state.tr.delete(start + 1, start + 1 + typed.length);
  view.dispatch(PM.closeHistory(setPrefix(tr, start, prefix)).setStoredMarks(marks).scrollIntoView()); // Undo brings the typed characters back
  return true;
}

// The photo or file that is selected on its own, if any.
const selectedFile = ({ selection: { node } }) => (node?.type.name === "file" ? node.attrs.id : null);

// Where each copy of a photo or file is.
function placesOf(doc, id) {
  const places = [];
  doc.descendants((node, pos) => {
    if (node.type.name === "file" && node.attrs.id === id) places.push(pos);
  });
  return places;
}

function enterInLine(state, dispatch, view) {
  const tr = state.tr.deleteSelection();
  const { $from } = tr.selection;
  const line = $from.parent;
  if (line.type.name !== "line") return false;
  const start = $from.before(1);
  const item = listItem(line);

  if (item && !line.content.size) {
    dispatch(setPrefix(tr, start, "").scrollIntoView());
    return true;
  }
  const { prefix } = line.attrs;
  if (item) {
    const next = item.number === null ? itemPrefix(item.indent, item.marker, item.check && " ") : itemPrefix(item.indent, `${item.number + 1}.`);
    tr.split($from.pos, 1, [{ type: line.type, attrs: { prefix: next } }]);
  } else if (prefix && line.content.size && !$from.parentOffset) {
    tr.split($from.pos, 1); // the heading moves down whole
    setPrefix(tr, start, "");
  } else {
    tr.split($from.pos, 1, [{ type: line.type }]);
  }
  dispatch(tr.scrollIntoView());
  formatFinished(view, view.state.selection.$from.before(1));
  return true;
}

function backspaceAtLineStart(state, dispatch) {
  const { $from, empty } = state.selection;
  if (!empty || $from.parentOffset || !$from.parent.attrs.prefix) return false;
  dispatch(setPrefix(state.tr, $from.before(1), "").scrollIntoView());
  return true;
}

// Moves the selected list items in (1) or out (-1).
const indentItems = (direction) => (state, dispatch) => {
  const { $from, $to } = state.selection;
  if (!listItem($from.parent)) return false;
  const tr = state.tr;
  for (let i = $from.index(0); i <= $to.index(0); i++) {
    const item = listItem(tr.doc.child(i));
    if (!item) continue;
    const above = i ? listItem(tr.doc.child(i - 1)) : null;
    const indent = item.indent + 2 * direction;
    if (indent < 0 || (direction > 0 && (!above || indent > above.indent + 2))) continue;
    const marker = item.number !== null && direction > 0 ? "1." : item.marker;
    setPrefix(tr, $from.posAtIndex(i, 0), itemPrefix(indent, marker, item.check));
  }
  if (tr.docChanged) dispatch(tr.scrollIntoView());
  return tr.docChanged || direction > 0; // Shift+Tab on an outermost item leaves the text
};

// Keeps the numbers of the list being edited in order. Other lists stay as they are.
const keepNumbersInOrder = new PM.Plugin({
  appendTransaction(transactions, old, state) {
    if (!transactions.some((tr) => tr.docChanged) || transactions.some((tr) => tr.getMeta("history$"))) return null;
    const from = old.doc.content.findDiffStart(state.doc.content);
    if (from === null) return null;
    const to = Math.max(from, old.doc.content.findDiffEnd(state.doc.content).b);
    const lines = childrenOf(state.doc);
    const items = lines.map(listItem);
    const first = state.doc.resolve(from).index(0);
    let last = Math.min(state.doc.resolve(to).index(0), lines.length - 1);
    if (items[last]) last++; // what follows an added or joined item

    const numbers = new Map(); // line -> its new number
    for (let i = first; i <= last; i++) {
      const item = items[i];
      if (!item || item.number === null || numbers.has(i)) continue;
      const belongs = (other) => other && (other.indent > item.indent || (other.indent === item.indent && other.number !== null));
      let top = i;
      for (let j = i - 1; j >= 0 && belongs(items[j]); j--) if (items[j].indent === item.indent) top = j;
      let number = items[top].number;
      // When the list's first item was deleted, the next one takes over its number.
      const was = old.doc.childCount > lines.length && listItem(old.doc.child(top));
      if (was && was.indent === item.indent && was.number !== null) number = was.number;
      for (let j = top; j < lines.length && belongs(items[j]); j++) {
        if (items[j].indent === item.indent) numbers.set(j, number++);
      }
    }

    const tr = state.tr;
    state.doc.forEach((node, offset, i) => {
      if (numbers.has(i) && numbers.get(i) !== items[i].number) setPrefix(tr, offset, itemPrefix(items[i].indent, `${numbers.get(i)}.`, items[i].check));
    });
    return tr.docChanged ? tr : null;
  },
});

/* ---------- Copy and paste ---------- */

// Copied text is what would be saved, except that a selection inside one piece
// of code, or inside one line, is only what is selected. Colours are left out,
// as other programs would show how they are written, and photos and files are only their names.
// Both are kept in lastCopy for pasting here.
let lastCopy = { plain: "", full: "" };

// nameOf(id) gives a file's name. Without it, colours and files are kept.
function copiedText(slice, view, nameOf = null) {
  // A photo or file selected on its own comes without its line.
  const nodes = slice.content.firstChild?.isInline ? [schema.node("line", null, slice.content)] : childrenOf(slice.content);
  if (nodes.length === 1) {
    const [node] = nodes;
    const allCode = node.type.name === "code_block" ? slice.openStart > 0 : node.childCount === 1 && isCode(node.firstChild);
    if (allCode && slice.openStart) return node.textContent;
  }
  const blocks = nodes.map(toBlock);
  if (nameOf) {
    for (const part of blocks.flatMap(({ parts = [] }) => parts)) {
      LOOKS.forEach((look) => delete part[look]);
      if (part.file) part.text = nameOf(part.file);
    }
  }
  const startsInside = slice.openStart && (nodes.length === 1 || view.state.selection.$from.parentOffset > 0);
  if (startsInside && blocks[0].type === "line") blocks[0].prefix = "";
  return serializeBody(blocks);
}

function copySelection(view, event, nameOf) {
  if (view.state.selection.empty) return false;
  event.preventDefault();
  const slice = view.state.selection.content();
  lastCopy = { plain: copiedText(slice, view, nameOf), full: copiedText(slice, view) };
  event.clipboardData.setData("text/plain", lastCopy.plain);
  if (event.type === "cut" && view.editable) view.dispatch(view.state.tr.deleteSelection().scrollIntoView());
  return true;
}

// Puts text at the selection as if it had been typed into the note's saved text,
// then shows any finished code, headings and lists in it.
function insertPlain(view, given) {
  const text = given.replace(/\r\n?/g, "\n");
  if (!text) return;
  const inCode = typingInCode(view.state);
  const tr = PM.closeHistory(view.state.tr);
  if (!view.state.selection.empty) tr.deleteSelection();
  const { $from } = tr.selection;
  const line = $from.parent;

  if (line.type.name === "code_block") tr.insertText(text);
  else if (inCode) tr.replaceSelectionWith(schema.text(text.replace(/`/g, "").replace(/\n/g, " "), [schema.mark("code")]), false);
  else {
    const before = textOf([line.cut(0, $from.parentOffset)]);
    const rest = line.cut($from.parentOffset);
    const after = textOf([line.type.create(null, rest.content)]);
    const whole = before + text + after;
    const unfinished = insideOpenFence(textOf([...linesAbove($from), line.cut(0, $from.parentOffset)]));
    const blocks = unfinished
      ? whole.split("\n").map((plain) => ({ type: "line", prefix: "", parts: plainParts(plain) }))
      : parseBody(whole);
    const nodes = blocks.map(toNode);
    const start = $from.before(1);
    const end = start + nodes.reduce((sum, node) => sum + node.nodeSize, 0);
    tr.replaceWith(start, $from.after(1), nodes);
    if (nodes[nodes.length - 1].type.name === "line") {
      tr.setSelection(PM.TextSelection.create(tr.doc, Math.max(start + 1, end - 1 - rest.content.size)));
    } else {
      // After a box: the next line, which is added if the box is last.
      if (end === tr.doc.content.size) tr.insert(end, schema.node("line"));
      tr.setSelection(PM.Selection.near(tr.doc.resolve(end), 1));
    }
  }
  view.dispatch(tr.scrollIntoView());
  view.dispatch(PM.closeHistory(view.state.tr));
}

// Puts photos and files in place of what is between two positions: [{ id, large }].
// A large one gets a line of its own, except in a list, where it stays in its item.
function putFiles(view, from, to, files) {
  const tr = PM.closeHistory(view.state.tr);
  tr.setSelection(PM.TextSelection.between(tr.doc.resolve(from), tr.doc.resolve(to)));
  if (!tr.selection.empty) tr.deleteSelection();
  const cursorTo = (pos) => tr.setSelection(PM.TextSelection.create(tr.doc, pos));
  if (tr.selection.$from.parent.type.name === "code_block") {
    const after = tr.selection.$from.after(1);
    tr.insert(after, schema.node("line"));
    cursorTo(after + 1);
  }
  for (const { id, large } of files) {
    const node = schema.node("file", { id });
    const { $from } = tr.selection;
    const line = $from.parent;
    if (!large || listItem(line)) {
      const pos = $from.pos;
      tr.insert(pos, node);
      cursorTo(pos + 1);
      continue;
    }
    const before = line.cut(0, $from.parentOffset);
    const after = line.cut($from.parentOffset).content;
    const lines = [schema.node("line", null, [node]), schema.node("line", { prefix: before.content.size || !after.size ? "" : line.attrs.prefix }, after)];
    if (before.content.size) lines.unshift(before);
    const start = $from.before(1);
    tr.replaceWith(start, $from.after(1), lines);
    cursorTo(start + lines.slice(0, -1).reduce((sum, { nodeSize }) => sum + nodeSize, 0) + 1);
  }
  view.dispatch(tr.scrollIntoView());
  view.dispatch(PM.closeHistory(view.state.tr));
}

function dropText(view, event, moved) {
  const text = event.dataTransfer?.getData("text/plain");
  const at = view.posAtCoords({ left: event.clientX, top: event.clientY });
  // A photo or file dragged with Ctrl held is copied by ProseMirror; its text is only its name.
  if (moved || !text || !at || (view.dragging && selectedFile(view.state))) return false;
  event.preventDefault();
  view.dispatch(view.state.tr.setSelection(PM.Selection.near(view.state.doc.resolve(at.pos))));
  insertPlain(view, text);
  return true;
}

// Runs copyText and shows the outcome on the button for two seconds.
async function copyFrom(button, text, copyText, show) {
  show((await copyText(text)) ? "Copied" : "Could not copy");
  clearTimeout(button.timer);
  button.timer = setTimeout(() => show(null), 2000);
}

const ICON = (path) =>
  `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
const COPY_ICON = ICON('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/>');
const DONE_ICON = ICON('<path d="M5 12.5l4.5 4.5L19 7.5"/>');

// The copy button of code, in a line or in a box: an icon that turns into a tick once copied.
function copyButton(className) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.show = (result) => {
    button.innerHTML = result === "Copied" ? DONE_ICON : COPY_ICON;
    button.title = result || "Copy code";
    button.setAttribute("aria-label", button.title);
    button.classList.toggle("copied", result === "Copied");
  };
  button.show(null);
  button.onmousedown = (event) => event.preventDefault(); // keeps the cursor where it is
  return button;
}

function copySpot(copyText, active) {
  return (view, getPos) => {
    const spot = document.createElement("span");
    spot.className = active ? "copy-spot active" : "copy-spot";
    const button = copyButton("copy-button copy-inline");
    button.onclick = () => copyFrom(button, view.state.doc.resolve(getPos()).nodeBefore.text, copyText, button.show);
    spot.append(button);
    return spot;
  };
}

// A copy button after each piece of single-line code.
const copyButtons = (copyText) => new PM.Plugin({
  props: {
    decorations(state) {
      const spots = [];
      const { from, to } = state.selection;
      state.doc.descendants((node, pos) => {
        if (!isCode(node)) return node.type.name !== "code_block";
        const end = pos + node.nodeSize;
        const active = from >= pos && to <= end;
        spots.push(PM.Decoration.widget(end, copySpot(copyText, active), {
          side: 1, marks: [], key: active ? "copy active" : "copy", ignoreSelection: true, stopEvent: () => true,
        }));
        return false;
      });
      return PM.DecorationSet.create(state.doc, spots);
    },
  },
});

/* ---------- Colours in code ---------- */

const piecesOf = new WeakMap(); // box -> its coloured pieces; a box that changes is a new node

const colourCode = new PM.Plugin({
  props: {
    decorations(state) {
      const found = [];
      state.doc.forEach((node, offset) => {
        if (node.type.name !== "code_block") return;
        let pieces = piecesOf.get(node);
        if (!pieces) piecesOf.set(node, pieces = highlightCode(node.attrs.language, node.textContent));
        for (const { kind, from, to } of pieces) found.push(PM.Decoration.inline(offset + 1 + from, offset + 1 + to, { class: `tok-${kind}` }));
      });
      return PM.DecorationSet.create(state.doc, found);
    },
  },
});

/* ---------- Links ---------- */

// Every link in the note, named or written out: where it is, its address, and its name if it has one.
function linksIn(doc) {
  const links = [];
  doc.descendants((node, pos) => {
    if (!node.isText) return node.type.name !== "code_block";
    const href = hrefOf(node);
    if (href) links.push({ from: pos, to: pos + node.nodeSize, href, name: node.text });
    else if (!isCode(node)) {
      for (const { at, url } of urlsIn(node.text)) links.push({ from: pos + at, to: pos + at + url.length, href: url, name: "" });
    }
    return false;
  });
  return links;
}

const colourLinks = new PM.Plugin({
  props: {
    decorations: (state) => PM.DecorationSet.create(state.doc, linksIn(state.doc).filter((link) => !link.name)
      .map(({ from, to, href }) => PM.Decoration.inline(from, to, { class: "link", title: href }))),
  },
});

// Puts a link, named or not, in place of what is there. One Undo takes it back.
function putLink(view, from, to, name, href) {
  const tr = PM.closeHistory(view.state.tr).replaceWith(from, to, toInline(namedLink(name, href)));
  view.dispatch(tr.setSelection(PM.TextSelection.create(tr.doc, tr.mapping.map(to))));
  view.dispatch(PM.closeHistory(view.state.tr));
}

// The small box under a link, for naming and opening it.
function createLinkBox(mount, getView) {
  const box = document.createElement("div");
  box.className = "link-box";
  box.hidden = true;
  box.innerHTML = `<form><input type="text" placeholder="Name this link" aria-label="Link name" autocomplete="off"><button type="submit">Save</button></form>
    <a target="_blank" rel="noopener noreferrer">Open</a>`;
  const [form, input, open] = ["form", "input", "a"].map((tag) => box.querySelector(tag));
  mount.after(box);
  let link = null;

  const place = () => {
    const at = getView().coordsAtPos(link.from, 1);
    const below = at.bottom + 4;
    const top = below + box.offsetHeight <= innerHeight - 8 ? below : at.top - 4 - box.offsetHeight;
    box.style.top = `${Math.max(8, top)}px`;
    box.style.left = `${Math.max(8, Math.min(at.left, innerWidth - 8 - box.offsetWidth))}px`;
  };
  const close = () => {
    link = null;
    box.hidden = true;
  };
  const save = () => {
    if (!link) return;
    const { from, to, href, name } = link;
    const given = input.value.trim();
    close();
    if (given !== name && !form.hidden) putLink(getView(), from, to, given, href);
  };

  form.onsubmit = (event) => {
    event.preventDefault();
    save();
    getView().focus();
  };
  box.onkeydown = (event) => {
    if (event.key !== "Escape") return;
    close();
    getView().focus();
  };
  // Clicking elsewhere keeps a name that was typed. Still the focused element means only the window lost focus.
  box.addEventListener("focusout", (event) => {
    if (!box.contains(event.relatedTarget) && !box.contains(document.activeElement)) save();
  });
  document.addEventListener("pointerdown", (event) => {
    if (link && !box.contains(event.target) && !box.contains(document.activeElement)) close();
  });
  // A phone's keyboard scrolls and resizes the page while a name is being typed.
  const moved = () => {
    if (!link) return;
    if (box.contains(document.activeElement)) place();
    else close();
  };
  document.addEventListener("scroll", moved, true);
  addEventListener("resize", moved);

  return {
    close,
    show(next) {
      const view = getView();
      link = next;
      input.value = next.name;
      open.href = next.href;
      // After a fence that is not closed yet, everything stays as typed.
      form.hidden = !view.editable || insideOpenFence(textOf(linesAbove(view.state.doc.resolve(next.from))));
      box.hidden = false;
      place();
    },
    focus() {
      if (!link || form.hidden) return false;
      input.select();
      input.focus();
      return true;
    },
    // Keeps up with changes made elsewhere in the note, and closes once the cursor moves on.
    follow(tr) {
      if (!link) return;
      const from = tr.mapping.map(link.from, 1);
      const to = tr.mapping.map(link.to, -1);
      const changed = tr.docChanged && getView().hasFocus();
      if (changed || to - from !== link.to - link.from || tr.selection.from < from || tr.selection.to > to) close();
      else link = { ...link, from, to };
    },
  };
}

function pasteText(view, given, linkBox) {
  const url = given.trim();
  const { selection, doc } = view.state;
  const { $from, $to, from, to } = selection;
  if (!/^https?:\/\/[^\s<>"`]+$/i.test(url) || $from.parent.type.name !== "line" || typingInCode(view.state)) {
    insertPlain(view, given);
    return;
  }
  // Pasted over words, the words become its name.
  const words = doc.textBetween(from, to);
  if (words.trim() && !words.includes(FILE_CHAR) && $from.sameParent($to) && !urlsIn(words).length && !doc.rangeHasMark(from, to, schema.marks.code)
    && !insideOpenFence(textOf(linesAbove($from)))) {
    putLink(view, from, to, words, url);
    return;
  }
  insertPlain(view, url);
  const end = view.state.selection.from;
  if (view.state.doc.textBetween(end - url.length, end) === url) linkBox.show({ from: end - url.length, to: end, href: url, name: "" });
}

/* ---------- Plugins ---------- */

const lineAfterBox = new PM.Plugin({
  appendTransaction: (_, __, state) =>
    state.doc.lastChild.type.name === "code_block" ? state.tr.insert(state.doc.content.size, schema.node("line")) : null,
});

const showPlaceholder = (placeholder) => new PM.Plugin({
  props: {
    decorations(state) {
      const first = state.doc.firstChild;
      if (state.doc.childCount > 1 || first.type.name !== "line" || first.content.size || first.attrs.prefix) return null;
      return PM.DecorationSet.create(state.doc, [
        PM.Decoration.node(0, first.nodeSize, { class: "empty", "data-placeholder": placeholder }),
      ]);
    },
  },
});

/* ---------- A box of code ---------- */

// The menu that names a box's language. A name it does not know is kept, as its own choice.
function languageMenu(language) {
  const menu = document.createElement("select");
  menu.className = "code-language";
  menu.title = "Language";
  menu.setAttribute("aria-label", "Language");
  menu.append(new Option("Auto", ""), ...CODE_LANGUAGES.map(([value, name]) => new Option(name, value)));
  menu.show = (name) => {
    [...menu.options].filter((option) => option.dataset.other).forEach((option) => option.remove());
    const known = languageOf(name);
    if (name.trim() && !known) {
      const other = new Option(name, name);
      other.dataset.other = "1"; // dataset can only be added to, not replaced
      menu.append(other);
    }
    menu.value = known || name.trim();
  };
  menu.show(language);
  return menu;
}

function boxView(node, view, getPos, copyText) {
  const dom = document.createElement("div");
  dom.className = "code-block";
  const copy = copyButton("copy-button copy-code");
  copy.contentEditable = "false";
  copy.onclick = () => copyFrom(copy, node.textContent, copyText, copy.show);
  const menu = languageMenu(node.attrs.language);
  menu.contentEditable = "false";
  menu.disabled = !view.editable;
  menu.onchange = () => {
    const at = getPos();
    if (at !== undefined) view.dispatch(view.state.tr.setNodeMarkup(at, null, { ...node.attrs, language: menu.value }));
  };
  const tools = document.createElement("div");
  tools.className = "code-tools";
  tools.contentEditable = "false";
  tools.append(menu, copy);
  const pre = document.createElement("pre");
  const contentDOM = document.createElement("code");
  contentDOM.spellcheck = false;
  pre.append(contentDOM);
  dom.append(tools, pre);
  return {
    dom,
    contentDOM,
    update(next) {
      if (next.type !== node.type) return false;
      if (next.attrs.language !== node.attrs.language) menu.show(next.attrs.language);
      node = next;
      menu.disabled = !view.editable;
      return true;
    },
    stopEvent: (event) => tools.contains(event.target),
    ignoreMutation: (mutation) => tools.contains(mutation.target),
  };
}

/* ---------- A photo or file ---------- */

function fileView(node, drawFile) {
  const dom = document.createElement("span");
  dom.className = "file";
  const clean = drawFile(node.attrs.id, dom);
  return { dom, destroy: clean, ignoreMutation: () => true };
}

/* ---------- The editor ---------- */

function foundIn(doc, pattern) {
  const found = [];
  doc.descendants((node, at) => {
    if (!node.isText) return;
    for (const match of node.text.matchAll(pattern)) {
      found.push(PM.Decoration.inline(at + match.index, at + match.index + match[0].length, { class: "found" }));
    }
  });
  return PM.DecorationSet.create(doc, found);
}

// drawFile(id, dom) fills in a photo or file and returns what to run when it is taken off the page.
// openFile(id, nth) is called when one is clicked; nth tells copies of it in the same note apart.
function createEditor(mount, { placeholder, onChange, onPaste, copyText, drawFile, openFile, fileName }) {
  let shownId = null;
  let readOnly = false;
  let current = ""; // exactly as given or last reported
  let highlighted = "null";
  let visited = false; // whether the cursor has been put in this note
  const spots = new Set(); // where files being saved will go, kept up with changes
  const linkBox = createLinkBox(mount, () => view);

  const plugins = [
    PM.keymap({
      Enter(state, dispatch, editor) {
        const file = selectedFile(state);
        if (!file) return enterInLine(state, dispatch, editor);
        openFile(file, placesOf(state.doc, file).indexOf(state.selection.from));
        return true;
      },
      Backspace: (state, dispatch) => unformatBox(state, dispatch) || backspaceAtLineStart(state, dispatch),
      ArrowUp: lineAboveFirstBox,
      ArrowLeft: stepOut("left"),
      ArrowRight: stepOut("right"),
      "Mod-e": removeInlineCode,
      // Taken even where they do nothing, as browsers use them for other things.
      "Mod-b": (_, __, editor) => toggleLook(editor, "bold") || true,
      "Mod-i": (_, __, editor) => toggleLook(editor, "italic") || true,
      "Mod-Enter": toggleChecks,
      Tab: (state, dispatch) => linkBox.focus() || indentItems(1)(state, dispatch),
      Escape: () => {
        linkBox.close();
        return false;
      },
      "Shift-Tab": indentItems(-1),
      "Mod-z": PM.undo, "Mod-y": PM.redo, "Shift-Mod-z": PM.redo,
    }),
    PM.keymap(PM.baseKeymap),
    PM.history(),
    lineAfterBox,
    keepNumbersInOrder,
    checkBoxes,
    copyButtons(copyText),
    colourLinks,
    colourCode,
    showPlaceholder(placeholder),
  ];

  const view = new PM.EditorView(mount, {
    state: PM.EditorState.create({ doc: toDoc(""), plugins }),
    editable: () => !readOnly,
    attributes: { role: "textbox", "aria-multiline": "true", "aria-label": "Note" },
    handleTextInput: (...input) => leaveOutUnsavable(...input) || prefixOnSpace(...input),
    nodeViews: { code_block: (node, view, getPos) => boxView(node, view, getPos, copyText), file: (node) => fileView(node, drawFile) },
    handlePaste(_, event) {
      if (onPaste(event)) return true;
      const text = event.clipboardData.getData("text/plain");
      const copiedHere = text.replace(/\r\n?/g, "\n") === lastCopy.plain;
      const { from, to } = view.state.selection;
      // Photos and files on their own can go anywhere, even beside code.
      if (copiedHere && filesIn(lastCopy.full).map(fileTag).join("") === lastCopy.full && lastCopy.full) {
        putFiles(view, from, to, filesIn(lastCopy.full).map((id) => ({ id, large: false })));
      } else pasteText(view, copiedHere && takesColour(view.state) ? lastCopy.full : text, linkBox);
      return true;
    },
    handleClickOn(_, __, node, pos) {
      if (node.type.name !== "file") return false;
      openFile(node.attrs.id, placesOf(view.state.doc, node.attrs.id).indexOf(pos));
      return true;
    },
    handleClick(_, pos, event) {
      if (!event.target.closest?.(".link")) return false;
      const link = linksIn(view.state.doc).find(({ from, to }) => pos >= from && pos <= to);
      if (!link) return false;
      if (event.ctrlKey || event.metaKey) window.open(link.href, "_blank", "noopener,noreferrer");
      else {
        // The browser may not have moved the cursor yet.
        if (view.editable) view.dispatch(view.state.tr.setSelection(PM.TextSelection.create(view.state.doc, pos)));
        linkBox.show(link);
      }
      return false;
    },
    handleDrop: (_, event, __, moved) => dropText(view, event, moved),
    clipboardTextSerializer: (slice) => copiedText(slice, view, fileName),
    handleDOMEvents: {
      copy: (_, event) => copySelection(view, event, fileName),
      cut: (_, event) => copySelection(view, event, fileName),
      focus() {
        visited = true;
        return false;
      },
      // Files are the app's business; it listens on the window.
      drop: (_, event) => Boolean(event.dataTransfer?.types.includes("Files")),
      blur() {
        // Still the focused element means only the window lost focus.
        if (!readOnly && document.activeElement !== view.dom) formatFinished(view);
        return false;
      },
    },
    dispatchTransaction(tr) {
      view.updateState(view.state.apply(tr));
      linkBox.follow(tr);
      if (!tr.docChanged) return;
      // A spot only ever shrinks, so text that is replaced around it is never taken for what was selected.
      for (const spot of spots) {
        const from = tr.mapping.map(spot.from);
        spot.to = spot.to === spot.from ? from : Math.max(from, tr.mapping.map(spot.to, -1));
        spot.from = from;
      }
      const text = textOf(childrenOf(view.state.doc));
      if (text === current) return;
      current = text;
      onChange(text);
    },
  });

  return {
    view,
    text: () => current,
    focus: () => view.focus(),
    // The headings with words in them, in order: { level: 1 to 3, text, pos }.
    headings() {
      const found = [];
      view.state.doc.forEach((node, pos) => {
        const prefix = node.attrs.prefix || "";
        const text = node.textContent.replaceAll(FILE_CHAR, "").trim();
        if (prefix.startsWith("#") && text) found.push({ level: prefix.length - 1, text, pos });
      });
      return found;
    },
    headingElement: (pos) => view.nodeDOM(pos),
    // Puts the cursor at the end of the line there. A note that cannot be edited is left alone.
    goTo(pos) {
      if (readOnly) return;
      const end = pos + view.state.doc.nodeAt(pos).nodeSize - 1;
      view.focus();
      view.dispatch(view.state.tr.setSelection(PM.TextSelection.create(view.state.doc, end)));
    },
    colour: () => currentColour(view.state),
    setColour: (name) => setColour(view, name),
    // Makes the selected text bold or italic, or plain again. Returns false if it cannot be.
    toggle: (name) => toggleLook(view, name),
    // Remembers where files will go: over what is selected if the cursor is in the note, else after
    // where it last was, or at the end. With a mouse event, where the mouse is.
    holdSpot(event) {
      const { from, to } = view.state.selection;
      const at = event && view.dom.contains(event.target) && view.posAtCoords({ left: event.clientX, top: event.clientY });
      const end = view.state.doc.content.size;
      const spot = at ? { from: at.pos, to: at.pos } : view.hasFocus() ? { from, to } : visited ? { from: to, to } : { from: end, to: end };
      spots.add(spot);
      return spot;
    },
    // Puts files ([{ id, large }]) there. If the note was left meanwhile, they go at the end.
    insertFiles(spot, files) {
      const end = view.state.doc.content.size;
      const { from, to } = spots.delete(spot) ? spot : { from: end, to: end };
      if (files.length) putFiles(view, from, to, files);
    },
    // Puts another file in place of one, or only removes it. One Undo takes it back. Returns false if it is not here.
    replaceFile(id, nth, newId) {
      const places = placesOf(view.state.doc, id);
      const at = places[nth] ?? places[0];
      if (at === undefined) return false;
      view.dispatch(PM.closeHistory(view.state.tr).replaceWith(at, at + 1, newId ? schema.node("file", { id: newId }) : []));
      view.dispatch(PM.closeHistory(view.state.tr));
      return true;
    },
    // Marks what the pattern matches, on screen only. Null clears it.
    highlight(pattern) {
      if (String(pattern) === highlighted) return;
      highlighted = String(pattern);
      view.setProps({ decorations: pattern ? (state) => foundIn(state.doc, pattern) : null });
    },
    show(id, text, nowReadOnly) {
      if (id === shownId && text === current && nowReadOnly === readOnly) return;
      linkBox.close();
      const doc = toDoc(text);
      const at = id === shownId ? Math.min(view.state.selection.from, doc.content.size) : 0;
      if (id !== shownId) visited = false;
      spots.clear();
      [shownId, current, readOnly] = [id, text, nowReadOnly];
      // A new state, so Undo never reaches into another note.
      view.updateState(PM.EditorState.create({ doc, plugins, selection: PM.Selection.near(doc.resolve(at)) }));
    },
  };
}
