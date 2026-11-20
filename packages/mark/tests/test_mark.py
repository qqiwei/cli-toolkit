import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "mark"


class MarkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.file = self.dir / "marks.txt"

    def run_mark(self, *args, **kwargs):
        env = os.environ.copy()
        env["MARK_FILE"] = str(self.file)
        env.update(kwargs.pop("env", {}))
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            capture_output=True,
            env=env,
            **kwargs,
        )

    def add(self, *text):
        result = self.run_mark(*text)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def marks(self):
        return self.file.read_text(encoding="utf-8").splitlines()

    def test_add_and_list(self):
        self.add("buy milk")
        self.add("call", "alice")
        result = self.run_mark("-l")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), ["call alice", "buy milk"])
        self.assertEqual(self.marks(), ["buy milk", "call alice"])

    def test_duplicate_moves_to_newest(self):
        self.add("a")
        self.add("b")
        self.add("a")
        self.assertEqual(self.marks(), ["b", "a"])

    def test_multiline_argument_is_split(self):
        self.add("one\ntwo\n\nthree")
        self.assertEqual(self.marks(), ["one", "two", "three"])

    def test_blank_mark_is_rejected(self):
        result = self.run_mark("   ")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.file.exists())

    def test_list_without_marks_fails(self):
        result = self.run_mark("-l")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no marks yet", result.stderr)
        self.assertFalse(self.file.exists())

    def test_path_uses_env_override(self):
        result = self.run_mark("--path")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(self.file))
        self.assertFalse(self.file.exists())

    def test_file_mode_is_private(self):
        self.add("secret")
        mode = stat.S_IMODE(self.file.stat().st_mode)
        self.assertEqual(mode, 0o600)

    def fake_fzf(self, body):
        fake = self.dir / "fake-fzf"
        fake.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        fake.chmod(0o755)
        return {"MARK_FZF": str(fake)}

    def staged_fzf(self, *stages):
        """A fake fzf that runs a different body on each invocation."""
        body = (
            'n=$(cat "$FAKE_FZF_COUNT" 2>/dev/null || echo 0)\n'
            "n=$((n + 1))\n"
            'echo "$n" > "$FAKE_FZF_COUNT"\n'
            'case "$n" in\n'
            + "".join(f"{i}) {stage} ;;\n" for i, stage in enumerate(stages, 1))
            + "esac"
        )
        env = self.fake_fzf(body)
        env["FAKE_FZF_COUNT"] = str(self.dir / "calls")
        return env

    def test_delete_keeps_picking_until_esc(self):
        self.add("first")
        self.add("second")
        counter = self.dir / "calls"
        env = self.fake_fzf(
            'n=$(cat "$FAKE_FZF_COUNT" 2>/dev/null || echo 0)\n'
            'n=$((n + 1))\n'
            'echo "$n" > "$FAKE_FZF_COUNT"\n'
            '[ "$n" -gt 1 ] && exit 1\n'
            "printf '\\n'\n"
            "head -n 1"
        )
        env["FAKE_FZF_COUNT"] = str(counter)
        result = self.run_mark("-d", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first"])
        self.assertEqual(counter.read_text().strip(), "2")

    def test_delete_until_list_is_empty(self):
        self.add("first")
        self.add("second")
        env = self.fake_fzf("printf '\\n'\nhead -n 1")
        result = self.run_mark("-d", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), [])
        self.assertIn("deleted 2 mark(s)", result.stderr)

    def test_delete_esc_deletes_nothing(self):
        self.add("first")
        env = self.fake_fzf("exit 1")
        result = self.run_mark("-d", env=env)
        self.assertEqual(result.returncode, 130)
        self.assertEqual(self.marks(), ["first"])

    def test_pick_prints_selection(self):
        self.add("first")
        env = self.fake_fzf("printf '\\n'\n/usr/bin/head -n 1")
        env["PATH"] = ""  # no clipboard tool: the mark is just printed
        result = self.run_mark(env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "first\n")
        self.assertIn("no clipboard tool found", result.stderr)

    def test_modify_updates_selected_mark(self):
        self.add("first")
        self.add("second")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'second edited\\n \\n'",
        )
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        # "second" is picked (newest first) and edited in place.
        self.assertEqual(self.marks(), ["first", "second edited"])
        self.assertEqual((self.dir / "calls").read_text().strip(), "2")

    def test_modify_prefills_the_edit_prompt(self):
        self.add("first")
        args_file = self.dir / "args"
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            'printf "%s\\n" "$*" > "$FAKE_FZF_ARGS"\nprintf "first edited\\n \\n"',
        )
        env["FAKE_FZF_ARGS"] = str(args_file)
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--query=first", args_file.read_text())

    def test_modify_esc_at_picker_changes_nothing(self):
        self.add("first")
        env = self.fake_fzf("exit 1")
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 130)
        self.assertEqual(self.marks(), ["first"])

    def test_modify_esc_while_editing_changes_nothing(self):
        self.add("first")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "exit 1")
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 130)
        self.assertEqual(self.marks(), ["first"])

    def test_modify_rejects_blank_text(self):
        self.add("first")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "printf '\\n \\n'")
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 2)
        self.assertIn("empty mark", result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_modify_to_existing_mark_drops_the_duplicate(self):
        self.add("a")
        self.add("b")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "printf 'a\\n \\n'")
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["a"])

    def test_modify_unchanged_text_keeps_the_list(self):
        self.add("first")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "printf 'first\\n \\n'")
        result = self.run_mark("-m", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_text_and_flags_conflict(self):
        for flag in ("-l", "-d", "-m", "--modify", "--path"):
            result = self.run_mark("note", flag)
            self.assertEqual(result.returncode, 2)
            self.assertIn("use only one of", result.stderr)

    def test_escaped_dash_is_recorded(self):
        self.add("--", "-l")
        self.assertEqual(self.marks(), ["-l"])


if __name__ == "__main__":
    unittest.main()
