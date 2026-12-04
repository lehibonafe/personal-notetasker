"use strict";

// Contents: the list of a note's headings, for going to a section. Floating over the top
// right of a wide note, else behind a button. It knows nothing about notes: it asks the editor
// for the headings.

const FLOAT_FROM = 44; // rem: how wide the editor must be for the list to float without a button

function createContents({ pane, button, nav, body, editor }) {
  const list = nav.querySelector("ol");
  let headings = [];
  let drawn = "";
  let shownId = null;
  let chosen = null; // { index, at }: the heading gone to, until the text is scrolled away from there

  const topOf = (heading) => editor.headingElement(heading.pos).getBoundingClientRect().top - body.getBoundingClientRect().top;

  function setOpen(open) {
    pane.classList.toggle("contents-open", open);
    button.setAttribute("aria-expanded", String(open));
  }

  // Which heading the text on screen comes under, or -1 if it is above them all.
  function reading() {
    if (chosen && Math.abs(body.scrollTop - chosen.at) < 2) return chosen.index;
    chosen = null;
    if (body.scrollTop > 0 && body.scrollTop + body.clientHeight >= body.scrollHeight - 2) return headings.length - 1;
    let found = -1;
    headings.forEach((heading, i) => { if (topOf(heading) <= 24) found = i; });
    return found;
  }

  function mark() {
    if (headings.length < 2 || !body.clientHeight) return;
    const current = reading();
    [...list.querySelectorAll("button")].forEach((entry, i) => {
      if (i === current) entry.setAttribute("aria-current", "true");
      else entry.removeAttribute("aria-current");
    });
  }

  function go(index) {
    setOpen(false);
    const { pos } = headings[index];
    editor.goTo(pos);
    body.scrollTop += topOf(headings[index]);
    chosen = { index, at: body.scrollTop };
    mark();
  }

  function entry({ level, text }, index) {
    const item = document.createElement("li");
    const link = document.createElement("button");
    const words = document.createElement("span");
    link.type = "button";
    link.dataset.level = level;
    link.title = text;
    words.textContent = text;
    link.append(words);
    link.onclick = () => go(index);
    item.append(link);
    return item;
  }

  button.onclick = () => setOpen(!pane.classList.contains("contents-open"));
  for (const part of [button, nav]) {
    part.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !pane.classList.contains("contents-open")) return;
      e.preventDefault();
      setOpen(false);
      button.focus();
    });
  }
  document.addEventListener("pointerdown", (e) => {
    if (!button.contains(e.target) && !nav.contains(e.target)) setOpen(false);
  });
  body.addEventListener("scroll", mark);
  new ResizeObserver(() => {
    const floating = pane.clientWidth >= FLOAT_FROM * parseFloat(getComputedStyle(document.documentElement).fontSize);
    if (floating !== pane.classList.contains("contents-floating")) setOpen(false);
    pane.classList.toggle("contents-floating", floating);
    mark();
  }).observe(pane);

  return {
    // Call after the editor's text changes or another note is shown.
    update(id) {
      if (id !== shownId) {
        shownId = id;
        chosen = null;
        setOpen(false);
      }
      headings = editor.headings();
      const has = headings.length >= 2;
      button.hidden = !has;
      nav.hidden = !has;
      pane.classList.toggle("has-contents", has);
      if (!has) setOpen(false);
      // Redrawn only when it differs, so a focused entry stays focused.
      const now = JSON.stringify(headings.map(({ level, text }) => [level, text]));
      if (now !== drawn) {
        drawn = now;
        list.replaceChildren(...headings.map(entry));
      } else [...list.querySelectorAll("button")].forEach((link, i) => { link.onclick = () => go(i); });
      mark();
    },
  };
}
