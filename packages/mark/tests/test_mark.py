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
        if kwargs.pop("mark_file", True):
            env["MARK_FILE"] = str(self.file)
        else:
            env.pop("MARK_FILE", None)
        env.update(kwargs.pop("env", {}))
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            capture_output=True,
            env=env,
            **kwargs,
        )

    def isolated_env(self):
        return {
            "HOME": str(self.dir),
            "XDG_DATA_HOME": str(self.dir / "xdg"),
        }

    def default_marks_path(self):
        if sys.platform == "darwin":
            base = self.dir / "Library" / "Application Support"
        else:
            base = self.dir / "xdg"
        return base / "mark" / "marks.txt"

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

    def test_list_filters_by_literal_pattern(self):
        self.add("todo first")
        self.add("keep")
        self.add("todo second")
        result = self.run_mark("-l", "todo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(), ["todo second", "todo first"]
        )

    def test_list_filter_is_literal(self):
        self.add("a.b")
        self.add("axb")
        result = self.run_mark("-l", "a.b")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["a.b"])

    def test_list_filter_without_a_match_is_empty_and_succeeds(self):
        self.add("first")
        result = self.run_mark("-l", "missing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_list_filter_argument_counts_are_validated(self):
        self.add("first")
        result = self.run_mark("-l", "A", "B")
        self.assertEqual(result.returncode, 2)
        self.assertIn("at most one PATTERN", result.stderr)
        result = self.run_mark("-l", "")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not be empty", result.stderr)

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
        for flag in ("-p", "--path"):
            result = self.run_mark(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), str(self.file))
        self.assertFalse(self.file.exists())

    def test_path_set_copies_and_persists(self):
        env = self.isolated_env()
        self.run_mark("hello", mark_file=False, env=env)
        source = self.default_marks_path()
        dest = self.dir / "new" / "marks.txt"
        result = self.run_mark("-p", str(dest), mark_file=False, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(dest.resolve()))
        self.assertEqual(dest.read_text(encoding="utf-8").splitlines(), ["hello"])
        config = source.parent / "path"
        self.assertEqual(config.read_text(encoding="utf-8").strip(), str(dest.resolve()))
        result = self.run_mark("-p", mark_file=False, env=env)
        self.assertEqual(result.stdout.strip(), str(dest.resolve()))

    def test_path_set_source_missing_creates_empty_file(self):
        env = self.isolated_env()
        dest = self.dir / "new" / "marks.txt"
        result = self.run_mark("-p", str(dest), mark_file=False, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(dest.exists())
        self.assertEqual(dest.read_text(encoding="utf-8"), "")
        config = self.default_marks_path().parent / "path"
        self.assertEqual(config.read_text(encoding="utf-8").strip(), str(dest.resolve()))

    def test_path_set_asks_before_overwriting_older_file(self):
        env = self.isolated_env()
        self.run_mark("hello", mark_file=False, env=env)
        source = self.default_marks_path()
        dest = self.dir / "dest.txt"
        dest.write_text("old\n", encoding="utf-8")
        old = source.stat().st_mtime_ns - 10**9
        os.utime(dest, ns=(old, old))
        result = self.run_mark(
            "-p", str(dest), mark_file=False, env=env, input="y\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("overwrite?", result.stderr)
        self.assertEqual(dest.read_text(encoding="utf-8").splitlines(), ["hello"])

    def test_path_set_can_decline_overwriting_older_file(self):
        env = self.isolated_env()
        self.run_mark("hello", mark_file=False, env=env)
        source = self.default_marks_path()
        dest = self.dir / "dest.txt"
        dest.write_text("old\n", encoding="utf-8")
        old = source.stat().st_mtime_ns - 10**9
        os.utime(dest, ns=(old, old))
        result = self.run_mark(
            "-p", str(dest), mark_file=False, env=env, input="n\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not changed", result.stderr)
        self.assertEqual(dest.read_text(encoding="utf-8"), "old\n")
        self.assertFalse((source.parent / "path").exists())

    def test_path_set_refuses_newer_destination(self):
        env = self.isolated_env()
        self.run_mark("hello", mark_file=False, env=env)
        source = self.default_marks_path()
        dest = self.dir / "dest.txt"
        dest.write_text("newer\n", encoding="utf-8")
        newer = source.stat().st_mtime_ns + 10**9
        os.utime(dest, ns=(newer, newer))
        result = self.run_mark("-p", str(dest), mark_file=False, env=env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("newer", result.stderr)
        self.assertEqual(dest.read_text(encoding="utf-8"), "newer\n")
        self.assertFalse((source.parent / "path").exists())

    def test_path_set_rejects_mark_file_override(self):
        result = self.run_mark("-p", str(self.dir / "other.txt"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("MARK_FILE is set", result.stderr)

    def test_version_short_and_long(self):
        for flag in ("-v", "--version"):
            result = self.run_mark(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertRegex(result.stdout.strip(), r"^mark \S+")

    def test_old_version_flag_is_rejected(self):
        result = self.run_mark("-V")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_help_shows_dependency_status(self):
        result = self.run_mark("-h")
        self.assertEqual(result.returncode, 0, result.stderr)
        for term in ("dependencies:", "fzf:", "clipboard:", "will try readline"):
            self.assertIn(term, result.stdout)
        self.assertIn("-l, --list [PATTERN]", result.stdout)
        self.assertIn("-d, --delete [PATTERN]", result.stdout)
        self.assertIn("-e, --edit [OLD NEW]", result.stdout)
        self.assertIn("-p, --path [PATH]", result.stdout)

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

    def test_pick_exposes_ctrl_d_and_ctrl_e_bindings(self):
        self.add("first")
        args_file = self.dir / "args"
        env = self.fake_fzf(
            'printf "%s\\n" "$*" > "$FAKE_FZF_ARGS"\n'
            "printf '\\n'\n"
            "/usr/bin/head -n 1"
        )
        env["FAKE_FZF_ARGS"] = str(args_file)
        env["PATH"] = ""  # no clipboard tool
        result = self.run_mark(env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        args = args_file.read_text()
        self.assertIn("--bind=ctrl-d:transform:", args)
        self.assertIn("--bind=ctrl-e:transform:", args)
        self.assertIn("keypress.py", args)

    def test_pick_ctrl_d_confirms_and_deletes(self):
        self.add("first")
        self.add("second")
        done = self.dir / "done"
        env = self.fake_fzf(
            'if [ ! -f "$FAKE_FZF_DONE" ]; then\n'
            '  printf \'%s\\n\' \'{"action":"delete","item":"second","confirmed":true}\''
            ' > "$MARK_FZF_STATE"\n'
            '  : > "$FAKE_FZF_DONE"\n'
            "  exit 1\n"
            "fi\n"
            "exit 1"
        )
        env["FAKE_FZF_DONE"] = str(done)
        result = self.run_mark(env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_pick_pending_action_without_confirmation_is_ignored(self):
        self.add("first")
        self.add("second")
        env = self.fake_fzf(
            'printf \'%s\\n\' \'{"action":"delete","item":"second","confirmed":false}\''
            ' > "$MARK_FZF_STATE"\n'
            "exit 1"
        )
        result = self.run_mark(env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first", "second"])

    def test_pick_ctrl_e_confirms_and_edits(self):
        self.add("first")
        self.add("second")
        done = self.dir / "done"
        env = self.staged_fzf(
            'if [ ! -f "$FAKE_FZF_DONE" ]; then\n'
            '  printf \'%s\\n\' \'{"action":"edit","item":"second","confirmed":true}\''
            ' > "$MARK_FZF_STATE"\n'
            '  : > "$FAKE_FZF_DONE"\n'
            "  exit 1\n"
            "fi\n"
            "exit 1",
            "printf 'second edited\\n \\n'",
            "exit 1",
        )
        env["FAKE_FZF_DONE"] = str(done)
        result = self.run_mark(env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first", "second edited"])

    def test_edit_updates_selected_mark(self):
        self.add("first")
        self.add("second")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'second edited\\n \\n'",
            "exit 1",
        )
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        # "second" is picked (newest first) and edited in place, then the
        # picker reopens instead of exiting.
        self.assertEqual(self.marks(), ["first", "second edited"])
        self.assertEqual((self.dir / "calls").read_text().strip(), "3")

    def test_edit_keeps_picking_until_esc(self):
        self.add("first")
        self.add("second")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'second edited\\n \\n'",
            "printf '\\n'\n/usr/bin/tail -n 1",
            "printf 'first edited\\n \\n'",
            "exit 1",
        )
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first edited", "second edited"])
        self.assertEqual((self.dir / "calls").read_text().strip(), "5")

    def test_edit_prefills_the_edit_prompt(self):
        self.add("first")
        args_file = self.dir / "args"
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            'printf "%s\\n" "$*" > "$FAKE_FZF_ARGS"\nprintf "first edited\\n \\n"',
            "exit 1",
        )
        env["FAKE_FZF_ARGS"] = str(args_file)
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertIn("--query=first", args_file.read_text())

    def test_edit_esc_at_picker_changes_nothing(self):
        self.add("first")
        env = self.fake_fzf("exit 1")
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130)
        self.assertEqual(self.marks(), ["first"])

    def test_edit_esc_while_editing_changes_nothing(self):
        self.add("first")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "exit 1")
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130)
        self.assertEqual(self.marks(), ["first"])

    def test_edit_rejects_blank_text(self):
        self.add("first")
        env = self.staged_fzf("printf '\\n'\nhead -n 1", "printf '\\n \\n'")
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 2)
        self.assertIn("empty mark", result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_edit_to_existing_mark_drops_the_duplicate(self):
        self.add("a")
        self.add("b")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'a\\n \\n'",
            "exit 1",
        )
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["a"])

    def test_edit_unchanged_text_keeps_the_list(self):
        self.add("first")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'first\\n \\n'",
            "exit 1",
        )
        result = self.run_mark("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_edit_replaces_in_all_marks(self):
        self.add("todo first")
        self.add("second todo")
        self.add("third")
        result = self.run_mark("-e", "todo", "done")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["done first", "second done", "third"])

    def test_edit_bulk_replaces_every_occurrence(self):
        self.add("aa bb aa")
        result = self.run_mark("-e", "aa", "z")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["z bb z"])

    def test_edit_bulk_to_empty_drops_empty_lines(self):
        self.add("remove me")
        self.add("keep")
        result = self.run_mark("-e", "remove me", "")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["keep"])

    def test_edit_bulk_deduplicates_replaced_text(self):
        self.add("a")
        self.add("b")
        result = self.run_mark("-e", "b", "a")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["a"])

    def test_delete_containing_removes_matching_lines(self):
        self.add("todo one")
        self.add("keep")
        self.add("todo two")
        result = self.run_mark("-d", "todo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["keep"])

    def test_delete_containing_is_literal(self):
        self.add("a.b")
        self.add("axb")
        result = self.run_mark("-d", "a.b")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["axb"])

    def test_bulk_without_a_match_changes_nothing(self):
        self.add("first")
        result = self.run_mark("-d", "missing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["first"])
        result = self.run_mark("-e", "missing", "other")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_bulk_empty_patterns_are_rejected(self):
        self.add("first")
        result = self.run_mark("-d", "")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not be empty", result.stderr)
        result = self.run_mark("-e", "", "x")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not be empty", result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_bulk_argument_counts_are_validated(self):
        self.add("first")
        result = self.run_mark("-e", "A")
        self.assertEqual(result.returncode, 2)
        self.assertIn("OLD and NEW", result.stderr)
        result = self.run_mark("-e", "A", "B", "C")
        self.assertEqual(result.returncode, 2)
        self.assertIn("OLD and NEW", result.stderr)
        result = self.run_mark("-d", "A", "B")
        self.assertEqual(result.returncode, 2)
        self.assertIn("at most one PATTERN", result.stderr)
        self.assertEqual(self.marks(), ["first"])

    def test_delete_and_edit_conflict(self):
        result = self.run_mark("-d", "-e")
        self.assertEqual(result.returncode, 2)
        self.assertIn("use only one of", result.stderr)

    def test_list_and_path_conflict_with_other_flags(self):
        for args in (("note", "--path"), ("-l", "-d"), ("-l", "-e")):
            result = self.run_mark(*args)
            self.assertEqual(result.returncode, 2)
            self.assertIn("cannot be combined", result.stderr)

    def test_escaped_dash_is_recorded(self):
        self.add("--", "-l")
        self.assertEqual(self.marks(), ["-l"])


if __name__ == "__main__":
    unittest.main()
