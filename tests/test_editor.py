import unittest

from firefox import BACKSPACE, CTRL, DOWN, END, ENTER, HOME, LEFT, RIGHT, SHIFT, TAB, UP, shared_page

OPEN_NOTE = """
editor.show("1", arguments[0], arguments[1] || false);
changes.length = 0;
editor.focus();
const at = arguments[2];
if (at !== null) editor.view.dispatch(editor.view.state.tr.setSelection(
  at === "end" ? PM.Selection.atEnd(editor.view.state.doc) : PM.TextSelection.create(editor.view.state.doc, at)));
"""


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.page = shared_page()
        self.page.open("/tests/editor.html")

    def note(self, text="", read_only=False, at="end"):
        self.page.js(OPEN_NOTE, text, read_only, at)

    def saved(self):
        return self.page.js("return changes.length ? changes[changes.length - 1] : null")

    def all(self, selector):
        return self.page.js("return [...document.querySelectorAll('#body ' + arguments[0])].map((n) => n.textContent)", selector)

    def inline(self):
        return self.all(".code-inline")

    def boxes(self):
        return self.all(".code-block pre")

    def caret_after(self, text):
        """Puts the cursor straight after the first place this text appears."""
        self.page.js("""
            let at = -1;
            editor.view.state.doc.descendants((node, pos) => {
              const i = node.isText && at < 0 ? node.text.indexOf(arguments[0]) : -1;
              if (i >= 0) at = pos + i + arguments[0].length;
            });
            editor.focus();
            editor.view.dispatch(editor.view.state.tr.setSelection(PM.TextSelection.create(editor.view.state.doc, at)));
            """, text)


class Formatting(EditorTest):
    def test_inline_on_enter(self):
        self.note()
        self.page.type("Run `git pull`" + ENTER)
        self.assertEqual(self.inline(), ["git pull"])
        self.assertEqual(self.saved(), "Run `git pull`\n")

    def test_double_backticks_on_enter(self):
        self.note()
        self.page.type("``git pull``" + ENTER)
        self.assertEqual(self.inline(), ["git pull"])

    def test_typing_after_enter_is_plain(self):
        self.note()
        self.page.type("`a`" + ENTER + "b")
        self.assertEqual(self.inline(), ["a"])
        self.assertEqual(self.saved(), "`a`\nb")

    def test_not_before_enter(self):
        self.note()
        self.page.type("`a` b")
        self.assertEqual(self.inline(), [])
        self.assertEqual(self.saved(), "`a` b")

    def test_box_on_enter(self):
        self.note()
        self.page.type("```js" + ENTER + "a" + ENTER + "```")
        self.assertEqual(self.boxes(), [])
        self.page.type(ENTER)
        self.assertEqual(self.boxes(), ["a"])
        self.page.type("z")
        self.assertEqual(self.saved(), "```js\na\n```\nz")

    def test_box_has_a_copy_button_and_no_bar(self):
        self.note("```js\na\n```")
        self.assertEqual(self.all(".code-bar"), [])
        self.assertEqual(self.page.js("return document.querySelectorAll('#body .code-block .copy-code').length"), 1)

    def test_box_language_menu(self):
        self.note("```bash\na\n```")
        menu = "document.querySelector('#body .code-block select.code-language')"
        self.assertEqual(self.page.js(f"return {menu}.value"), "shell", "a name it knows shows as its language")
        options = self.page.js(f"return [...{menu}.options].map((o) => o.value)")
        self.assertEqual(options[0], "", "Auto comes first")
        for language in ("nginx", "ini", "dockerfile", "yaml", "json"):
            self.assertIn(language, options)
        choose = f"const m = {menu}; m.value = arguments[0]; m.dispatchEvent(new Event('change', {{ bubbles: true }}))"
        self.page.js(choose, "nginx")
        self.assertEqual(self.saved(), "```nginx\na\n```")
        self.assertEqual(self.boxes(), ["a"])
        self.page.js(choose, "")
        self.assertEqual(self.saved(), "```\na\n```")

    def test_box_language_menu_keeps_an_unknown_name(self):
        self.note("```cobol\na\n```")
        self.assertEqual(self.page.js("return document.querySelector('#body select.code-language').value"), "cobol")

    def test_box_language_menu_is_off_when_read_only(self):
        self.note("```\na\n```", read_only=True)
        self.assertTrue(self.page.js("return document.querySelector('#body select.code-language').disabled"))

    def test_box_copy_button_shows_on_hover(self):
        self.note("```\na\n```\nafter")
        visibility = "return getComputedStyle(document.querySelector('#body .copy-code')).visibility"
        self.assertEqual(self.page.js(visibility), "hidden")
        self.page.click("#body pre")
        self.page.wait(visibility + " === 'visible'")

    def test_copy_buttons_look_alike_and_turn_green(self):
        self.note("run `git pull` now\n```\na\n```")
        self.page.js("document.head.append(Object.assign(document.createElement('style'), { textContent: '* { transition: none !important }' }))")
        done = self.page.js("""const probe = document.body.appendChild(document.createElement("i"));
            probe.style.color = "var(--done)"; const done = getComputedStyle(probe).color; probe.remove(); return done""")
        looks = []
        for button in ("copy-code", "copy-inline"):
            if button == "copy-inline":
                self.page.move(*self.page.js("const r = document.querySelector('#body .code-inline').getBoundingClientRect(); return [r.x + 5, r.y + 5]"))
            self.page.click("#body ." + button)
            self.page.wait(f"return document.querySelector('#body .{button}').title === 'Copied'")
            looks.append(self.page.js("""const s = getComputedStyle(document.querySelector("#body ." + arguments[0]));
                return [s.width, s.height, s.color, s.borderTopLeftRadius]""", button))
        self.assertEqual(looks[0], looks[1])
        self.assertEqual(looks[0][:3], ["28px", "28px", done])

    def test_open_fence_stays_plain(self):
        self.note()
        self.page.type("```" + ENTER + "`x`" + ENTER)
        self.assertEqual(self.inline() + self.boxes(), [])
        self.assertEqual(self.saved(), "```\n`x`\n")

    def test_undo_brings_backticks_back(self):
        self.note()
        self.page.type("`a`" + ENTER)
        self.assertEqual(self.inline(), ["a"])
        self.page.press(CTRL, "z")
        self.assertEqual(self.inline(), [])
        self.assertIn("`a`", self.all("p"))

    def test_undo_after_more_typing_keeps_the_code(self):
        self.note()
        self.page.type("`a`" + ENTER + "b")
        self.page.press(CTRL, "z")
        self.assertEqual(self.inline(), ["a"])

    def test_leaving_the_text_formats(self):
        self.note()
        self.page.type("`a`")
        self.page.click("#other")
        self.assertEqual(self.inline(), ["a"])

    def test_window_blur_does_not_format(self):
        self.note()
        self.page.type("`a`")
        self.page.js("editor.view.dom.dispatchEvent(new FocusEvent('blur'))")
        self.assertEqual(self.inline(), [])
        self.page.type("b")
        self.assertEqual(self.saved(), "`a`b")


class Showing(EditorTest):
    def test_opening_formats_but_never_saves(self):
        self.note("``a``")
        self.assertEqual(self.inline(), ["a"])
        self.page.click("#other")
        self.assertEqual(self.page.js("return [changes, editor.text()]"), [[], "``a``"])

    def test_old_text_survives_an_edit(self):
        self.note("\tx  y <b>hi</b> 😀\n\n``a``\nend")
        self.page.type("!")
        self.assertEqual(self.saved(), "\tx  y <b>hi</b> 😀\n\n`a`\nend!")

    def test_spaces_typed_are_kept(self):
        self.note("a  b")
        self.page.type("  c ")
        self.assertEqual(self.saved(), "a  b  c ")

    def test_same_text_keeps_cursor(self):
        self.note("hello", at=3)
        self.page.js("editor.show('1', 'hello', false)")
        self.page.type("X")
        self.assertEqual(self.saved(), "heXllo")

    def test_saved_text_shown_again_keeps_cursor_and_undo(self):
        self.note("hello", at=3)
        self.page.type("X")
        self.page.js("editor.show('1', editor.text(), false)")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "hello")

    def test_changed_text_replaces(self):
        self.note("hello", at=3)
        self.page.js("editor.show('1', 'other `a`', false)")
        self.assertEqual(self.all("p"), ["other a"])
        self.assertEqual(self.page.js("return changes"), [])

    def test_undo_does_not_reach_another_note(self):
        self.note("first")
        self.page.type("!")
        self.page.js("editor.show('2', 'second', false); editor.focus()")
        self.page.press(CTRL, "z")
        self.assertEqual(self.page.js("return editor.text()"), "second")

    def test_read_only(self):
        self.note("hello `a`", read_only=True)
        self.page.click("#body .code-inline")
        self.page.type("X" + ENTER + BACKSPACE)
        self.assertEqual(self.page.js("return [changes, editor.text()]"), [[], "hello `a`"])

    def test_placeholder(self):
        shown = "return getComputedStyle(document.querySelector('#body p'), '::before').content"
        self.note("")
        self.assertEqual(self.page.js(shown), '"Start writing"')
        self.page.type("a")
        self.assertIn(self.page.js(shown), ("none", "normal"))

    def test_described_for_screen_readers(self):
        self.note("`a`")
        self.assertEqual(self.page.js("""const e = editor.view.dom, c = document.querySelector('#body .code-inline');
            return [e.getAttribute('role'), e.getAttribute('aria-multiline'), e.getAttribute('aria-label'), c.spellcheck]"""),
            ["textbox", "true", "Note", False])


class HeadingsAndLists(EditorTest):
    def kinds(self):
        """Each line as [tag, marker shown, text]."""
        return self.page.js("""return [...editor.view.dom.children].map((n) =>
            [n.tagName.toLowerCase(), n.dataset.marker || "", n.textContent])""")

    def types(self, text, saved):
        self.page.type(text)
        self.assertEqual(self.saved(), saved)

    def test_headings_on_space(self):
        for prefix, tag in [("# ", "h2"), ("## ", "h3"), ("### ", "h4")]:
            with self.subTest(prefix):
                self.note()
                self.types(prefix + "Plan", prefix + "Plan")
                self.assertEqual(self.kinds(), [[tag, "", "Plan"]])

    def test_bullet_on_space(self):
        for prefix in ("- ", "* "):
            with self.subTest(prefix):
                self.note()
                self.types(prefix + "milk", prefix + "milk")
                self.assertEqual(self.kinds(), [["p", "•", "milk"]])

    def test_number_on_space(self):
        self.note()
        self.types("1. milk", "1. milk")
        self.assertEqual(self.kinds(), [["p", "1.", "milk"]])

    def test_before_existing_text(self):
        self.note("milk", at=1)
        self.types("- ", "- milk")
        self.assertEqual(self.kinds(), [["p", "•", "milk"]])

    def test_only_at_line_start(self):
        self.note("a ")
        self.types("- b", "a - b")
        self.assertEqual(self.kinds(), [["p", "", "a - b"]])

    def test_nothing_after_open_fence(self):
        self.note()
        self.page.type("```" + ENTER + "# a" + ENTER + "- b" + ENTER)
        self.assertEqual([k[:2] for k in self.kinds()], [["p", ""]] * 4)
        self.page.type("```" + ENTER)
        self.assertEqual(self.boxes(), ["# a\n- b"])

    def test_nothing_inside_box(self):
        self.note("```\n\n```", at=1)
        self.page.type("- a")
        self.assertEqual(self.boxes(), ["- a"])

    def test_enter_continues_bullets(self):
        self.note()
        self.types("- a" + ENTER + "b", "- a\n- b")

    def test_enter_continues_numbers(self):
        self.note()
        self.types("1. a" + ENTER + "b" + ENTER + "c", "1. a\n2. b\n3. c")

    def test_enter_in_empty_item_ends_list(self):
        self.note()
        self.types("- a" + ENTER + ENTER + "b", "- a\nb")

    def test_code_in_item_formats_on_enter(self):
        self.note()
        self.types("- run `a`" + ENTER + "b", "- run `a`\n- b")
        self.assertEqual(self.inline(), ["a"])

    def test_plain_line_after_heading(self):
        self.note()
        self.types("# a" + ENTER + "b", "# a\nb")

    def test_enter_at_start_of_heading_adds_line_above(self):
        self.note("# a", at=1)
        self.types(ENTER, "\n# a")

    def test_enter_splits_heading(self):
        self.note("# ab", at=2)
        self.types(ENTER, "# a\nb")

    def test_tab_moves_item_in_and_shift_tab_out(self):
        self.note("- a\n- b")
        self.types(TAB, "- a\n  - b")
        self.page.press(SHIFT, TAB)
        self.assertEqual(self.saved(), "- a\n- b")

    def test_tab_numbers_restart_inside_and_continue_outside(self):
        self.note("1. a\n2. b")
        self.types(TAB, "1. a\n  1. b")
        self.types(ENTER + "c", "1. a\n  1. b\n  2. c")
        self.page.press(SHIFT, TAB)
        self.assertEqual(self.saved(), "1. a\n  1. b\n2. c")

    def test_item_can_only_be_one_deeper_than_the_one_above(self):
        self.note("- a\n- b")
        self.types(TAB + "!", "- a\n  - b!")
        self.page.js("document.activeElement.addEventListener('keydown', (e) => { window.kept = e.defaultPrevented; })")
        self.page.type(TAB)
        self.assertEqual(self.saved(), "- a\n  - b!")

    def test_tab_leaves_ordinary_text(self):
        self.note("a")
        self.page.type(TAB)
        self.assertFalse(self.page.js("return editor.view.hasFocus()"))

    def test_backspace_at_start_makes_ordinary_text(self):
        for text, at in [("- a", 1), ("# a", 1), ("2. a", 1)]:
            with self.subTest(text):
                self.note(text, at=at)
                self.types(BACKSPACE, "a")

    def test_undo_brings_typed_characters_back(self):
        self.note()
        self.page.type("- ")
        self.assertEqual(self.kinds(), [["p", "•", ""]])
        self.page.press(CTRL, "z")
        self.assertEqual(self.kinds(), [["p", "", "- "]])

    def test_numbers_stay_in_order(self):
        self.note("1. a\n2. b\n3. c", at=2)
        self.types(ENTER + "x", "1. a\n2. x\n3. b\n4. c")

    def test_numbers_close_up_after_delete(self):
        self.note("1. a\n2. b\n3. c")
        self.caret_after("b")
        self.types(BACKSPACE * 3, "1. a\n2. c")

    def test_numbers_still_start_at_one_after_deleting_the_first(self):
        self.note("1. a\n2. b\n3. c", at=2)
        self.page.js("""const { tr, doc } = editor.view.state;
            editor.view.dispatch(tr.delete(0, doc.firstChild.nodeSize));""")
        self.assertEqual(self.saved(), "1. b\n2. c")

    def test_list_can_start_at_another_number(self):
        self.note()
        self.types("5. a" + ENTER + "b", "5. a\n6. b")

    def test_other_lists_keep_their_numbers(self):
        for text in ("1. a\n1. b\n\nend", "1. a\n1. b\nend"):
            with self.subTest(text):
                self.note(text)
                self.types("!", text + "!")

    def test_undo_restores_numbers(self):
        self.note("1. a\n2. b", at=2)
        self.page.type(ENTER)
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "1. a\n2. b")
        self.page.press(CTRL, "y")
        self.assertEqual(self.saved(), "1. a\n2. \n3. b")

    def test_opening_shows_lists_without_saving(self):
        self.note("# T\n- a\n  1. b")
        self.assertEqual(self.kinds(), [["h2", "", "T"], ["p", "•", "a"], ["p", "1.", "b"]])
        self.page.click("#other")
        self.assertEqual(self.page.js("return changes"), [])

    def test_nested_items_sit_further_right(self):
        self.note("- a\n  - b")
        left = self.page.js("""return [...editor.view.dom.children].map((p) => {
            const r = document.createRange(); r.selectNodeContents(p); return r.getBoundingClientRect().left; })""")
        self.assertGreater(left[1], left[0] + 10)


class EditingCode(EditorTest):
    def test_type_inside_box(self):
        self.note("```js\nab\n```")
        self.page.click("#body .code-block pre")
        self.page.type("X")
        self.assertRegex(self.saved(), r"^```js\n(?=.*X)[abX]{3}\n```\n$")
        self.assertNotIn("`", self.page.js("return editor.view.dom.textContent"))

    def test_enter_inside_box_adds_line(self):
        self.note("```\nab\n```", at=2)
        self.page.type(ENTER)
        self.assertEqual(self.boxes(), ["a\nb"])

    def test_down_leaves_last_line_of_box(self):
        self.note("```\na\nb\n```\nend", at=4)
        self.page.type(DOWN + "X")
        self.assertIn("X", self.all("p")[0])

    def test_click_below_box_leaves_it(self):
        self.note("```\na\n```", at=1)
        self.page.click("#body", 100, 400)
        self.page.type("X")
        self.assertEqual(self.saved(), "```\na\n```\nX")

    def test_up_from_first_box_adds_line(self):
        self.note("```\na\n```", at=1)
        self.page.type(UP + "t")
        self.assertEqual(self.saved(), "t\n```\na\n```\n")

    def test_up_inside_box_moves_up(self):
        self.note("```\na\nb\n```", at=4)
        self.page.type(UP + "X")
        self.assertEqual(self.boxes(), ["aX\nb"])

    def test_up_from_box_reaches_line_above(self):
        self.note("t\n```\na\n```", at=4)
        self.page.type(UP + "X")
        self.assertIn("X", self.all("p")[0])
        self.assertEqual(len(self.all("p")), 2)

    def test_backspace_at_start_unformats_box(self):
        self.note("x\n```\na\nb\n```\ny", at=4)
        self.page.type(BACKSPACE)
        self.assertEqual(self.saved(), "x\na\nb\ny")
        self.page.type("Z")
        self.assertEqual(self.saved(), "x\nZa\nb\ny")

    def test_fence_typed_in_box_survives(self):
        self.note("```\na\n```", at=2)
        self.page.type(ENTER + "```" + ENTER + "b")
        text = self.saved()
        self.page.js("editor.show('2', arguments[0], false)", text)
        self.assertEqual(self.boxes(), ["a\n```\nb"])

    def test_typing_at_end_extends_inline(self):
        self.note("x `git pul`")
        self.page.type("l")
        self.assertEqual(self.saved(), "x `git pull`")

    def test_right_steps_out_of_inline(self):
        self.note("`a`")
        self.page.type(RIGHT + "b")
        self.assertEqual(self.saved(), "`a`b")

    def test_left_steps_out_at_line_start(self):
        self.note("`a`", at=1)
        self.page.type(LEFT + "b")
        self.assertEqual(self.saved(), "b`a`")

    def test_ctrl_e_unformats_inline(self):
        self.note("x `abc` y")
        self.caret_after("ab")
        self.page.press(CTRL, "e")
        self.assertEqual(self.saved(), "x abc y")

    def test_backtick_ignored_in_inline(self):
        self.note("`ab`", at=2)
        self.page.type("`")
        self.assertEqual(self.page.js("return editor.text()"), "`ab`")

    def test_second_code_can_follow_on_the_same_line(self):
        self.note("`a`")
        self.page.type(RIGHT + " `b`" + ENTER)
        self.assertEqual(self.inline(), ["a", "b"])

    def test_select_all_delete(self):
        for text in ("a\n```\nb\n```\nc", "```\nb\n```", "# h\n- a"):
            with self.subTest(text):
                self.note(text)
                self.page.press(CTRL, "a")
                self.page.type(BACKSPACE)
                self.assertEqual(self.saved(), "")
                self.page.type("hi")
                self.assertEqual(self.saved(), "hi")


class CopyAndPaste(EditorTest):
    def pasted_elsewhere(self):
        """What a real Ctrl+V puts in an ordinary text box."""
        self.page.js("document.getElementById('target').value = ''")
        self.page.click("#target")
        self.page.press(CTRL, "v")
        return self.page.js("return document.getElementById('target').value")

    def put_on_clipboard(self, text):
        self.page.js("const t = document.getElementById('target'); t.value = arguments[0]; t.focus(); t.select()", text)
        self.page.press(CTRL, "c")

    def paste(self, text, html=None):
        return self.page.js("""
            const event = new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: new DataTransfer() });
            event.clipboardData.setData("text/plain", arguments[0]);
            if (arguments[1]) event.clipboardData.setData("text/html", arguments[1]);
            editor.view.dom.dispatchEvent(event);
            return event.defaultPrevented;""", text, html)

    def test_copy_box(self):
        self.note("```js\nlet a = `x`;\n  b();\n```")
        self.page.click("#body .copy-code")
        self.page.wait("return document.querySelector('#body .copy-code').title === 'Copied'")
        self.assertEqual(self.pasted_elsewhere(), "let a = `x`;\n  b();")

    def test_copy_after_editing_the_box(self):
        self.note("```\na\n```", at=2)
        self.page.type("b")
        self.page.click("#body .copy-code")
        self.page.wait("return document.querySelector('#body .copy-code').title === 'Copied'")
        self.assertEqual(self.pasted_elsewhere(), "ab")

    def test_copy_inline_icon(self):
        self.note("run `git pull` now")
        self.assertEqual(self.page.js("return getComputedStyle(document.querySelector('#body .copy-inline')).visibility"), "hidden")
        box = self.page.js("const r = document.querySelector('#body .code-inline').getBoundingClientRect(); return [r.x + 5, r.y + 5]")
        self.page.move(*box)
        self.page.wait("return getComputedStyle(document.querySelector('#body .copy-inline')).visibility === 'visible'")
        self.page.click("#body .copy-inline")
        self.page.wait("return document.querySelector('#body .copy-inline').title === 'Copied'")
        self.assertEqual(self.pasted_elsewhere(), "git pull")

    def test_icon_shows_when_cursor_is_in_code(self):
        self.note("run `git pull` now")
        self.caret_after("git")
        self.assertEqual(self.page.js("return getComputedStyle(document.querySelector('#body .copy-inline')).visibility"), "visible")

    def test_copy_works_when_read_only(self):
        self.note("```\na\n```", read_only=True)
        self.page.click("#body .copy-code")
        self.page.wait("return document.querySelector('#body .copy-code').title === 'Copied'")
        self.assertEqual(self.pasted_elsewhere(), "a")

    def test_icon_does_not_move_text(self):
        after = """const p = document.querySelector('#body p'), r = document.createRange();
            r.selectNodeContents(p.lastChild); return r.getBoundingClientRect().left"""
        self.note("run `git pull` now")
        before = self.page.js(after)
        self.caret_after("git")
        self.assertEqual(self.page.js(after), before)
        self.page.js("document.head.append(Object.assign(document.createElement('style'), { textContent: '.copy-spot { display: none !important }' }))")
        self.assertAlmostEqual(self.page.js(after), before, delta=0.5)

    def test_clicking_inline_edits(self):
        self.put_on_clipboard("before")
        self.note("run `git pull` now")
        self.page.click("#body .code-inline")
        self.page.type("X")
        self.assertRegex(self.saved(), r"^run `(?=.*X)[gitpulX ]+` now$")
        self.assertEqual(self.pasted_elsewhere(), "before")

    def copy_range(self, start, end):
        self.page.js("""editor.focus(); editor.view.dispatch(editor.view.state.tr.setSelection(
            PM.TextSelection.create(editor.view.state.doc, arguments[0], arguments[1])))""", start, end)
        self.page.press(CTRL, "c")
        return self.pasted_elsewhere()

    def test_copy_selection_in_code(self):
        self.note("x `abc` y\n```\ndef\n```")
        self.assertEqual(self.copy_range(3, 5), "ab")
        self.assertEqual(self.copy_range(10, 12), "de")

    def test_copy_wide_selection(self):
        self.note("# T\n- x `a` y\n```js\nb\n```\nend")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "c")
        self.assertEqual(self.pasted_elsewhere(), "# T\n- x `a` y\n```js\nb\n```\nend")

    def test_copy_part_of_list_leaves_out_first_marker(self):
        self.note("- abc\n- def")
        self.assertEqual(self.copy_range(2, 8), "bc\n- de")

    def test_cut(self):
        self.note("a `b` c")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "x")
        self.assertEqual(self.saved(), "")
        self.assertEqual(self.pasted_elsewhere(), "a `b` c")

    def test_paste_is_plain_text(self):
        self.note("x")
        self.assertTrue(self.paste("bold", "<b>bold</b><h2>head</h2><ul><li>item</li></ul>"))
        self.assertEqual(self.saved(), "xbold")

    def test_paste_with_real_keys(self):
        self.put_on_clipboard("one\ntwo")
        self.note("a  b", at=3)
        self.page.press(CTRL, "v")
        self.assertEqual(self.saved(), "a one\ntwo b")
        self.page.type("!")
        self.assertEqual(self.saved(), "a one\ntwo! b")

    def test_paste_formats_finished_code(self):
        self.note()
        self.paste("run `a`\r\n```js\r\nb\r\n```")
        self.assertEqual((self.inline(), self.boxes()), (["a"], ["b"]))
        self.page.type("z")
        self.assertEqual(self.saved(), "run `a`\n```js\nb\n```\nz")

    def test_paste_formats_lists(self):
        self.note()
        self.paste("# T\n- a\n  - b")
        self.assertEqual(self.saved(), "# T\n- a\n  - b")
        self.assertEqual(self.page.js("return document.querySelectorAll('#body h2, #body .item').length"), 3)

    def test_paste_marker_in_middle_of_line_is_text(self):
        self.note("a ")
        self.paste("- b")
        self.assertEqual(self.saved(), "a - b")
        self.assertEqual(self.page.js("return document.querySelectorAll('#body .item').length"), 0)

    def test_paste_keeps_list_marker_of_the_line(self):
        self.note("- a")
        self.paste("b")
        self.assertEqual(self.saved(), "- ab")

    def test_paste_after_open_fence_stays_plain(self):
        self.note("```\n")
        self.paste("# `x`\n- y")
        self.assertEqual(self.inline() + self.all("h2") + self.all(".item"), [])
        self.page.type(ENTER + "```" + ENTER)
        self.assertEqual(self.boxes(), ["# `x`\n- y"])

    def test_paste_in_inline(self):
        self.note("`xy`", at=2)
        self.paste("a`b\nc")
        self.assertEqual(self.saved(), "`xab cy`")

    def test_paste_in_box_is_exact(self):
        self.note("```\nxy\n```", at=2)
        self.paste("a`b`\n\t# c\r\n```")
        self.assertEqual(self.boxes(), ["xa`b`\n\t# c\n```y"])

    def test_paste_replaces_selection(self):
        self.note("one\ntwo\nthree")
        self.page.press(CTRL, "a")
        self.paste("new")
        self.assertEqual(self.saved(), "new")

    def test_undo_takes_back_only_the_paste(self):
        self.note()
        self.page.type("ab")
        self.paste("cd")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "ab")

    def test_app_can_take_paste(self):
        self.note("x")
        self.page.js("window.takePaste = true")
        self.paste("y")
        self.assertEqual(self.page.js("return changes"), [])

    def put_files(self, *files):
        self.page.js("editor.insertFiles(editor.holdSpot(), arguments[0])", [{"id": i, "large": large} for i, large in files])

    def test_files_go_where_the_cursor_is(self):
        for text, after, files, expected in [
            ("ab", "a", [("p", True)], "a\n{file:p}\nb"),
            ("ab", "a", [("p", False)], "a{file:p}b"),
            ("ab", "ab", [("p", True), ("q", True)], "ab\n{file:p}\n{file:q}\n"),
            ("- ab\n- c", "a", [("p", True)], "- a{file:p}b\n- c"),
            ("# ab", "a", [("p", True)], "# a\n{file:p}\nb"),
            ("```\nab\n```\nc", "a", [("p", True)], "```\nab\n```\n{file:p}\n\nc"),
            ("`ab`", "a", [("p", False)], "`a`{file:p}`b`"),
        ]:
            with self.subTest(text=text, files=files):
                self.note(text)
                self.caret_after(after)
                self.put_files(*files)
                self.assertEqual(self.saved(), expected)
                self.page.press(CTRL, "z")
                self.assertEqual(self.saved(), text)

    def test_file_survives_typing_around_it(self):
        self.note("{file:p}", at=1)
        self.page.type("- ")
        self.assertEqual(self.saved(), "- {file:p}")
        self.note("{file:p}")
        self.page.type("- a `b`" + ENTER)
        self.assertEqual(self.saved(), "{file:p}- a `b`\n")

    def test_colouring_leaves_files_alone(self):
        self.note("a {file:p} b")
        self.page.press(CTRL, "a")
        self.page.js("editor.setColour('red')")
        self.assertEqual(self.saved(), "{red}a {/red}{file:p}{red} b{/red}")

    def test_link_pasted_over_a_file_keeps_no_name(self):
        self.note("a {file:p}")
        self.page.press(CTRL, "a")
        self.paste("https://x.y")
        self.assertEqual(self.saved(), "https://x.y")

    def test_copied_file_is_its_name_elsewhere_and_itself_here(self):
        self.note("a {file:p} b")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "c")
        self.page.click("#target")
        self.page.press(CTRL, "v")
        self.assertEqual(self.page.js("return document.querySelector('#target').value"), "a p.png b")
        self.note("")
        self.page.press(CTRL, "v")
        self.assertEqual(self.saved(), "a {file:p} b")

    def test_selected_file_opens_with_enter_and_is_cut_whole(self):
        self.note("{file:p}b", at=1)
        self.page.press(RIGHT)
        self.page.press(ENTER)
        self.assertEqual(self.page.js("return [window.opened, changes.length]"), ["p", 0])
        self.page.press(CTRL, "x")
        self.assertEqual(self.saved(), "b")
        self.page.press(END)
        self.page.press(CTRL, "v")
        self.assertEqual(self.saved(), "b{file:p}")

    def test_file_drop_is_left_to_app(self):
        self.note("x")
        self.assertEqual(self.page.js("""
            let reached = false;
            window.addEventListener("drop", () => { reached = true; }, { once: true });
            const data = new DataTransfer();
            data.items.add(new File(["hi"], "a.txt", { type: "text/plain" }));
            data.setData("text/plain", "nope");
            const box = document.querySelector("#body p").getBoundingClientRect();
            editor.view.dom.dispatchEvent(new DragEvent("drop",
              { bubbles: true, cancelable: true, dataTransfer: data, clientX: box.x + 2, clientY: box.y + 2 }));
            return [reached, changes];"""), [True, []])

    def links(self):
        """Text and address of each link shown."""
        return self.page.js("return [...document.querySelectorAll('#body .link')].map((n) => [n.textContent, n.title])")

    def box_shown(self):
        return self.page.js("const b = document.querySelector('.link-box'); return Boolean(b) && !b.hidden")

    def test_pasted_link_is_coloured_and_can_be_named(self):
        self.note("see ")
        self.paste("https://a.b/c?d=1")
        self.assertEqual(self.links(), [["https://a.b/c?d=1", "https://a.b/c?d=1"]])
        self.assertEqual(self.saved(), "see https://a.b/c?d=1")
        self.assertTrue(self.box_shown())
        self.page.click(".link-box input")
        self.page.type("Docs" + ENTER)
        self.assertEqual(self.links(), [["Docs", "https://a.b/c?d=1"]])
        self.assertFalse(self.box_shown())
        self.page.type(" ok")
        self.assertEqual(self.saved(), "see [Docs](https://a.b/c?d=1) ok")
        self.page.press(CTRL, "z")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "see https://a.b/c?d=1")

    def test_typing_on_after_a_link_closes_the_box(self):
        self.note()
        self.paste("https://a.b")
        self.page.type(" x")
        self.assertFalse(self.box_shown())
        self.assertEqual(self.saved(), "https://a.b x")

    def test_tab_reaches_the_name_and_leaving_it_saves(self):
        self.note()
        self.paste("https://a.b/x_(y")
        self.page.type(TAB + "[Bug] `x`")
        self.page.click("#target")
        self.assertEqual(self.saved(), "[(Bug) 'x'](https://a.b/x_%28y)")
        self.assertEqual(self.links(), [["(Bug) 'x'", "https://a.b/x_%28y"]])
        self.assertFalse(self.box_shown())

    def test_click_link_to_rename_open_or_unname(self):
        self.note("a [Docs](https://a.b) c")
        self.page.click("#body .link")
        self.assertEqual(self.page.js("return [document.querySelector('.link-box input').value, document.querySelector('.link-box a').href]"), ["Docs", "https://a.b/"])
        self.page.click(".link-box input")
        self.page.press(CTRL, "a")
        self.page.type(BACKSPACE + ENTER)
        self.assertEqual(self.saved(), "a https://a.b c")
        self.assertFalse(self.box_shown())

    def test_escape_keeps_the_link_as_it_was(self):
        self.note("[Docs](https://a.b)")
        self.page.click("#body .link")
        self.page.click(".link-box input")
        self.page.type("zzz\ue00c")
        self.assertFalse(self.box_shown())
        self.assertEqual((self.saved(), self.links()), (None, [["Docs", "https://a.b"]]))

    def test_read_only_link_can_only_be_opened(self):
        self.note("[Docs](https://a.b)", read_only=True)
        self.page.click("#body .link")
        self.assertTrue(self.box_shown())
        self.assertEqual(self.page.js("return [document.querySelector('.link-box form').hidden, document.querySelector('.link-box a').rel]"), [True, "noopener noreferrer"])

    def test_paste_link_over_words_names_it(self):
        self.note("see docs now")
        self.caret_after("see docs")
        self.page.js("const s = editor.view.state; editor.view.dispatch(s.tr.setSelection(PM.TextSelection.create(s.doc, 5, 9)))")
        self.paste("https://a.b")
        self.assertEqual(self.saved(), "see [docs](https://a.b) now")

    def test_paste_link_over_link_replaces_it(self):
        self.note("https://old")
        self.page.press(CTRL, "a")
        self.paste("https://new")
        self.assertEqual(self.saved(), "https://new")

    def test_typed_named_link_forms_on_enter(self):
        self.note()
        self.page.type("[Docs](https://a.b)" + ENTER)
        self.assertEqual(self.links(), [["Docs", "https://a.b"]])
        self.assertEqual(self.saved(), "[Docs](https://a.b)\n")

    def test_typing_in_a_name_keeps_it_a_link(self):
        self.note("[Docs](https://a.b)")
        self.caret_after("Do")
        self.page.type("]x`")
        self.assertEqual(self.saved(), "[Doxcs](https://a.b)")

    def test_no_links_in_code(self):
        self.note("`https://a`\n```\nhttps://b\n```")
        self.assertEqual(self.links(), [])
        self.caret_after("https://b")
        self.paste("https://c")
        self.assertFalse(self.box_shown())
        self.assertEqual(self.boxes(), ["https://bhttps://c"])

    def test_dropped_text_is_plain(self):
        self.note("xy")
        self.page.js("""
            const data = new DataTransfer();
            data.setData("text/plain", "new");
            data.setData("text/html", "<h2>new</h2>");
            const box = document.querySelector("#body p").getBoundingClientRect();
            editor.view.dom.dispatchEvent(new DragEvent("drop",
              { bubbles: true, cancelable: true, dataTransfer: data, clientX: box.x + 1, clientY: box.y + 5 }));""")
        self.assertEqual(self.saved(), "newxy")

    def test_large_paste(self):
        log = "\n".join(f"{i} GET /notes/{i} `200` - took {i % 90} ms" for i in range(5000))
        self.note()
        self.paste(log)
        self.assertEqual(self.saved(), log)
        self.page.js("""window.took = null;
            addEventListener("keydown", () => { const t = performance.now(), n = changes.length;
              const check = () => changes.length > n ? (window.took = performance.now() - t) : setTimeout(check); check(); }, { once: true })""")
        self.page.type("x")
        took = self.page.wait("return window.took")
        print(f"\n[one keystroke in a 5,000-line note: {took:.0f} ms]")
        self.assertLess(took, 200)


class Colours(EditorTest):
    def select(self, text):
        self.caret_after(text)
        self.page.js("""const s = editor.view.state, to = s.selection.from;
            editor.view.dispatch(s.tr.setSelection(PM.TextSelection.create(s.doc, to - arguments[0].length, to)))""", text)

    def colour(self, name):
        return self.page.js("const done = editor.setColour(arguments[0]); editor.focus(); return done", name)

    def test_colour_change_and_clear(self):
        self.note("one two three")
        self.select("two")
        self.assertTrue(self.colour("red"))
        self.assertEqual((self.saved(), self.all(".colour-red")), ("one {red}two{/red} three", ["two"]))
        self.assertEqual(self.page.js("return editor.colour()"), "red")
        self.colour("blue")
        self.assertEqual(self.saved(), "one {blue}two{/blue} three")
        self.colour(None)
        self.assertEqual(self.saved(), "one two three")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "one {blue}two{/blue} three")

    def test_choose_then_type_until_enter(self):
        self.note("a ")
        self.colour("green")
        self.page.type("b" + ENTER + "c")
        self.assertEqual(self.saved(), "a {green}b{/green}\nc")

    def test_stop_colour_while_typing(self):
        self.note("{red}a{/red}")
        self.colour(None)
        self.page.type("b")
        self.assertEqual(self.saved(), "{red}a{/red}b")

    def test_list_started_in_colour(self):
        self.note()
        self.colour("red")
        self.page.type("- a")
        self.assertEqual(self.saved(), "- {red}a{/red}")

    def test_several_lines_leave_code_and_links(self):
        self.note("# a\n- b `c` [d](https://x)\n```\ne\n```\nf")
        self.page.press(CTRL, "a")
        self.assertTrue(self.colour("red"))
        self.assertEqual(self.saved(), "# {red}a{/red}\n- {red}b {/red}`c`{red} {/red}[d](https://x)\n```\ne\n```\n{red}f{/red}")

    def test_not_in_code_or_after_an_open_fence(self):
        for text, words in [("`abc`", "abc"), ("```\nabc\n```", "abc"), ("[abc](https://x)", "abc"), ("```\nabc", "abc")]:
            with self.subTest(text):
                self.note(text)
                self.select(words)
                self.assertFalse(self.colour("red"))
                self.assertIsNone(self.saved())

    def test_backticks_around_coloured_word(self):
        self.note("run {red}ls{/red}")
        self.caret_after("run ")
        self.page.type("`")
        self.caret_after("ls")
        self.page.type("`" + ENTER)
        self.assertEqual((self.inline(), self.saved()), (["ls"], "run `ls`\n"))

    def test_typed_form_is_read_on_enter(self):
        self.note()
        self.page.type("{red}a{/red}" + ENTER)
        self.assertEqual(self.all(".colour-red"), ["a"])

    def test_copy_is_plain_elsewhere_and_coloured_here(self):
        self.note("{red}abc{/red} d")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "c")
        self.page.click("#target")
        self.page.press(CTRL, "v")
        self.assertEqual(self.page.js("return document.getElementById('target').value"), "abc d")
        for text, expected in [("", "{red}abc{/red} d"), ("```\nx\n```", "```\nxabc d\n```\n")]:
            self.note(text)
            if text:
                self.caret_after("x")
            self.page.press(CTRL, "v")
            self.assertEqual(self.saved(), expected)


class BoldAndItalic(EditorTest):
    def test_keys_make_typing_bold_and_italic(self):
        self.note()
        self.page.type("a ")
        self.page.press(CTRL, "b")
        self.page.type("b")
        self.page.press(CTRL, "i")
        self.page.type("c")
        self.page.press(CTRL, "b")
        self.page.press(CTRL, "i")
        self.page.type(" d")
        self.assertEqual(self.saved(), "a **b****_c_** d")  # one pair around both would put _ inside a word
        self.assertEqual(self.all("strong"), ["bc"])  # c is inside the same bold, and italic too
        self.assertEqual(self.all("em"), ["c"])

    def test_selection_toggles(self):
        self.note("one two")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "b")
        self.assertEqual(self.saved(), "**one two**")
        self.page.press(CTRL, "b")
        self.assertEqual(self.saved(), "one two")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "**one two**")

    def test_typed_marks_become_bold_on_enter(self):
        self.note()
        self.page.type("**big** and _small_" + ENTER)
        self.assertEqual((self.all("strong"), self.all("em")), (["big"], ["small"]))
        self.assertEqual(self.saved(), "**big** and _small_\n")

    def test_code_and_links_stay_plain(self):
        self.note("`a`")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "b")
        self.assertEqual(self.saved(), None)
        self.assertEqual(self.page.js("return editor.toggle('bold')"), False)

    def test_italic_in_a_word_keeps_the_word(self):
        self.note("this")
        self.page.js("""const s = editor.view.state; editor.view.dispatch(s.tr.setSelection(PM.TextSelection.create(s.doc, 3, 5)))""")
        self.page.press(CTRL, "i")
        self.assertIsNone(self.saved(), "italic inside a word could not be saved, so the text stays as it was")

    def test_copied_elsewhere_without_marks(self):
        self.note("**a** _b_")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, "c")
        self.page.click("#target")
        self.page.press(CTRL, "v")
        self.assertEqual(self.page.js("return document.querySelector('#target').value"), "a b")


class Checklists(EditorTest):
    def boxes_shown(self):
        return self.page.js("return [...document.querySelectorAll('#body .check-box')].map((b) => b.getAttribute('aria-checked'))")

    def test_typing_makes_a_checklist(self):
        for typed in ["[] milk", "[ ] milk", "- [ ] milk", "* [] milk"]:
            with self.subTest(typed):
                self.note()
                self.page.type(typed + ENTER + "eggs")
                marker = "*" if typed.startswith("*") else "-"
                self.assertEqual(self.saved(), f"{marker} [ ] milk\n{marker} [ ] eggs")
                self.assertEqual(self.boxes_shown(), ["false", "false"])

    def test_ticking(self):
        self.note("- [ ] a\n- [ ] b", at=2)
        self.page.click("#body .check-box")
        self.assertEqual(self.saved(), "- [x] a\n- [ ] b")
        self.assertEqual(self.page.js("return document.querySelector('#body p').className"), "item check done")
        self.page.press(CTRL, ENTER)
        self.assertEqual(self.saved(), "- [ ] a\n- [ ] b")
        self.page.press(CTRL, "a")
        self.page.press(CTRL, ENTER)
        self.assertEqual(self.saved(), "- [x] a\n- [x] b")
        self.page.press(CTRL, "z")
        self.assertEqual(self.saved(), "- [ ] a\n- [ ] b")

    def test_enter_on_empty_item_and_tab(self):
        self.note("- [x] a")
        self.page.type(ENTER + TAB + "b" + ENTER + ENTER + "c")
        self.assertEqual(self.saved(), "- [x] a\n  - [ ] b\nc")

    def test_read_only_boxes_cannot_be_ticked(self):
        self.note("- [ ] a", read_only=True)
        self.page.click("#body .check-box")
        self.assertEqual((self.saved(), self.boxes_shown()), (None, ["false"]))

    def test_old_brackets_in_text_stay(self):
        self.note("1. [ ] a\n-[ ] b")
        self.assertEqual(self.boxes_shown(), [])
