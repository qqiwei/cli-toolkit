import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from mark_cli import picker


class KeypressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state.json"

    def run_key(self, action, item, prompt="mark> ", label=None):
        env = {
            "PICKER_FZF_STATE": str(self.state),
            "FZF_CURRENT_ITEM": item,
            "FZF_PROMPT": prompt,
        }
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env):
            with redirect_stdout(buf):
                rc = picker.handle(action, label)
        return rc, buf.getvalue()

    def state_data(self):
        return picker.read_state(self.state)

    def test_first_press_marks_pending(self):
        self.run_key("delete", "buy milk")
        state = self.state_data()
        self.assertEqual(state["action"], "delete")
        self.assertEqual(state["item"], "buy milk")
        self.assertFalse(state["confirmed"])

    def test_first_press_changes_prompt_and_header(self):
        rc, output = self.run_key("delete", "buy milk")
        self.assertEqual(rc, 0)
        self.assertIn("change-prompt(delete?> )", output)
        self.assertIn("transform-header:", output)
        self.assertIn("header delete", output)
        self.assertNotIn("accept", output)

    def test_header_shows_the_text_with_action_label(self):
        rc, output = self.run_key("header", "buy milk", label="delete")
        self.assertEqual(rc, 0)
        self.assertEqual(output.strip(), "delete> buy milk")

    def test_edit_header_uses_edit_label(self):
        rc, output = self.run_key("header", "buy milk", label="edit")
        self.assertEqual(rc, 0)
        self.assertEqual(output.strip(), "edit> buy milk")

    def test_second_press_on_same_item_confirms(self):
        self.run_key("delete", "buy milk")
        rc, output = self.run_key("delete", "buy milk", prompt="delete?> ")
        self.assertEqual(rc, 0)
        self.assertEqual(output.strip(), "accept")
        self.assertTrue(self.state_data()["confirmed"])

    def test_second_press_on_another_item_starts_over(self):
        self.run_key("delete", "buy milk")
        self.run_key("edit", "call mom", prompt="delete?> ")
        state = self.state_data()
        self.assertEqual(state["action"], "edit")
        self.assertEqual(state["item"], "call mom")
        self.assertFalse(state["confirmed"])

    def test_edit_has_its_own_prompt(self):
        rc, output = self.run_key("edit", "buy milk")
        self.assertEqual(rc, 0)
        self.assertIn("change-prompt(edit?> )", output)
        self.assertIn("header edit", output)
        self.assertEqual(self.state_data()["action"], "edit")

    def test_unknown_action_is_ignored(self):
        self.assertEqual(self.run_key("other", "buy milk")[0], 1)

    def test_missing_state_path_is_ignored(self):
        env = {"FZF_CURRENT_ITEM": "buy milk", "FZF_PROMPT": "mark> "}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(picker.handle("delete"), 1)


class InvertTest(unittest.TestCase):
    """Ctrl-V toggles fzf's ! (grep -v) prefix for the query."""

    def test_plain_words_are_negated(self):
        self.assertEqual(picker.invert_query("foo"), "!foo")
        self.assertEqual(picker.invert_query("foo bar"), "!foo !bar")

    def test_negated_words_are_restored(self):
        self.assertEqual(picker.invert_query("!foo"), "foo")
        self.assertEqual(picker.invert_query("!foo !bar"), "foo bar")

    def test_a_partly_negated_query_is_completed(self):
        self.assertEqual(picker.invert_query("!foo bar"), "!foo !bar")

    def test_empty_query_seeds_inverse_mode(self):
        self.assertEqual(picker.invert_query(""), "!")
        self.assertEqual(picker.invert_query("!"), "")

    def test_helper_prints_the_query_without_a_newline(self):
        buf = io.StringIO()
        with mock.patch.object(
            sys, "argv", ["picker.py", "invert", "foo bar"]
        ):
            with redirect_stdout(buf):
                rc = picker.main()
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), "!foo !bar")

    def test_helper_rejects_a_missing_query(self):
        with mock.patch.object(
            sys, "argv", ["picker.py", "invert"]
        ):
            self.assertEqual(picker.main(), 2)


class FocusTest(unittest.TestCase):
    """``select(focus=...)`` reopens fzf with the cursor on that row."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.args = self.dir / "args"
        self.fake = self.dir / "fake-fzf"
        self.fake.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$*" >> "$FAKE_ARGS"\n'
            'case "$1" in\n'
            "  --filter=*) printf 'b2\\nb1\\n' ;;\n"
            "  *) printf '\\n'\nprintf 'b2\\n' ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        self.fake.chmod(0o755)

    def select(self, **kwargs):
        env = {"FAKE_ARGS": str(self.args), "FAKE_FZF": str(self.fake)}
        kwargs.setdefault("items", ["first", "b1", "b2"])
        with mock.patch.dict(os.environ, env):
            return self.run_select(kwargs)

    def run_select(self, kwargs):
        return picker.select(
            kwargs.pop("items"),
            fzf_var="FAKE_FZF",
            prompt="mark> ",
            **kwargs,
        )

    def calls(self):
        return self.args.read_text().splitlines()

    def test_without_focus_the_cursor_starts_at_the_first_match(self):
        self.select()
        call = self.calls()[0]
        self.assertNotIn("start:pos", call)
        self.assertNotIn("--sync", call)

    def test_focus_places_the_cursor_on_that_row(self):
        result = self.select(focus="b2")
        call = self.calls()[0]
        self.assertIn("--sync", call)
        self.assertIn("--bind=start:pos(3)", call)
        self.assertEqual(result.choices, ["b2"])

    def test_focus_counts_the_rows_the_query_leaves(self):
        result = self.select(query="b", focus="b2")
        calls = self.calls()
        self.assertEqual(calls[0], "--filter=b")
        # The fake filter shows b2 first, so it is row 1 of the filtered view
        # even though it is row 3 of the whole list.
        self.assertIn("--bind=start:pos(1)", calls[1])
        self.assertEqual(result.choices, ["b2"])

    def test_focus_missing_from_the_filtered_view_is_ignored(self):
        self.select(query="b", focus="first")
        call = self.calls()[1]
        self.assertNotIn("start:pos", call)

    def test_focus_falls_back_when_fzf_lacks_the_pos_action(self):
        old = self.dir / "old-fzf"
        old.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$*" >> "$FAKE_ARGS"\n'
            'case "$*" in\n'
            "  *start:pos*)\n"
            '    echo "unknown action: pos(1)" >&2\n'
            "    exit 2 ;;\n"
            "esac\n"
            "printf '\\n'\nprintf 'first\\n'\n",
            encoding="utf-8",
        )
        old.chmod(0o755)
        with mock.patch.dict(
            os.environ, {"FAKE_ARGS": str(self.args), "FAKE_FZF": str(old)}
        ):
            result = picker.select(
                ["first"], fzf_var="FAKE_FZF", prompt="mark> ", focus="first"
            )
        self.assertEqual(result.choices, ["first"])
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        self.assertIn("start:pos(1)", calls[0])
        self.assertNotIn("start:pos", calls[1])

    def test_ctrl_v_is_bound_to_the_invert_helper(self):
        self.select()
        call = self.calls()[0]
        self.assertIn("--bind=ctrl-v:transform-query:", call)
        self.assertIn("picker.py invert {q}", call)

    def test_ctrl_v_is_dropped_when_fzf_lacks_transform_query(self):
        old = self.dir / "old-fzf"
        old.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$*" >> "$FAKE_ARGS"\n'
            'case "$*" in\n'
            "  *transform-query*)\n"
            '    echo "unknown action: transform-query" >&2\n'
            "    exit 2 ;;\n"
            "esac\n"
            "printf '\\n'\nprintf 'first\\n'\n",
            encoding="utf-8",
        )
        old.chmod(0o755)
        with mock.patch.dict(
            os.environ, {"FAKE_ARGS": str(self.args), "FAKE_FZF": str(old)}
        ):
            result = picker.select(
                ["first"], fzf_var="FAKE_FZF", prompt="mark> "
            )
        self.assertEqual(result.choices, ["first"])
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        self.assertIn("ctrl-v:transform-query", calls[0])
        self.assertNotIn("ctrl-v:transform-query", calls[1])


if __name__ == "__main__":
    unittest.main()
