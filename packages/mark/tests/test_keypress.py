import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from mark_cli import keypress


class KeypressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state.json"

    def run_key(self, action, item, prompt="mark> ", label=None):
        env = {
            "MARK_FZF_STATE": str(self.state),
            "FZF_CURRENT_ITEM": item,
            "FZF_PROMPT": prompt,
        }
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env):
            with redirect_stdout(buf):
                rc = keypress.handle(action, label)
        return rc, buf.getvalue()

    def state_data(self):
        return keypress.read_state(self.state)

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
        self.assertNotIn("abort", output)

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
        self.assertEqual(output.strip(), "abort")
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
            self.assertEqual(keypress.handle("delete"), 1)


if __name__ == "__main__":
    unittest.main()
