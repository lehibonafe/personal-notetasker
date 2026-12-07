"use strict";

// Drawings: how they are kept, shown, and made in the full-screen drawing pad.
// It knows nothing about notes or storage: the pad is given shapes, and reports the new ones.
//
// A shape is one of
//   { kind: "rectangle" | "diamond" | "ellipse", x, y, w, h, text }   text is a label in the middle
//   { kind: "line" | "arrow" | "pen", points: [[x, y], ...] }
//   { kind: "text", x, y, text, size }
// each with an id, a colour (one of COLOURS, or ""), a width, fill, and a seed, which keeps its sketchy look the same.
// A line or arrow may also be attached to shapes: start and end are their ids. Its ends then stay on
// their edges, aimed at each other (see reconnect), so the drawing shows right without knowing this.
// Shapes are never changed, only replaced by new ones, so Undo can keep the old ones.

const DRAWING_TYPE = "application/x-plain-drawing";

const BOXES = ["rectangle", "diamond", "ellipse"];
const LINES = ["line", "arrow", "pen"];
const WIDTHS = [["Thin", 2], ["Medium", 4], ["Thick", 8]];
const LABEL_SIZE = 20;
const LINE_HEIGHT = 1.25;

/* ---------- Keeping ---------- */

const newShapeId = () => Math.random().toString(36).slice(2, 10).padEnd(8, "0");
const withId = (shape) => ({ ...shape, id: newShapeId() });
const isShapeId = (value) => typeof value === "string" && /^[a-z0-9]{1,20}$/i.test(value);

const writeDrawing = (shapes) => JSON.stringify({ drawing: 1, shapes });

// seen holds the ids already taken, so each stays one shape's.
function cleanShape(raw, seen = new Set()) {
  if (!raw || typeof raw !== "object") return null;
  const isNumber = (value) => Number.isFinite(value) && Math.abs(value) < 1e7;
  const text = typeof raw.text === "string" ? raw.text : "";
  const id = isShapeId(raw.id) && !seen.has(raw.id) ? raw.id : newShapeId();
  seen.add(id);
  const look = {
    id,
    kind: raw.kind,
    colour: COLOURS.includes(raw.colour) ? raw.colour : "",
    width: WIDTHS.some(([, width]) => width === raw.width) ? raw.width : 2,
    fill: raw.fill === true,
    seed: isNumber(raw.seed) ? raw.seed : 1,
  };
  if (LINES.includes(raw.kind)) {
    const points = Array.isArray(raw.points)
      ? raw.points.filter((point) => Array.isArray(point) && point.length === 2 && point.every(isNumber)) : [];
    if (points.length < 2) return null;
    const ends = raw.kind === "pen" ? {} : { start: isShapeId(raw.start) ? raw.start : undefined, end: isShapeId(raw.end) ? raw.end : undefined };
    return { ...look, points, ...ends };
  }
  if (!isNumber(raw.x) || !isNumber(raw.y)) return null;
  if (raw.kind === "text") return text.trim() && raw.size > 0 && isNumber(raw.size) ? { ...look, x: raw.x, y: raw.y, text, size: raw.size } : null;
  if (!BOXES.includes(raw.kind) || !(raw.w >= 0 && raw.h >= 0 && isNumber(raw.w) && isNumber(raw.h))) return null;
  return { ...look, x: raw.x, y: raw.y, w: raw.w, h: raw.h, text };
}

// The shapes in a kept drawing, or null if it is not one.
function readDrawing(text) {
  try {
    const { shapes } = JSON.parse(text);
    const seen = new Set();
    return Array.isArray(shapes) ? reconnect(shapes.map((shape) => cleanShape(shape, seen)).filter(Boolean)) : null;
  } catch {
    return null;
  }
}

/* ---------- Measuring ---------- */

let measurer = null;

function textSize(text, size) {
  measurer ||= document.createElement("canvas").getContext("2d");
  measurer.font = `${size}px "Google Sans Flex", system-ui, sans-serif`;
  const lines = text.split("\n");
  return { w: Math.max(...lines.map((line) => measurer.measureText(line).width)), h: lines.length * size * LINE_HEIGHT };
}

function boundsOf(shapes) {
  let [left, top, right, bottom] = [Infinity, Infinity, -Infinity, -Infinity];
  const add = (x, y) => {
    left = Math.min(left, x);
    top = Math.min(top, y);
    right = Math.max(right, x);
    bottom = Math.max(bottom, y);
  };
  for (const shape of shapes) {
    if (shape.points) shape.points.forEach(([x, y]) => add(x, y));
    else {
      const { w, h } = shape.kind === "text" ? textSize(shape.text, shape.size) : shape;
      add(shape.x, shape.y);
      add(shape.x + w, shape.y + h);
    }
  }
  return { x: left, y: top, w: right - left, h: bottom - top };
}

const isIn = ([x, y], box, margin = 0) =>
  x >= box.x - margin && y >= box.y - margin && x <= box.x + box.w + margin && y <= box.y + box.h + margin;

/* ---------- Attached lines and arrows ---------- */

const ATTACH_GAP = 6;  // between a shape and the end of an arrow attached to it
const ATTACH_NEAR = 20; // how close an end must be let go to attach to a shape
const canAttach = (shape) => Boolean(shape) && !shape.points;
const isConnector = (shape) => shape.kind === "line" || shape.kind === "arrow";

function centreOf(shape) {
  const { x, y, w, h } = boundsOf([shape]);
  return [x + w / 2, y + h / 2];
}

// Where a line from the middle of a shape towards a point leaves the shape, a little way out.
function edgeTowards(shape, [toX, toY]) {
  const { w, h } = boundsOf([shape]);
  const [x, y] = centreOf(shape);
  const [dx, dy] = [toX - x, toY - y];
  const length = Math.hypot(dx, dy);
  if (length < 0.001) return [x, y];
  const [rx, ry] = [Math.max(w / 2, 0.001), Math.max(h / 2, 0.001)];
  const scale = {
    ellipse: () => 1 / Math.hypot(dx / rx, dy / ry),
    diamond: () => 1 / (Math.abs(dx) / rx + Math.abs(dy) / ry),
  }[shape.kind]?.() ?? Math.min(rx / Math.abs(dx || 0.001), ry / Math.abs(dy || 0.001));
  return [round(x + dx * scale + (dx / length) * ATTACH_GAP), round(y + dy * scale + (dy / length) * ATTACH_GAP)];
}

// Puts the ends of attached lines and arrows on the edges of their shapes, and forgets shapes that are gone.
// Shapes that need no change stay the same objects.
function reconnect(shapes) {
  const byId = new Map(shapes.map((shape) => [shape.id, shape]));
  return shapes.map((shape) => {
    if (!isConnector(shape) || (!shape.start && !shape.end)) return shape;
    const first = canAttach(byId.get(shape.start)) ? byId.get(shape.start) : null;
    const last = canAttach(byId.get(shape.end)) && shape.end !== shape.start ? byId.get(shape.end) : null;
    let [from, to] = [shape.points[0], shape.points[shape.points.length - 1]];
    const aimFrom = last ? centreOf(last) : to;
    const aimTo = first ? centreOf(first) : from;
    if (first) from = edgeTowards(first, aimFrom);
    if (last) to = edgeTowards(last, aimTo);
    const next = { ...shape, points: [from, to], start: first?.id, end: last?.id };
    return writeDrawing([next]) === writeDrawing([shape]) ? shape : next;
  });
}

/* ---------- Showing ---------- */

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

// The same "random" numbers each time for a seed, from 0 to 1.
function randomFrom(seed) {
  let state = seed | 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

const write = (...numbers) => numbers.map((n) => Math.round(n * 10) / 10).join(" ");

// A line drawn twice, slightly off, as by hand.
function sketchLine([x1, y1], [x2, y2], random) {
  const off = Math.min(2, Math.hypot(x2 - x1, y2 - y1) / 30);
  const near = (n) => n + (random() * 2 - 1) * off;
  const once = () => `M${write(near(x1), near(y1))}Q${write(near((x1 + x2) / 2), near((y1 + y2) / 2), near(x2), near(y2))}`;
  return once() + once();
}

function smooth(points) {
  let path = `M${write(...points[0])}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [[x, y], [nextX, nextY]] = [points[i], points[i + 1]];
    path += `Q${write(x, y, (x + nextX) / 2, (y + nextY) / 2)}`;
  }
  const [x, y] = points[points.length - 1];
  return path + `L${write(x + (points.length === 2 && x === points[0][0] && y === points[0][1] ? 0.1 : 0), y)}`; // a dot needs some length
}

function sketchEllipse({ x, y, w, h }, random) {
  const once = () => {
    const start = random() * Math.PI * 2;
    const off = Math.min(0.03, 2 / Math.max(w, h, 1));
    const points = Array.from({ length: 19 }, (_, i) => {
      const angle = start + (i * Math.PI) / 8;
      const far = 1.02 + (random() * 2 - 1) * off; // the curve passes just inside its points
      return [x + (w / 2) * (1 + Math.cos(angle) * far), y + (h / 2) * (1 + Math.sin(angle) * far)];
    });
    return smooth(points);
  };
  return once() + once();
}

const cornersOf = ({ kind, x, y, w, h }) => (kind === "diamond"
  ? [[x + w / 2, y], [x + w, y + h / 2], [x + w / 2, y + h], [x, y + h / 2]]
  : [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]);

const polygon = (corners) => `M${corners.map((corner) => write(...corner)).join("L")}Z`;

function arrowHead([x1, y1], [x2, y2], width) {
  const length = Math.min(12 + width * 2, Math.hypot(x2 - x1, y2 - y1) / 2);
  const angle = Math.atan2(y2 - y1, x2 - x1);
  return [-0.45, 0.45].map((turn) => [x2 - length * Math.cos(angle + turn), y2 - length * Math.sin(angle + turn)]);
}

// A sketchy outline, and the exact one, which is filled and can be clicked.
function pathsOf(shape) {
  const random = randomFrom(shape.seed);
  const { kind, points, x, y, w, h } = shape;
  if (kind === "pen") return [smooth(points), smooth(points)];
  if (points) {
    const [from, to] = [points[0], points[points.length - 1]];
    const head = kind === "arrow" ? arrowHead(from, to, shape.width).map((end) => sketchLine(end, to, random)).join("") : "";
    return [sketchLine(from, to, random) + head, `M${write(...from)}L${write(...to)}`];
  }
  if (kind === "ellipse") {
    return [sketchEllipse(shape, random), `M${write(x, y + h / 2)}a${write(w / 2, h / 2)} 0 1 0 ${write(w, 0)}a${write(w / 2, h / 2)} 0 1 0 ${write(-w, 0)}Z`];
  }
  const corners = cornersOf(shape);
  return [corners.map((corner, i) => sketchLine(corner, corners[(i + 1) % 4], random)).join(""), polygon(corners)];
}

function textNode(text, x, y, size, anchor) {
  return svg("text", { "font-size": size, "text-anchor": anchor, fill: "currentColor", stroke: "none" }, ...text.split("\n").map((line, i) => {
    const row = svg("tspan", { x: write(x), y: write(y + size * (LINE_HEIGHT * i + 0.95)) });
    row.textContent = line;
    return row;
  }));
}

function drawShape(shape) {
  const group = svg("g", { "data-shape": shape.id, class: shape.colour ? `colour-${shape.colour}` : "", fill: "none" });
  if (shape.kind === "text") {
    const { w, h } = textSize(shape.text, shape.size);
    group.append(svg("rect", { x: shape.x, y: shape.y, width: w, height: h, class: "hit-area" }), textNode(shape.text, shape.x, shape.y, shape.size, "start"));
    return group;
  }
  const [outline, exact] = pathsOf(shape);
  const isBox = BOXES.includes(shape.kind);
  group.append(svg("path", {
    d: exact, class: isBox && shape.fill ? "hit-area" : "hit-line", "stroke-width": Math.max(18, shape.width),
    ...(isBox && shape.fill && { fill: "currentColor", "fill-opacity": 0.15 }),
  }));
  group.append(svg("path", { d: outline, stroke: "currentColor", "stroke-width": shape.width * (shape.kind === "pen" ? 1 : 0.8), "stroke-linecap": "round", "stroke-linejoin": "round" }));
  if (shape.text) {
    const { h } = textSize(shape.text, LABEL_SIZE);
    group.append(textNode(shape.text, shape.x + shape.w / 2, shape.y + (shape.h - h) / 2, LABEL_SIZE, "middle"));
  }
  return group;
}

// A drawing as a picture, for in a note.
function drawingPicture(shapes) {
  const margin = 12;
  const { x, y, w, h } = boundsOf(shapes);
  const picture = svg("svg", {
    viewBox: write(x - margin, y - margin, w + margin * 2, h + margin * 2),
    width: Math.ceil(w + margin * 2), height: Math.ceil(h + margin * 2), role: "img",
  }, ...shapes.map(drawShape));
  picture.setAttribute("aria-label", ["Drawing", ...shapes.map((shape) => shape.text).filter(Boolean)].join(", "));
  return picture;
}

/* ---------- Changing shapes ---------- */

const round = (n) => Math.round(n * 10) / 10;

function moveShape(shape, dx, dy) {
  if (shape.points) return { ...shape, points: shape.points.map(([x, y]) => [round(x + dx), round(y + dy)]) };
  return { ...shape, x: round(shape.x + dx), y: round(shape.y + dy) };
}

// Makes a shape larger or smaller, away from a corner that stays in place.
function scaleShape(shape, [cornerX, cornerY], scaleX, scaleY) {
  const x = (value) => round(cornerX + (value - cornerX) * scaleX);
  const y = (value) => round(cornerY + (value - cornerY) * scaleY);
  if (shape.points) return { ...shape, points: shape.points.map((point) => [x(point[0]), y(point[1])]) };
  if (shape.kind === "text") return { ...shape, x: x(shape.x), y: y(shape.y), size: Math.max(4, round(shape.size * scaleX)) };
  return { ...shape, x: x(shape.x), y: y(shape.y), w: round(shape.w * scaleX), h: round(shape.h * scaleY) };
}

// Puts a label in a box, which grows if the label does not fit.
function labelBox(shape, text) {
  if (!text) return { ...shape, text };
  const room = { rectangle: 1, ellipse: 1.4, diamond: 2 }[shape.kind];
  const size = textSize(text, LABEL_SIZE);
  const w = Math.max(shape.w, round(size.w * room + 20));
  const h = Math.max(shape.h, round(size.h * room + 12));
  return { ...shape, text, w, h, x: round(shape.x - (w - shape.w) / 2), y: round(shape.y - (h - shape.h) / 2) };
}

/* ---------- The drawing pad ---------- */

const PAD_ICON = (path) =>
  `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;

const TOOLS = [
  ["select", "Select", "v", '<path d="M5 3.5l14 7-6 2-2.5 6z"/>'],
  ["rectangle", "Rectangle", "r", '<path d="M3.5 5.5h17v13h-17z"/>'],
  ["diamond", "Diamond", "d", '<path d="M12 3l9 9-9 9-9-9z"/>'],
  ["ellipse", "Ellipse", "o", '<ellipse cx="12" cy="12" rx="9" ry="7"/>'],
  ["arrow", "Arrow", "a", '<path d="M4 20L20 4M10 4h10v10"/>'],
  ["line", "Line", "l", '<path d="M4 20L20 4"/>'],
  ["pen", "Pen", "p", '<path d="M4 20l1-5L16 4l4 4L9 19zM13.5 6.5l4 4"/>'],
  ["text", "Text", "t", '<path d="M5 7V4.5h14V7M12 4.5v15M9 19.5h6"/>'],
  ["eraser", "Eraser", "e", '<path d="M9 20l-5.5-5.5L14 4l6.5 6.5L11 20zM8.5 9.5L15 16M9 20h11"/>'],
];

// onDone(shapes, changed) is called once each time the pad closes, however it closes.
function createDrawPad(dialog, { onDone }) {
  const bar = document.createElement("div");
  bar.className = "pad-bar";
  const problem = document.createElement("p");
  problem.className = "problem";
  problem.setAttribute("role", "alert");
  const area = document.createElement("div");
  area.className = "pad-area";
  const layer = svg("g");
  const overlay = svg("g");
  const stage = svg("svg", { tabindex: 0, role: "application", "aria-label": "Drawing" }, layer, overlay);
  const input = document.createElement("textarea");
  input.className = "pad-text";
  input.rows = 1;
  input.spellcheck = false;
  input.setAttribute("aria-label", "Text");
  area.append(stage, input);
  dialog.append(bar, problem, area);

  let shapes = [];
  let start = [];       // the shapes the pad was opened with
  let mustSave = false; // they are not saved yet
  let past = [];
  let future = [];
  let selected = new Set(); // ids
  let tool = "select";
  let style = { colour: "", width: 2, fill: false };
  let view = { x: 0, y: 0, zoom: 1 };
  let action = null;    // what the pointer is doing: { move(point, event), end() }
  let editing = null;   // text being typed: { shape, isNew }
  let copied = [];
  let spaceDown = false;
  const fingers = new Map();

  /* Buttons */

  const button = (group, name, html, run) => {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "icon";
    node.title = name;
    node.setAttribute("aria-label", name.replace(/ \(.*/, ""));
    node.innerHTML = html;
    node.onclick = () => {
      finishText();
      run();
      render();
      stage.focus({ preventScroll: true });
    };
    group.append(node);
    return node;
  };
  const group = (name) => {
    const node = document.createElement("div");
    node.className = "pad-group";
    node.setAttribute("role", "group");
    node.setAttribute("aria-label", name);
    bar.append(node);
    return node;
  };

  const toolGroup = group("Tools");
  const toolButtons = TOOLS.map(([name, label, key, icon]) =>
    [name, button(toolGroup, `${label} (${key.toUpperCase()})`, PAD_ICON(icon), () => setTool(name))]);
  const colourGroup = group("Colour");
  const colourButtons = ["", ...COLOURS].map((name) =>
    [name, button(colourGroup, name ? name[0].toUpperCase() + name.slice(1) : "Black or white", `<span class="swatch colour-${name || "none"}"></span>`, () => setStyle({ colour: name }))]);
  const widthGroup = group("Line width");
  const widthButtons = WIDTHS.map(([name, width]) =>
    [width, button(widthGroup, name, `<svg viewBox="0 0 24 24" width="22" height="22" stroke="currentColor" stroke-linecap="round" stroke-width="${width * 0.8}" aria-hidden="true"><path d="M5 12h14"/></svg>`, () => setStyle({ width }))]);
  const fillButton = button(widthGroup, "Fill shapes", PAD_ICON('<path d="M4 5h16v14H4z" fill="currentColor" fill-opacity="0.3"/>'), () => setStyle({ fill: !shownStyle().fill }));
  const editGroup = group("Edit");
  const undoButton = button(editGroup, "Undo (Ctrl+Z)", PAD_ICON('<path d="M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10H8"/>'), () => step(past, future));
  const redoButton = button(editGroup, "Redo (Ctrl+Y)", PAD_ICON('<path d="M16 5l4 4-4 4M20 9H10a5 5 0 0 0 0 10h6"/>'), () => step(future, past));
  const deleteButton = button(editGroup, "Delete what is selected (Delete)", PAD_ICON('<path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/><path d="M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M10 11v5M14 11v5"/>'), () => removeShapes(selected));
  const zoomGroup = group("Zoom");
  button(zoomGroup, "Zoom out (Ctrl+-)", PAD_ICON('<path d="M5 12h14"/>'), () => zoomBy(1 / 1.25));
  const zoomButton = button(zoomGroup, "Show everything (Ctrl+0)", "", () => showAll());
  zoomButton.classList.add("pad-zoom");
  button(zoomGroup, "Zoom in (Ctrl++)", PAD_ICON('<path d="M5 12h14M12 5v14"/>'), () => zoomBy(1.25));
  const done = document.createElement("button");
  done.type = "button";
  done.className = "primary pad-done";
  done.textContent = "Done";
  done.onclick = () => finish();
  bar.append(done);

  /* Showing */

  const chosen = () => shapes.filter((shape) => selected.has(shape.id));
  const shownStyle = () => chosen()[0] || style;
  const nodes = new WeakMap(); // shape -> what shows it

  function nodeFor(shape) {
    if (!nodes.has(shape)) nodes.set(shape, drawShape(shape));
    return nodes.get(shape);
  }

  function render() {
    const hidden = editing?.shape.id;
    layer.replaceChildren(...shapes.filter((shape) => shape.id !== hidden || shape.kind !== "text")
      .map((shape) => (shape.id === hidden ? drawShape({ ...shape, text: "" }) : nodeFor(shape))));
    for (const part of [layer, overlay]) part.setAttribute("transform", `translate(${view.x} ${view.y}) scale(${view.zoom})`);
    renderSelection();
    stage.dataset.tool = spaceDown ? "pan" : tool;

    const shown = shownStyle();
    const press = (node, on) => node.setAttribute("aria-pressed", String(on));
    toolButtons.forEach(([name, node]) => press(node, name === tool));
    colourButtons.forEach(([name, node]) => press(node, name === shown.colour));
    widthButtons.forEach(([width, node]) => press(node, width === shown.width));
    press(fillButton, shown.fill);
    undoButton.disabled = !past.length;
    redoButton.disabled = !future.length;
    deleteButton.disabled = !selected.size;
    zoomButton.textContent = `${Math.round(view.zoom * 100)}%`;
  }

  function renderSelection() {
    const list = chosen();
    const parts = [];
    const unit = 1 / view.zoom;
    const handle = (name, [x, y]) => parts.push(svg("g", { "data-handle": name, class: "pad-handle" },
      svg("circle", { cx: x, cy: y, r: 16 * unit, class: "hit-area" }),
      svg("circle", { cx: x, cy: y, r: 5 * unit, "stroke-width": 1.5 * unit })));
    if (list.length && !editing) {
      if (list.length === 1 && ["line", "arrow"].includes(list[0].kind)) list[0].points.forEach((point, i) => handle(`point ${i}`, point));
      else {
        const { x, y, w, h } = padded(boundsOf(list));
        parts.push(svg("rect", { x, y, width: w, height: h, class: "pad-frame", "stroke-width": unit }));
        [[x, y], [x + w, y], [x + w, y + h], [x, y + h]].forEach((corner, i) => handle(`corner ${i}`, corner));
      }
    }
    if (action?.box) {
      const { x, y, w, h } = action.box;
      parts.push(svg("rect", { x, y, width: w, height: h, class: "pad-frame", "stroke-width": unit }));
    }
    const target = shapes.find((shape) => shape.id === action?.target);
    if (target) {
      const { x, y, w, h } = padded(boundsOf([target]));
      parts.push(svg("rect", { x, y, width: w, height: h, rx: 4 * unit, class: "pad-target", "stroke-width": 2 * unit }));
    }
    overlay.replaceChildren(...parts);
  }

  const padded = ({ x, y, w, h }) => {
    const margin = 8 / view.zoom;
    return { x: x - margin, y: y - margin, w: w + margin * 2, h: h + margin * 2 };
  };

  /* Moving around */

  const zoomLimit = (zoom) => Math.min(5, Math.max(0.1, zoom));

  function zoomBy(factor, [x, y] = [stage.clientWidth / 2, stage.clientHeight / 2]) {
    const zoom = zoomLimit(view.zoom * factor);
    view = { zoom, x: x - ((x - view.x) * zoom) / view.zoom, y: y - ((y - view.y) * zoom) / view.zoom };
  }

  function showAll() {
    const [width, height] = [stage.clientWidth, stage.clientHeight];
    view = { x: 0, y: 0, zoom: 1 };
    if (!shapes.length) return;
    const { x, y, w, h } = boundsOf(shapes);
    const zoom = zoomLimit(Math.min(1, (width - 60) / Math.max(w, 1), (height - 60) / Math.max(h, 1)));
    view = { zoom, x: width / 2 - (x + w / 2) * zoom, y: height / 2 - (y + h / 2) * zoom };
  }

  const onStage = (event) => {
    const { left, top } = stage.getBoundingClientRect();
    return [event.clientX - left, event.clientY - top];
  };
  const inDrawing = (event) => {
    const [x, y] = onStage(event);
    return [round((x - view.x) / view.zoom), round((y - view.y) / view.zoom)];
  };

  /* Changes */

  // Puts new shapes in place as one step for Undo. "before" is what they were, if they changed on the way.
  function change(next, before = shapes) {
    shapes = reconnect(next);
    if (writeDrawing(next) === writeDrawing(before)) return;
    past.push(before);
    future = [];
  }

  function step(from, to) {
    if (!from.length) return;
    to.push(shapes);
    shapes = from.pop();
    selected = new Set(chosen().map((shape) => shape.id));
  }

  function removeShapes(ids) {
    change(shapes.filter((shape) => !ids.has(shape.id)));
    selected = new Set();
  }

  const replaceChosen = (run) => shapes.map((shape) => (selected.has(shape.id) ? run(shape) : shape));

  // Moves a shape. A line moved without the shapes it is attached to comes away from them.
  const moveChosen = (shape, dx, dy) => {
    const moved = moveShape(shape, dx, dy);
    if (!isConnector(shape)) return moved;
    return { ...moved, start: selected.has(shape.start) ? shape.start : undefined, end: selected.has(shape.end) ? shape.end : undefined };
  };

  // The shape a line's end would be attached to there, if any: the topmost one under it.
  const attachAt = (point, except) =>
    [...shapes].reverse().find((shape) => canAttach(shape) && shape.id !== except && isIn(point, boundsOf([shape]), ATTACH_NEAR / view.zoom))?.id;

  function setTool(name) {
    tool = name;
    if (name !== "select") selected = new Set();
  }

  function setStyle(part) {
    style = { ...style, ...part };
    change(replaceChosen((shape) => ({ ...shape, ...part })));
  }

  function addCopies(list) {
    const ids = new Map(list.map((shape) => [shape.id, newShapeId()]));
    // Copied lines stay attached only to shapes copied with them.
    const copies = list.map((shape) => ({ ...moveShape(shape, 16, 16), id: ids.get(shape.id),
      ...(isConnector(shape) && { start: ids.get(shape.start), end: ids.get(shape.end) }) }));
    change([...shapes, ...copies]);
    selected = new Set(copies.map((shape) => shape.id));
    tool = "select";
    return copies;
  }

  /* Text */

  function editText(shape, isNew = false) {
    editing = { shape, isNew };
    selected = new Set();
    input.value = shape.text;
    input.className = `pad-text ${shape.colour ? `colour-${shape.colour}` : ""}`;
    input.style.display = "block";
    placeInput();
    render();
    input.focus({ preventScroll: true });
    input.select();
  }

  function placeInput() {
    const { shape } = editing;
    const inBox = shape.kind !== "text";
    const size = inBox ? LABEL_SIZE : shape.size;
    const { w, h } = textSize(input.value, size);
    const [x, y] = inBox ? [shape.x + shape.w / 2, shape.y + shape.h / 2] : [shape.x, shape.y];
    Object.assign(input.style, {
      left: `${view.x + x * view.zoom}px`,
      top: `${view.y + y * view.zoom}px`,
      width: `${(w + size) * view.zoom}px`,
      height: `${h * view.zoom}px`,
      fontSize: `${size * view.zoom}px`,
      textAlign: inBox ? "center" : "left",
      transform: inBox ? "translate(-50%, -50%)" : "none",
    });
  }

  function finishText() {
    if (!editing) return;
    const { shape, isNew } = editing;
    const text = input.value.replace(/\s+$/, "");
    editing = null;
    input.style.display = "none";
    if (shape.kind !== "text") change(shapes.map((other) => (other.id === shape.id && other.text !== text ? labelBox(other, text) : other)));
    else if (isNew && text) change([...shapes, { ...shape, text }]);
    else if (!isNew) change(shapes.flatMap((other) => (other.id !== shape.id ? [other] : text ? [{ ...other, text }] : [])));
    if (text) selected = new Set([shape.id]);
    tool = "select";
    render();
  }

  const newSeed = () => 1 + Math.floor(Math.random() * 1e6);
  const newText = ([x, y]) => {
    const size = { 2: 20, 4: 28, 8: 44 }[style.width];
    return withId({ kind: "text", ...style, seed: 1, x, y: round(y - (size * LINE_HEIGHT) / 2), text: "", size });
  };

  /* What the pointer does */

  const shapeAt = (event) => {
    const id = document.elementFromPoint(event.clientX, event.clientY)?.closest?.("[data-shape]")?.dataset.shape;
    return shapes.find((shape) => shape.id === id) || null;
  };

  const panning = (event) => {
    const [fromX, fromY] = onStage(event);
    const before = view;
    return {
      move(_, now) {
        const [x, y] = onStage(now);
        view = { ...before, x: before.x + x - fromX, y: before.y + y - fromY };
      },
      end() {},
    };
  };

  // Changes the selected shapes while the pointer moves.
  const reshaping = (change1) => {
    const before = shapes;
    return {
      move(point, event) {
        const ids = selected;
        shapes = reconnect(before.map((shape) => (ids.has(shape.id) ? change1(shape, point, event) : shape)));
      },
      end: () => change(shapes, before),
      cancel() { shapes = before; },
    };
  };

  function resizing(name, from) {
    const [what, number] = name.split(" ");
    const i = Number(number);
    if (what === "point") {
      // The end comes away from its shape while it is dragged, and is attached to whatever it is let go on.
      const side = i ? "end" : "start";
      const act = reshaping((shape, point, event) => {
        const other = shape.points[1 - i];
        const to = event.shiftKey ? straightened(other, point) : point;
        act.target = attachAt(to, shape[i ? "start" : "end"]);
        return { ...shape, points: i ? [other, to] : [to, other], [side]: undefined };
      });
      const finished = act.end;
      act.end = () => {
        shapes = shapes.map((shape) => (selected.has(shape.id) ? { ...shape, [side]: act.target } : shape));
        act.target = undefined;
        finished();
      };
      return act;
    }
    const list = chosen();
    const { x, y, w, h } = boundsOf(list);
    const corners = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
    const fixed = corners[(i + 2) % 4];
    const grabbed = corners[i];
    const hasText = list.some((shape) => shape.kind === "text");
    const scale = (length, moved) => (Math.abs(length) < 1 ? 1 : Math.max(0.05, (length + moved) / length));
    return reshaping((shape, point, event) => {
      let scaleX = scale(grabbed[0] - fixed[0], point[0] - from[0]);
      let scaleY = scale(grabbed[1] - fixed[1], point[1] - from[1]);
      if (hasText || event.shiftKey) scaleX = scaleY = Math.max(scaleX, scaleY);
      return scaleShape(shape, fixed, scaleX, scaleY);
    });
  }

  function selecting(from) {
    const before = selected;
    const act = {
      box: null,
      move([x, y]) {
        act.box = { x: Math.min(x, from[0]), y: Math.min(y, from[1]), w: Math.abs(x - from[0]), h: Math.abs(y - from[1]) };
        const inside = shapes.filter((shape) => {
          const own = boundsOf([shape]);
          return isIn([own.x, own.y], act.box) && isIn([own.x + own.w, own.y + own.h], act.box);
        });
        selected = new Set([...before, ...inside.map((shape) => shape.id)]);
      },
      end() {},
    };
    return act;
  }

  // Keeps a line to steps of 45 degrees.
  function straightened([x1, y1], [x2, y2]) {
    const angle = Math.round(Math.atan2(y2 - y1, x2 - x1) / (Math.PI / 4)) * (Math.PI / 4);
    const length = Math.hypot(x2 - x1, y2 - y1);
    return [round(x1 + length * Math.cos(angle)), round(y1 + length * Math.sin(angle))];
  }

  function drawing(from) {
    const before = shapes;
    const kind = tool;
    let shape = withId({ kind, ...style, seed: newSeed(), ...(BOXES.includes(kind) ? { x: from[0], y: from[1], w: 0, h: 0, text: "" } : { points: [from, from] }) });
    const show = () => { shapes = [...before, shape]; };
    if (kind === "pen") show();
    const connects = kind === "line" || kind === "arrow";
    const start = connects ? attachAt(from) : undefined;
    const act = {
      target: start,
      move(point, event) {
        if (kind === "pen") {
          const [x, y] = shape.points[shape.points.length - 1];
          if (Math.hypot(point[0] - x, point[1] - y) < 1.5 / view.zoom) return;
          shape = { ...shape, points: [...shape.points, point] };
        } else if (shape.points) {
          shape = { ...shape, points: [from, event.shiftKey ? straightened(from, point) : point] };
          act.target = attachAt(shape.points[1], start) || start;
        } else {
          let [w, h] = [point[0] - from[0], point[1] - from[1]];
          if (event.shiftKey) {
            const side = Math.max(Math.abs(w), Math.abs(h));
            [w, h] = [w < 0 ? -side : side, h < 0 ? -side : side];
          }
          shape = { ...shape, x: round(Math.min(from[0], from[0] + w)), y: round(Math.min(from[1], from[1] + h)), w: round(Math.abs(w)), h: round(Math.abs(h)) };
        }
        show();
      },
      end() {
        const { w, h } = boundsOf([shape]);
        shapes = before;
        if (kind !== "pen" && Math.max(w, h) * view.zoom < 5) return; // only a click
        if (connects) shape = { ...shape, start, end: attachAt(shape.points[1], start) };
        change([...before, shape]);
        if (kind === "pen") return;
        tool = "select";
        selected = new Set([shape.id]);
      },
      cancel() { shapes = before; },
    };
    return act;
  }

  function erasing(first) {
    const before = shapes;
    const erase = (event) => {
      const shape = shapeAt(event);
      if (shape) shapes = shapes.filter((other) => other !== shape);
    };
    erase(first);
    return {
      move(_, event) { erase(event); },
      end: () => change(shapes, before),
      cancel() { shapes = before; },
    };
  }

  function begin(event) {
    const point = inDrawing(event);
    if (event.button === 1 || spaceDown) return panning(event);
    if (tool === "eraser") return erasing(event);
    if (tool === "text") return { move() {}, end: () => editText(newText(point), true) };
    if (tool !== "select") return drawing(point);

    const handle = event.target.closest("[data-handle]")?.dataset.handle;
    if (handle) return resizing(handle, point);
    const shape = shapeAt(event);
    if (shape && event.shiftKey) {
      if (!selected.delete(shape.id)) selected.add(shape.id);
    } else if (shape && !selected.has(shape.id)) selected = new Set([shape.id]);
    else if (!shape && !(selected.size && isIn(point, padded(boundsOf(chosen()))))) {
      if (!event.shiftKey) selected = new Set();
      return selecting(point);
    }
    return reshaping((own, [x, y]) => moveChosen(own, x - point[0], y - point[1]));
  }

  // Two fingers move and zoom the drawing.
  function pinching() {
    const measure = () => {
      const [[x1, y1], [x2, y2]] = [...fingers.values()];
      return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, apart: Math.max(1, Math.hypot(x2 - x1, y2 - y1)) };
    };
    let last = measure();
    return {
      pinch: true,
      move() {
        if (fingers.size < 2) return;
        const now = measure();
        view = { ...view, x: view.x + now.x - last.x, y: view.y + now.y - last.y };
        zoomBy(now.apart / last.apart, [now.x, now.y]);
        last = now;
      },
      end() {},
    };
  }

  stage.addEventListener("pointerdown", (event) => {
    if (event.button > 1) return;
    event.preventDefault();
    finishText();
    stage.focus({ preventScroll: true });
    stage.setPointerCapture(event.pointerId);
    if (event.pointerType === "touch") fingers.set(event.pointerId, onStage(event));
    if (fingers.size === 2) {
      action?.cancel?.();
      action = pinching();
    } else if (!action) action = begin(event);
    render();
  });
  stage.addEventListener("pointermove", (event) => {
    if (fingers.has(event.pointerId)) fingers.set(event.pointerId, onStage(event));
    if (!action) return;
    action.move(inDrawing(event), event);
    render();
  });
  const released = (event) => {
    fingers.delete(event.pointerId);
    if (!action || (action.pinch && fingers.size)) return;
    const ended = action;
    action = null;
    if (event.type === "pointerup") ended.end();
    else ended.cancel?.();
    render();
  };
  stage.addEventListener("pointerup", released);
  stage.addEventListener("pointercancel", released);
  stage.addEventListener("dblclick", (event) => {
    if (tool !== "select" || editing) return;
    const point = inDrawing(event);
    const hit = shapeAt(event);
    const shape = hit && !hit.points ? hit : [...shapes].reverse().find((other) => !other.points && isIn(point, boundsOf([other])));
    if (shape) editText(shape);
    else if (!hit) editText(newText(point), true);
  });
  stage.addEventListener("wheel", (event) => {
    event.preventDefault();
    finishText();
    const lines = event.deltaMode === 1 ? 20 : 1;
    if (event.ctrlKey || event.metaKey) zoomBy(Math.exp(-Math.max(-60, Math.min(60, event.deltaY * lines)) / 200), onStage(event));
    else {
      const [dx, dy] = event.shiftKey && !event.deltaX ? [event.deltaY, 0] : [event.deltaX, event.deltaY];
      view = { ...view, x: view.x - dx * lines, y: view.y - dy * lines };
    }
    render();
  }, { passive: false });

  input.oninput = placeInput;
  input.onblur = () => finishText();

  /* Keys */

  function pressed(event) {
    const key = event.key.toLowerCase();
    if (event.ctrlKey || event.metaKey) {
      const run = {
        z: () => (event.shiftKey ? step(future, past) : step(past, future)),
        y: () => step(future, past),
        a: () => {
          tool = "select";
          selected = new Set(shapes.map((shape) => shape.id));
        },
        c: () => { copied = chosen(); },
        x: () => {
          copied = chosen();
          removeShapes(selected);
        },
        v: () => { if (copied.length) copied = addCopies(copied); },
        d: () => { if (selected.size) addCopies(chosen()); },
        0: showAll,
        "-": () => zoomBy(1 / 1.25),
        "+": () => zoomBy(1.25),
        "=": () => zoomBy(1.25),
      }[key];
      run?.();
      return Boolean(run);
    }
    if (event.altKey) return false;
    if (key === "escape") {
      if (selected.size) selected = new Set();
      else if (tool !== "select") tool = "select";
      else finish();
      return true;
    }
    if (key === "delete" || key === "backspace") {
      removeShapes(selected);
      return true;
    }
    if (key === " " && event.target === stage) {
      spaceDown = true;
      return true;
    }
    if (key === "enter" && event.target === stage && selected.size === 1 && !chosen()[0].points) {
      editText(chosen()[0]);
      return true;
    }
    const by = event.shiftKey ? 10 : 1;
    const move = { arrowleft: [-by, 0], arrowright: [by, 0], arrowup: [0, -by], arrowdown: [0, by] }[key];
    if (move && selected.size) {
      change(replaceChosen((shape) => moveChosen(shape, ...move)));
      return true;
    }
    const next = TOOLS.find(([, , letter]) => letter === key);
    if (next) setTool(next[0]);
    return Boolean(next);
  }

  dialog.addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    if (editing) {
      if (event.key !== "Escape" && !(event.key === "Enter" && (event.ctrlKey || event.metaKey))) return;
      event.preventDefault();
      finishText();
      stage.focus({ preventScroll: true });
      return;
    }
    if (action) {
      if (event.key === "Escape") event.preventDefault();
      return;
    }
    if (!pressed(event)) return;
    event.preventDefault();
    render();
  });
  dialog.addEventListener("keyup", (event) => {
    if (event.key !== " " || !spaceDown) return;
    spaceDown = false;
    render();
  });
  // A phone's Back gesture.
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    finish();
  });
  // Closed by the browser itself. It may be open again by the time this is told.
  dialog.addEventListener("close", () => { if (!dialog.open) finish(); });

  /* Opening and closing */

  let isOpen = false;
  const isChanged = () => mustSave || writeDrawing(shapes) !== writeDrawing(start);

  function finish() {
    if (!isOpen) return;
    const ended = action;
    action = null;
    ended?.end();
    finishText();
    isOpen = false;
    dialog.close();
    onDone(shapes, isChanged());
  }

  addEventListener("beforeunload", (event) => {
    if (isOpen && (editing || isChanged())) event.preventDefault();
  });

  return {
    // With a problem, the shapes could not be saved, and are shown again with the reason.
    open(given, problemText = "") {
      isOpen = true;
      [shapes, start, mustSave] = [given, given, Boolean(problemText)];
      [past, future, selected, spaceDown] = [[], [], new Set(), false];
      fingers.clear();
      tool = given.length ? "select" : "pen";
      problem.textContent = problemText;
      problem.hidden = !problemText;
      input.style.display = "none";
      dialog.showModal();
      showAll();
      render();
      stage.focus({ preventScroll: true });
    },
    finish,
  };
}
