"use strict";

// Which pieces of a box of code to colour, by its language. It only reads: the code is
// never changed. Not a full parser: it knows comments, strings, numbers, keywords and the like.

const words = (list, flags = "") => [`\\b(?:${list.trim().split(/\s+/).join("|")})\\b`, flags];
const DOUBLE = String.raw`"(?:\\[\s\S]|[^"\\\n])*"`;
const SINGLE = String.raw`'(?:\\[\s\S]|[^'\\\n])*'`;
const NUMBER = String.raw`\b(?:0x[\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b`;
const BLOCK = String.raw`\/\*[\s\S]*?(?:\*\/|$(?![\s\S]))`;

// Where a command can start in a shell line: the start of a line (after a "$ " prompt, and not
// after a line ending in \), after | ; & (, or after sudo, if and the like. Settings (A=b) may come first.
const AT_COMMAND = String.raw`(?<=(?:^(?<!\\\n)[ \t]*(?:\$ )?|[|;&(][ \t]*|\b(?:sudo|if|then|do|else|while) +)(?:[A-Za-z_]\w*=[^\s;|&]* +)*)`;

// For each language, [kind, pattern, flags]; the first that matches at a place wins.
const LANGUAGES = {
  shell: [
    ["comment", String.raw`(?<=^|\s)#.*`],
    ["string", String.raw`"(?:\\[\s\S]|[^"\\])*"|'[^'\n]*'`],
    ["variable", String.raw`\$\{[^}\n]*\}|\$(?:[A-Za-z_]\w*|[0-9@#?*!$])`],
    ["keyword", AT_COMMAND + String.raw`(?:if|then|elif|else|fi|for|while|until|do|done|case|esac|function|return|export|local)(?![\w./=-])`],
    ["keyword", String.raw`(?<=\bfor +\w+ +)in\b`],
    ["command", AT_COMMAND + String.raw`(?:[A-Za-z_]|\.{0,2}\/)[\w./-]*(?![\w./=-])`],
    ["flag", String.raw`(?<=\s)--?[A-Za-z][\w-]*`],
    ["number", String.raw`(?<![\w.-])\d+(?![\w.-])`],
  ],
  javascript: [
    ["comment", String.raw`\/\/.*|` + BLOCK],
    ["string", DOUBLE + "|" + SINGLE + "|" + String.raw`\x60(?:\\[\s\S]|[^\x60\\])*\x60`],
    ["keyword", ...words(`async await break case catch class const continue default delete do else export extends false finally
      for from function if import in instanceof interface let new null of return static super switch this throw true try type
      typeof undefined var void while yield`)],
    ["number", NUMBER],
  ],
  python: [
    ["comment", "#.*"],
    ["string", String.raw`(?:\b[rbfu]{1,2})?(?:"""[\s\S]*?"""|'''[\s\S]*?'''|` + DOUBLE + "|" + SINGLE + ")", "i"],
    ["keyword", ...words(`False None True and as assert async await break class continue def del elif else except finally
      for from global if import in is lambda nonlocal not or pass raise return try while with yield`)],
    ["variable", String.raw`(?<=^[ \t]*)@[\w.]+`],
    ["number", NUMBER],
  ],
  sql: [
    ["comment", "--.*|" + BLOCK],
    ["string", String.raw`'(?:''|[^'])*'`],
    ["keyword", ...words(`add all alter and as asc between by case create cross delete desc distinct drop else end exists
      from full group having in index inner insert into is join left like limit not null offset on or order outer primary key
      references right select set table then union unique update values view when where with`, "i")],
    ["number", NUMBER],
  ],
  json: [
    ["property", DOUBLE + String.raw`(?=\s*:)`],
    ["string", DOUBLE],
    ["keyword", ...words("true false null")],
    ["number", "-?" + NUMBER],
  ],
  yaml: [
    ["comment", String.raw`(?<=^|\s)#.*`],
    ["property", String.raw`(?<=^[ \t]*(?:- +)?)[\w./-]+(?=:(?:\s|$))`],
    ["string", DOUBLE + "|" + String.raw`(?<=[:\-\[,] *)'[^'\n]*'`],
    ["keyword", ...words("true false null")],
    ["number", String.raw`(?<![\w.-])-?\d+(?:\.\d+)?(?![\w.-])`],
  ],
  html: [
    ["comment", String.raw`<!--[\s\S]*?(?:-->|$(?![\s\S]))`],
    ["tag", String.raw`<[/!]?[A-Za-z][\w:-]*|\/?>`],
    ["property", String.raw`(?<=\s)[\w:@-]+(?==)`],
    ["string", String.raw`(?<==)(?:"[^"]*"|'[^']*')`],
  ],
  css: [
    ["comment", BLOCK],
    ["string", DOUBLE + "|" + SINGLE],
    ["keyword", String.raw`@[\w-]+`],
    ["property", String.raw`(?<=(?:[{;]|^)\s*)[-a-zA-Z]+(?=\s*:[^{}]*?(?:;|\}|$))`],
    ["number", String.raw`(?<![\w#-])-?\d+(?:\.\d+)?(?:px|rem|em|vh|vw|ms|s|deg|fr|%)?(?![\w])`],
  ],
  nginx: [
    ["comment", String.raw`(?<=^|\s)#.*`],
    ["string", DOUBLE + "|" + SINGLE],
    ["variable", String.raw`\$\{?\w+\}?`],
    ["keyword", String.raw`(?<=(?:^|[;{}])[ \t]*)[A-Za-z_]\w*`], // each directive's name
    ["number", String.raw`(?<![\w.:/-])\d+[kKmMgGsShHdD]?(?![\w.:-])`],
  ],
  ini: [
    ["comment", String.raw`(?<=^|\s)[#;].*`],
    ["keyword", String.raw`(?<=^[ \t]*)\[\[?[^\]\n]*\]\]?`],
    ["property", String.raw`(?<=^[ \t]*(?:export +)?)[\w.-]+(?=[ \t]*=)`],
    ["string", DOUBLE + "|" + SINGLE],
    ["keyword", ...words("true false yes no on off null", "i")],
    ["number", String.raw`(?<![\w.:/-])-?\d+(?:\.\d+)?(?![\w.:-])`],
  ],
  dockerfile: [
    ["comment", String.raw`(?<=^[ \t]*)#.*`],
    ["keyword", String.raw`(?<=^[ \t]*)(?:FROM|RUN|CMD|LABEL|EXPOSE|ENV|ADD|COPY|ENTRYPOINT|VOLUME|USER|WORKDIR|ARG|ONBUILD|STOPSIGNAL|HEALTHCHECK|SHELL|MAINTAINER)\b`, "i"],
    ["string", DOUBLE + "|" + SINGLE],
    ["variable", String.raw`\$\{[^}\n]*\}|\$\w+`],
    ["flag", String.raw`(?<=\s)--?[A-Za-z][\w-]*`],
    ["number", String.raw`(?<![\w.:/-])\d+(?![\w.:-])`],
  ],
};

// The languages a box can be set to, in the order its menu lists them, with the names it shows.
const CODE_LANGUAGES = [
  ["shell", "Shell"], ["javascript", "JavaScript"], ["python", "Python"], ["sql", "SQL"], ["html", "HTML"], ["css", "CSS"],
  ["json", "JSON"], ["yaml", "YAML"], ["nginx", "Nginx"], ["ini", "INI / TOML / .env"], ["dockerfile", "Dockerfile"],
];

const OTHER_NAMES = {
  shell: "bash sh zsh console terminal cmd command commands",
  javascript: "js jsx ts tsx typescript mjs node",
  python: "py python3",
  sql: "mysql postgres postgresql sqlite",
  json: "jsonc",
  yaml: "yml",
  html: "xml svg vue",
  css: "scss",
  nginx: "nginxconf",
  ini: "toml conf cfg env dotenv properties systemd gitconfig editorconfig",
  dockerfile: "docker containerfile",
};
const NAMES = new Map(Object.keys(LANGUAGES).flatMap((language) =>
  [language, ...(OTHER_NAMES[language]?.split(" ") || [])].map((name) => [name, language])));

const RULES = Object.fromEntries(Object.entries(LANGUAGES).map(([language, rules]) =>
  [language, rules.map(([kind, pattern, flags = ""]) => [kind, new RegExp(pattern, "my" + flags)])]));

const COMMANDS = /^(?:\$ |#!.*sh\b|(?:sudo|git|gh|docker|kubectl|helm|npm|npx|yarn|pnpm|node|pip3?|python3?|apt|apt-get|brew|dnf|cd|ls|cat|grep|find|curl|wget|ssh|scp|rsync|chmod|chown|mkdir|rm|cp|mv|echo|export|systemctl|journalctl|make|terraform|aws|gcloud|az|supabase)(?=\s|$))/;

// For a box with no language named: what its first line, comments aside, looks like.
function guessLanguage(code) {
  const text = code.trim();
  if (/^[[{]/.test(text)) {
    try { JSON.parse(text); return "json"; } catch { /* something else */ }
  }
  const first = text.split("\n").find((line) => line.trim() && !/^\s*#(?!!)/.test(line))?.trim() || "";
  if (COMMANDS.test(first)) return "shell";
  if (/^(?:select\s|insert into\s|update \S+ set\s|delete from\s|create (?:table|index|view)\s|alter table\s)/i.test(first)) return "sql";
  if (/^(?:FROM|ARG) +\S/.test(first)) return "dockerfile";
  if (/^(?:server|http|events|upstream|location\b.*|map\b.*)[ \t]*\{$/.test(first)) return "nginx";
  if (/^\[\[?[\w .-]+(?:"[^"]*")?\]\]?$/.test(first)) return "ini";
  if (/^<(?:!doctype|!--|[a-z][\w-]*[\s/>])/i.test(first)) return "html";
  return null;
}

const MOST = 20000; // characters; longer boxes stay plain, so typing in them stays quick

// The language a box's name stands for ("bash" is "shell"), or "" if it is not one it knows.
const languageOf = (name) => NAMES.get(name.trim().toLowerCase()) || "";

// The coloured pieces, in order: [{ kind, from, to }].
function highlightCode(language, code) {
  const name = language.trim().toLowerCase();
  const rules = code.length > MOST ? null : RULES[name ? NAMES.get(name) : guessLanguage(code)];
  const found = [];
  if (!rules) return found;
  const word = /\w+|[\s\S]/y;
  for (let at = 0; at < code.length;) {
    let end = 0;
    for (const [kind, pattern] of rules) {
      pattern.lastIndex = at;
      if (!pattern.test(code) || pattern.lastIndex === at) continue;
      end = pattern.lastIndex;
      found.push({ kind, from: at, to: end });
      break;
    }
    if (!end) {
      word.lastIndex = at;
      word.test(code);
      end = word.lastIndex;
    }
    at = end;
  }
  return found;
}
