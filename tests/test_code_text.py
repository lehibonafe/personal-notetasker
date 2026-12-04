import unittest

from firefox import ROOT, shared_page

# Note text -> blocks, written as "L:" for a line (code in [brackets]) and "C(language):" for a box.
CASES = [
    ("", ["L:"]),
    ("Run `npm ci` or ``npm test``", ["L:Run [npm ci] or [npm test]"]),
    ("```js\nlet a = `x`;\n```\nafter", ["C(js):let a = `x`;", "L:after"]),
    ("```one\nliner```", ["C(one):liner"]),
    ("```quick```", ["C():quick"]),
    ("a ```x``` b", ["L:a ", "C():x", "L: b"]),
    ("open ``` then `x`", ["L:open ``` then `x`"]),
    ("`x` then ``` open", ["L:[x] then ``` open"]),
    ("````\n```\n````", ["C():```"]),
    ("```\n\n```", ["C():"]),
    ("\n\n```\na\n```\n", ["L:", "L:", "C():a", "L:"]),
    ("# One\n## Two\n### Three\n#### Four\n#hash", ["L<# >:One", "L<## >:Two", "L<### >:Three", "L:#### Four", "L:#hash"]),
    ("- a\n* `b`\n  - c\n-d\n- ", ["L<- >:a", "L<* >:[b]", "L<  - >:c", "L:-d", "L<- >:"]),
    ("1. a\n12. b\n  3. c\n1.d\n2027. e", ["L<1. >:a", "L<12. >:b", "L<  3. >:c", "L:1.d", "L:2027. e"]),
    ("```\n# x\n- y\n```", ["C():# x\n- y"]),
    ("```\n# x\n- y", ["L:```", "L:# x", "L:- y"]),
    ("see [Docs](https://a.b/c_(d)?e=1), ok", ["L:see {Docs|https://a.b/c_(d)?e=1}, ok"]),
    ("[a](ftp://x) [b](javascript:x) [ ](https://x) [](https://x)", ["L:[a](ftp://x) [b](javascript:x) [ ](https://x) [](https://x)"]),
    ("[a](https://x)[b](https://x)", ["L:{a|https://x}[b](https://x)"]),
    ("`[a](https://x)`\n```\n[a](https://x)", ["L:[[a](https://x)]", "L:```", "L:[a](https://x)"]),
    ("a {red}b c{/red} {blue}d{/blue}", ["L:a <red b c> <blue d>"]),
    ("# {red}a{/red}\n- {Pink}b{/Pink}", ["L<# >:<red a>", "L<- >:<pink b>"]),
    ("{red}a{/blue} {red}{/red} {teal}b{/teal}", ["L:{red}a{/blue} {red}{/red} {teal}b{/teal}"]),
    ("{red}a `b` [c](https://x) d{/red}", ["L:<red a >[b]<red  >{c|https://x}<red  d>"]),
    ("{red}a {blue}b{/blue}{/red}", ["L:{red}a <blue b>{/red}"]),
    ("`{red}a{/red}`\n```\n{red}b{/red}\n```", ["L:[{red}a{/red}]", "C():{red}b{/red}"]),
    ("a {file:x1} b\n- {file:y}", ["L:a (file x1) b", "L<- >:(file y)"]),
    ("{red}a {file:x} b{/red} `{file:x}` {file:}", ["L:<red a >(file x)<red  b> [{file:x}] {file:}"]),
    ("```\n{file:x} `y`", ["L:```", "L:(file x) `y`"]),
    ("**a** _b_ **_c_** _d **e**_", ["L:<b a> <i b> <b,i c> <i d ><b,i e>"]),
    ("{red}**a**{/red} **{blue}b{/blue}**", ["L:<red,b a> <blue,b b>"]),
    ("snake_case_name __init__ 2 * 3 * 4 ** x** _ y_ a_b_", ["L:snake_case_name __init__ 2 * 3 * 4 ** x** _ y_ a_b_"]),
    ("**`a`** _[b](https://x)_ **{file:p}**", ["L:**[a]** _{b|https://x}_ **(file p)**"]),
    ("- [ ] a\n  * [x] b\n- [X] c\n-[ ] d\n- [] e\n1. [ ] f", ["L<- [ ] >:a", "L<  * [x] >:b", "L<- [X] >:c", "L:-[ ] d", "L<- >:[] e", "L<1. >:[ ] f"]),
    ("a ```x``` - b", ["L:a ", "C():x", "L< - >:b"]),
]

SHOW = """
const show = (blocks) => blocks.map((b) => b.type === "code"
  ? `C(${b.language}):${b.text}`
  : "L" + (b.prefix ? `<${b.prefix}>` : "") + ":" + b.parts.map((p) => p.code ? `[${p.text}]` : p.href ? `{${p.text}|${p.href}}` : p.file ? `(file ${p.file})` : p.bold || p.italic ? `<${[p.colour, p.bold && "b", p.italic && "i"].filter(Boolean).join(",")} ${p.text}>` : p.colour ? `<${p.colour} ${p.text}>` : p.text).join(""));
"""

RANDOM = """
let seed = 7;
const below = (n) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n; };
const word = (letters, longest) => Array.from({ length: below(longest + 1) }, () => letters[below(letters.length)]).join("");
"""


class CodeText(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.page.open("/tests/blank.html")
        self.page.js((ROOT / "code-text.js").read_text()
                     + "\nObject.assign(window, { parseBody, serializeBody, insideOpenFence, plainText, urlsIn, findFences });")

    def test_parse(self):
        for text, expected in CASES:
            with self.subTest(text):
                self.assertEqual(self.page.js(SHOW + "return show(parseBody(arguments[0]))", text), expected)

    def test_tidied_form(self):
        for text, expected in [("``a``", "`a`"), ("```quick```", "```\nquick\n```"),
                               ("````\n```\n````", "````\n```\n````"), ("a ```x``` b", "a \n```\nx\n```\n b")]:
            with self.subTest(text):
                self.assertEqual(self.page.js("return serializeBody(parseBody(arguments[0]))", text), expected)

    def test_text_without_backticks_is_exact(self):
        for text in ["", "\n", "\n\na\n\n", "\tx  y   ", "<b>hi</b> &amp; 😀é", "  \n \t\n",
                     "[a](https://x)[b](https://x) [c](HTTP://x/(y)) [[d](https://x)](e) !", "#  two spaces\n*  x\n1. \n01. y\n\t- tab"]:
            with self.subTest(text):
                self.assertEqual(self.page.js("return serializeBody(parseBody(arguments[0]))", text), text)

    def test_inside_open_fence(self):
        for text, expected in [("", False), ("x\n```js\na", True), ("```a```", False), ("````\n```", True),
                               ("````\nx\n````\n", False), ("```a``` ```b", True)]:
            with self.subTest(text):
                self.assertEqual(self.page.js("return insideOpenFence(arguments[0])", text), expected)

    def test_plain_text(self):
        for text, expected in [("# Plan\n- milk\n  2. eggs", "Plan\nmilk\neggs"),
                               ("````js\nx\n````", "x\n"), ("```\na```", "a"), ("Run `a` now", "Run a now"),
                               ("- [Docs](https://x.y) https://z", "Docs https://z"),
                               ("- {red}a {/red}{blue}b{/blue} `c`", "a b c"),
                               ("- [ ] **a** _b_ {file:x}", "a b ")]:
            with self.subTest(text):
                self.assertEqual(self.page.js("return plainText(arguments[0])", text), expected)

    def test_urls_in_text(self):
        for text, expected in [("see https://a.b/c.", ["https://a.b/c"]), ("(http://a.b/c_(d))", ["http://a.b/c_(d)"]),
                               ("https:// http x.com", []), ("https://a, https://b!", ["https://a", "https://b"])]:
            with self.subTest(text):
                self.assertEqual(self.page.js("return urlsIn(arguments[0]).map((u) => u.url)", text), expected)

    def test_random_links_survive(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const bits = ["[", "]", "(", ")", "](https://x", "[a](https://x)", "https://y", "`", " ", "b", "\\n", "- "];
            for (let i = 0; i < 5000; i++) {
              const before = Array.from({ length: below(12) }, () => bits[below(bits.length)]).join("");
              const after = serializeBody(parseBody(before));
              const bare = (s) => s.replace(/[`\\n]/g, "");
              if (bare(before) !== bare(after) || serializeBody(parseBody(after)) !== after) return [before, after];
            }
            return null;"""))

    def test_random_coloured_text_survives(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const bits = ["{red}", "{/red}", "{blue}", "{/blue}", "{red}a{/red}", "[a](https://x)", "`", " ", "b", "\\n", "- "];
            for (let i = 0; i < 5000; i++) {
              const before = Array.from({ length: below(12) }, () => bits[below(bits.length)]).join("");
              const after = serializeBody(parseBody(before));
              const again = serializeBody(parseBody(after));
              const letters = (s) => s.replace(/\\{\\/?(red|blue)\\}|[`\\n]/g, "");
              if (letters(before) !== letters(after) || again !== after) return [before, after, again];
            }
            return null;"""))

    def test_colouring_never_changes_the_words(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const shown = (parts) => parts.map((p) => p.text).join("");
            for (let i = 0; i < 5000; i++) {
              const parts = Array.from({ length: 1 + below(5) }, () =>
                ({ text: word("ab` {}", 5) || "a", code: false, colour: [undefined, "red", "blue"][below(3)] }));
              const without = parts.map((p) => ({ ...p, colour: undefined }));
              const read = (list) => parseBody(serializeBody([{ type: "line", prefix: "", parts: list }]));
              if (findFences(shown(parts)).boxes.length || findFences(shown(parts)).open >= 0) continue;
              // Read back as written, or as it would be without colours; never with a colour's name showing.
              if (![shown(parts), shown(read(without)[0].parts)].includes(shown(read(parts)[0].parts))) return [parts, read(parts)];
            }
            return null;"""))

    def test_random_bold_and_italic_text_survives(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const bits = ["**", "_", "*", "a", "b", " ", "`", "{red}", "{/red}", "\\n", "- [ ] ", "**a**", "_b_"];
            for (let i = 0; i < 5000; i++) {
              const before = Array.from({ length: below(12) }, () => bits[below(bits.length)]).join("");
              const after = serializeBody(parseBody(before));
              const again = serializeBody(parseBody(after));
              const letters = (s) => s.replace(/\\{\\/?red\\}|[`\\n*_]/g, "");
              if (letters(before) !== letters(after) || again !== after) return [before, after, again];
            }
            return null;"""))

    def test_bold_and_italic_never_change_the_words(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const shown = (parts) => parts.map((p) => p.text).join("");
            for (let i = 0; i < 5000; i++) {
              // A plain letter first, so the line never starts as a list item.
              const parts = [{ text: "x", code: false }, ...Array.from({ length: 1 + below(5) }, () => ({ text: word("ab_* {}", 4) || "a", code: false,
                colour: [undefined, "red"][below(2)], bold: below(2) === 1, italic: below(2) === 1 }))];
              if (findFences(shown(parts)).boxes.length || findFences(shown(parts)).open >= 0) continue;
              const read = parseBody(serializeBody([{ type: "line", prefix: "", parts }]))[0].parts;
              const plain = parseBody(serializeBody([{ type: "line", prefix: "", parts: parts.map((p) => ({ text: p.text, code: false })) }]))[0].parts;
              if (![shown(parts), shown(plain)].includes(shown(read))) return [parts, read];
            }
            return null;"""))

    def test_random_blocks_survive(self):
        self.assertIsNone(self.page.js(RANDOM + """
            for (let i = 0; i < 5000; i++) {
              const blocks = Array.from({ length: 1 + below(5) }, () => {
                if (below(2)) return { type: "code", language: ["", "js"][below(2)], text: word("ab`\\n ", 12) };
                const text = word("ab \\t<", 6);
                const prefix = ["", "# ", "### ", "- ", "    * ", "7. ", "  12. "][below(7)];
                return { type: "line", prefix, parts: text ? [{ text, code: false }] : [] };
              });
              const text = serializeBody(blocks);
              if (JSON.stringify(parseBody(text)) !== JSON.stringify(blocks)) return [blocks, text, parseBody(text)];
            }
            return null;"""))

    def test_random_text_survives(self):
        self.assertIsNone(self.page.js(RANDOM + """
            const letters = (s) => s.replace(/[`\\n]/g, "");
            for (let i = 0; i < 5000; i++) {
              const before = word("ab``\\n# -1.", 24);
              const after = serializeBody(parseBody(before));
              const again = serializeBody(parseBody(after));
              if (again !== after || letters(before) !== letters(after)) return [before, after, again];
            }
            return null;"""))
