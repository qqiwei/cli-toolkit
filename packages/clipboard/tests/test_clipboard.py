import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "clipboard"


class ClipboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.file = self.dir / "history.jsonl"
        self.copied = self.dir / "copied.txt"
        self.copy_script = self.dir / "fake-copy"
        self.copy_script.write_text(
            '#!/bin/sh\ncat > "$CLIP_OUT"\n', encoding="utf-8"
        )
        self.copy_script.chmod(0o755)
        self.paste_value = self.dir / "paste.txt"
        self.paste_value.write_text("", encoding="utf-8")
        self.paste_script = self.dir / "fake-paste"
        self.paste_script.write_text(
            '#!/bin/sh\ncat "$CLIP_PASTE_VALUE"\n', encoding="utf-8"
        )
        self.paste_script.chmod(0o755)

    def run_clip(self, *args, **kwargs):
        env = os.environ.copy()
        if kwargs.pop("history_file", True):
            env["CLIPBOARD_FILE"] = str(self.file)
        else:
            env.pop("CLIPBOARD_FILE", None)
        env["CLIPBOARD_COPY"] = str(self.copy_script)
        env["CLIPBOARD_PASTE"] = str(self.paste_script)
        env["CLIP_OUT"] = str(self.copied)
        env["CLIP_PASTE_VALUE"] = str(self.paste_value)
        env.update(kwargs.pop("env", {}))
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            capture_output=True,
            env=env,
            **kwargs,
        )

    def entries(self):
        try:
            raw = self.file.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        return [json.loads(line) for line in raw.splitlines() if line.strip()]

    def add(self, text):
        result = self.run_clip(text)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def fake_fzf(self, body):
        fake = self.dir / "fake-fzf"
        fake.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        fake.chmod(0o755)
        return {"CLIPBOARD_FZF": str(fake)}

    def staged_fzf(self, *stages):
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

    def isolated_env(self):
        return {
            "HOME": str(self.dir),
            "XDG_DATA_HOME": str(self.dir / "xdg"),
        }

    def default_history_path(self):
        if sys.platform == "darwin":
            base = self.dir / "Library" / "Application Support"
        else:
            base = self.dir / "xdg"
        return base / "clipboard" / "history.jsonl"

    def wait_for(self, predicate, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if predicate():
                return True
            time.sleep(0.05)
        return False

    def test_add_and_list(self):
        self.add("first")
        self.add("second")
        result = self.run_clip("-l")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["second", "first"])
        self.assertEqual(self.entries(), ["first", "second"])

    def test_multiline_entries_are_escaped_in_list(self):
        self.add("two\nlines")
        result = self.run_clip("-l")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [r"two\nlines"])
        self.assertEqual(self.entries(), ["two\nlines"])

    def test_add_copies_the_text(self):
        self.add("hello")
        self.assertEqual(self.copied.read_text(encoding="utf-8"), "hello")

    def test_duplicate_moves_to_newest(self):
        self.add("a")
        self.add("b")
        self.add("a")
        self.assertEqual(self.entries(), ["b", "a"])

    def test_capture_reads_the_current_clipboard(self):
        self.paste_value.write_text("from clipboard\nsecond line", encoding="utf-8")
        result = self.run_clip("-c")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries(), ["from clipboard\nsecond line"])

    def test_capture_empty_clipboard_fails(self):
        result = self.run_clip("-c")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing to capture", result.stderr)
        self.assertFalse(self.file.exists())

    def test_capture_mode_is_validated(self):
        result = self.run_clip("-c", "maybe")
        self.assertEqual(result.returncode, 2)
        self.assertIn("takes on, off, or state", result.stderr)

    def test_capture_state_reports_watcher(self):
        env = self.isolated_env()
        env["CLIPBOARD_POLL"] = "0.05"
        self.addCleanup(self.run_clip, "-c", "off", env=env)
        result = self.run_clip("-c", "state", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("watcher is stopped", result.stdout)
        result = self.run_clip("-c", "on", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_clip("-c", "state", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("watcher is running", result.stdout)
        self.assertIn("pid", result.stdout)
        result = self.run_clip("-c", "off", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_clip("-c", "state", env=env)
        self.assertIn("watcher is stopped", result.stdout)

    def test_capture_watcher_starts_and_stops(self):
        env = self.isolated_env()
        env["CLIPBOARD_POLL"] = "0.05"
        self.addCleanup(self.run_clip, "-c", "off", env=env)
        self.paste_value.write_text("one", encoding="utf-8")
        result = self.run_clip("-c", "on", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("watcher started", result.stderr)
        self.assertTrue(self.wait_for(lambda: "one" in self.entries()))
        self.paste_value.write_text("two", encoding="utf-8")
        self.assertTrue(self.wait_for(lambda: "two" in self.entries()))
        result = self.run_clip("-c", "off", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("watcher stopped", result.stderr)
        self.assertIn("one", self.entries())
        self.assertIn("two", self.entries())

    def test_default_pick_captures_and_copies(self):
        self.add("old")
        self.paste_value.write_text("current", encoding="utf-8")
        env = self.fake_fzf("printf '\\n'\nhead -n 1")
        result = self.run_clip(env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries(), ["old", "current"])
        self.assertEqual(self.copied.read_text(encoding="utf-8"), "current")

    def test_list_filters_by_literal_pattern(self):
        self.add("todo first")
        self.add("keep")
        self.add("todo second")
        result = self.run_clip("-l", "todo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(), ["todo second", "todo first"]
        )
        result = self.run_clip("-l", "missing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_delete_containing_removes_entries(self):
        self.add("todo one")
        self.add("keep")
        self.add("todo two")
        result = self.run_clip("-d", "todo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries(), ["keep"])

    def test_bulk_replace_replaces_every_occurrence(self):
        self.add("todo first\ntodo again")
        result = self.run_clip("-e", "todo", "done")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries(), ["done first\ndone again"])

    def test_bulk_replace_deduplicates(self):
        self.add("a")
        self.add("b")
        result = self.run_clip("-e", "b", "a")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries(), ["a"])

    def test_bulk_argument_validation(self):
        self.add("first")
        result = self.run_clip("-d", "")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not be empty", result.stderr)
        result = self.run_clip("-e", "A")
        self.assertEqual(result.returncode, 2)
        self.assertIn("OLD and NEW", result.stderr)
        result = self.run_clip("-d", "A", "B")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.entries(), ["first"])

    def test_interactive_delete_keeps_picking(self):
        self.add("first")
        self.add("second")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf '\\n'\n/usr/bin/tail -n 1",
            "exit 1",
        )
        result = self.run_clip("-d", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("history is now empty", result.stderr)

    def test_interactive_edit_updates_entry(self):
        self.add("first")
        self.add("second")
        env = self.staged_fzf(
            "printf '\\n'\nhead -n 1",
            "printf 'second edited\\n \\n'",
            "exit 1",
        )
        result = self.run_clip("-e", env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.entries(), ["first", "second edited"])

    def test_pick_exposes_ctrl_d_and_ctrl_e_bindings(self):
        self.add("first")
        args_file = self.dir / "args"
        env = self.fake_fzf(
            'printf "%s\\n" "$*" > "$FAKE_FZF_ARGS"\n'
            "printf '\\n'\n"
            "/usr/bin/head -n 1"
        )
        env["FAKE_FZF_ARGS"] = str(args_file)
        result = self.run_clip(env=env)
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
            ' > "$CLIPBOARD_FZF_STATE"\n'
            '  : > "$FAKE_FZF_DONE"\n'
            "  exit 1\n"
            "fi\n"
            "exit 1"
        )
        env["FAKE_FZF_DONE"] = str(done)
        result = self.run_clip(env=env)
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(self.entries(), ["first"])

    def test_path_prints_and_sets_path(self):
        result = self.run_clip("-p")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.file))
        env = self.isolated_env()
        self.run_clip("hello", history_file=False, env=env)
        source = self.default_history_path()
        dest = self.dir / "new" / "history.jsonl"
        result = self.run_clip("-p", str(dest), history_file=False, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(dest.resolve()))
        self.assertEqual(dest.read_text(encoding="utf-8").count("\n"), 1)
        config = source.parent / "path"
        self.assertEqual(config.read_text(encoding="utf-8").strip(), str(dest.resolve()))

    def test_version_help_and_dependencies(self):
        result = self.run_clip("-v")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout.strip(), r"^clipboard \S+")
        result = self.run_clip("-h")
        self.assertEqual(result.returncode, 0, result.stderr)
        for term in ("dependencies:", "fzf:", "clipboard:", "editor:"):
            self.assertIn(term, result.stdout)
        self.assertIn("-e, --edit [OLD NEW]", result.stdout)


if __name__ == "__main__":
    unittest.main()
