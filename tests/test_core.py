import contextlib
import io
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomo import db, i18n, session, stats  # noqa: E402
from pomo.cli import parse_lookup_spec  # noqa: E402
from pomo.duration import DurationError, parse_duration  # noqa: E402


class DurationTest(unittest.TestCase):
    def test_plain_number_is_minutes(self):
        self.assertEqual(parse_duration("25"), 25)

    def test_units(self):
        self.assertEqual(parse_duration("90m"), 90)
        self.assertEqual(parse_duration("1.5h"), 90)
        self.assertEqual(parse_duration("1h30m"), 90)
        self.assertEqual(parse_duration("1h30"), 90)

    def test_rejects_garbage(self):
        for bad in ("", "abc", "0", "-5", "25x"):
            with self.assertRaises(DurationError):
                parse_duration(bad)


class LookupSpecTest(unittest.TestCase):
    def test_default_is_one_week(self):
        self.assertEqual(parse_lookup_spec(""), (7.0, False, False))

    def test_weeks_and_months(self):
        self.assertEqual(parse_lookup_spec("2w"), (14.0, False, False))
        self.assertEqual(parse_lookup_spec("1m"), (30.0, False, False))
        self.assertEqual(parse_lookup_spec("2"), (14.0, False, False))

    def test_state_flag(self):
        self.assertEqual(parse_lookup_spec("2,s"), (14.0, True, False))
        self.assertEqual(parse_lookup_spec("s"), (7.0, True, False))

    def test_unfinished_flag(self):
        self.assertEqual(parse_lookup_spec("2,s,f"), (14.0, True, True))
        self.assertEqual(parse_lookup_spec("f"), (7.0, False, True))

    def test_rejects_unknown_token(self):
        with self.assertRaises(ValueError):
            parse_lookup_spec("2,x")


class CompletionTest(unittest.TestCase):
    def test_state_values(self):
        from pomo import completion

        self.assertEqual(completion.complete_state("wo"), ["workday"])
        self.assertEqual(completion.complete_state(""), list(stats.VALID_STATES))

    def test_duration_values(self):
        from pomo import completion

        self.assertIn("90m", completion.complete_duration("9"))

    def test_lookup_values(self):
        from pomo import completion

        self.assertIn("2,s", completion.complete_lookup("2"))
        self.assertEqual(completion.complete_lookup("2,"), ["2,s", "2,f"])
        self.assertEqual(completion.complete_lookup("2,s,"), ["2,s,f"])

    def test_tags_and_marks_come_from_the_db(self):
        import os
        from unittest import mock

        from pomo import completion

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"POMO_DB": str(Path(tmp) / "c.db")}):
                conn = db.connect()
                db.insert_pomo(conn, 25, tag="study", mark="read")
                db.insert_pomo(conn, 25, tag="study", mark="write")
                db.insert_pomo(conn, 25, tag="coding", mark="refactor")
                conn.close()

                self.assertEqual(completion.complete_tag("st"), ["study"])
                self.assertEqual(completion.complete_mark("re"), ["read", "refactor"])

    def test_parser_actions_carry_completers(self):
        from pomo import cli, completion

        parser = cli.build_parser()
        actions = {action.dest: action for action in parser._actions}
        self.assertIs(actions["state"].completer, completion.complete_state)
        self.assertIs(actions["lookup"].completer, completion.complete_lookup)
        self.assertIs(actions["duration"].completer, completion.complete_duration)
        self.assertIs(actions["tag"].completer, completion.complete_tag)


class DaysTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_split_within_one_hour(self):
        start = datetime(2026, 3, 1, 10, 30)
        self.assertEqual(stats.split_minutes(start, 20), {("2026-03-01", 10): 20})

    def test_split_crossing_hours(self):
        start = datetime(2026, 3, 1, 10, 30)
        self.assertEqual(
            stats.split_minutes(start, 90),
            {("2026-03-01", 10): 30, ("2026-03-01", 11): 60},
        )

    def test_split_crossing_midnight(self):
        start = datetime(2026, 3, 1, 23, 30)
        self.assertEqual(
            stats.split_minutes(start, 60),
            {("2026-03-01", 23): 30, ("2026-03-02", 0): 30},
        )

    def test_update_days_is_incremental(self):
        db.insert_pomo(self.conn, 25, at=datetime.now().replace(hour=9, minute=0, second=0))
        row = self.conn.execute("SELECT id FROM pomos").fetchone()
        db.set_done(self.conn, row["id"])

        self.assertEqual(stats.update_days(self.conn), 1)
        self.assertEqual(stats.update_days(self.conn), 0)

        total = self.conn.execute("SELECT SUM(minutes) AS m FROM days").fetchone()["m"]
        self.assertEqual(total, 25)

    def test_running_pomo_is_counted_when_it_completes(self):
        at = datetime.now().replace(hour=9, minute=0, second=0)
        first = db.insert_pomo(self.conn, 25, at=at)
        db.set_done(self.conn, first["id"])
        self.assertEqual(stats.update_days(self.conn), 1)

        second = db.insert_pomo(self.conn, 30, at=at + timedelta(minutes=30))
        self.assertEqual(stats.update_days(self.conn), 0)
        db.set_done(self.conn, second["id"])
        self.assertEqual(stats.update_days(self.conn), 1)

        total = self.conn.execute("SELECT SUM(minutes) AS m FROM days").fetchone()["m"]
        self.assertEqual(total, 55)

    def test_state_grouping(self):
        _, _, stamp, _ = stats.set_state(self.conn, "workday")
        row = db.insert_pomo(self.conn, 25, tag="study", at=stamp)
        db.set_done(self.conn, row["id"])

        states = stats.load_states(self.conn)
        self.assertEqual(stats.state_at(states, stamp - timedelta(minutes=1)), "vacation")
        self.assertEqual(stats.state_at(states, stamp + timedelta(minutes=1)), "workday")

        rows = stats._summary_rows(self.conn, stamp - timedelta(days=1), by_state=True)
        self.assertEqual(rows, [("workday", 1, 25.0)])

    def test_invalid_state_rejected(self):
        with self.assertRaises(ValueError):
            stats.set_state(self.conn, "sleeping")

    def test_unfinished_records_are_not_in_summary(self):
        at = datetime.now().replace(hour=9, minute=0, second=0)
        done = db.insert_pomo(self.conn, 25, tag="finished", at=at)
        db.set_done(self.conn, done["id"])
        db.insert_pomo(self.conn, 25, tag="wip", at=at + timedelta(hours=1))

        start = at - timedelta(days=1)
        unfinished = stats.unfinished_rows(self.conn, start)
        self.assertEqual([r["tag"] for r in unfinished], ["wip"])

        summary = stats._summary_rows(self.conn, start, by_state=False)
        self.assertEqual(summary, [("finished", 1, 25.0)])

    def test_setting_same_state_writes_nothing(self):
        previous, state, stamp, recorded = stats.set_state(self.conn, "workday")
        self.assertTrue(recorded)

        before = self.conn.execute("SELECT COUNT(*) AS c FROM states").fetchone()["c"]
        previous, state, since, recorded = stats.set_state(self.conn, "workday")
        after = self.conn.execute("SELECT COUNT(*) AS c FROM states").fetchone()["c"]

        self.assertFalse(recorded)
        self.assertEqual(previous, "workday")
        self.assertEqual(state, "workday")
        self.assertEqual(since, stamp)
        self.assertEqual(before, after)

    def test_switches_in_the_same_second_are_all_recorded(self):
        stats.set_state(self.conn, "workday")
        stats.set_state(self.conn, "weekend")
        stats.set_state(self.conn, "vacation")

        rows = self.conn.execute("SELECT at, state FROM states ORDER BY at").fetchall()
        self.assertEqual([row["state"] for row in rows], ["workday", "weekend", "vacation"])
        self.assertEqual(len({row["at"] for row in rows}), 3)


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_stale_running_state_is_cleared(self):
        row = db.insert_pomo(self.conn, 25)
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, "999999")
        self.assertIsNone(session.get_running(self.conn))
        self.assertIsNone(db.get_meta(self.conn, session.RUNNING_ID))

    def test_kill_without_running_pomo(self):
        self.assertIsNone(session.kill(self.conn))


class TimerTest(unittest.TestCase):
    """The background runner marks the row done after the popup is dismissed."""

    def test_completion_marks_done_and_clears_running(self):
        import os
        from unittest import mock

        from pomo import timer

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.db")
            with mock.patch.dict(os.environ, {"POMO_DB": path}):
                conn = db.connect()
                row = db.insert_pomo(conn, 1, tag="study", at=db.now() - timedelta(minutes=5))
                db.set_meta(conn, session.RUNNING_ID, row["id"])
                db.set_meta(conn, session.RUNNING_PID, "12345")
                conn.commit()
                conn.close()

                with mock.patch.object(
                    timer.notify, "notify_and_wait", return_value=(True, "stub", [])
                ):
                    self.assertEqual(timer.run(row["id"]), 0)

                conn = db.connect()
                self.assertEqual(db.get_pomo(conn, row["id"])["done"], 1)
                self.assertIsNone(db.get_meta(conn, session.RUNNING_ID))
                conn.close()


class CliTest(unittest.TestCase):
    def test_db_path_flag(self):
        from pomo import cli

        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--db-path"]), 0)
        self.assertTrue(out.getvalue().strip().endswith("pomo.db"))


class I18nTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang(i18n.DEFAULT_LANG)

    @staticmethod
    def _has_cjk(text: str) -> bool:
        return any("\u4e00" <= char <= "\u9fff" or "\u3000" <= char <= "\u303f" for char in text)

    def test_every_key_exists_in_both_languages(self):
        self.assertEqual(set(i18n.MESSAGES["en"]), set(i18n.MESSAGES["zh"]))

    def test_english_is_default_and_lives_outside_the_code(self):
        i18n.set_lang(i18n.DEFAULT_LANG)
        self.assertEqual(i18n.get_lang(), "en")
        for key, text in i18n.MESSAGES["en"].items():
            self.assertFalse(self._has_cjk(text), f"{key} contains non-English text")

    def test_detect_lang_from_argv_and_env(self):
        import os
        from unittest import mock

        self.assertEqual(i18n.detect_lang(["--lang", "zh"]), "zh")
        self.assertEqual(i18n.detect_lang(["--lang=zh"]), "zh")
        with mock.patch.dict(os.environ, {"POMO_LANG": "zh"}):
            self.assertEqual(i18n.detect_lang([]), "zh")

    def test_unknown_language_falls_back_to_english(self):
        i18n.set_lang("fr")
        self.assertEqual(i18n.get_lang(), "en")

    def test_state_with_label_hides_redundant_english_labels(self):
        i18n.set_lang("en")
        self.assertEqual(i18n.state_with_label("vacation"), "vacation")
        self.assertEqual(i18n.state_with_label("weekend"), "weekend")
        self.assertEqual(i18n.state_with_label("workday"), "workday (work day)")

        i18n.set_lang("zh")
        self.assertEqual(i18n.state_with_label("vacation"), "vacation (休假/度假)")

    def test_cli_switches_language(self):
        import os
        from unittest import mock

        from pomo import cli

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"POMO_DB": str(Path(tmp) / "lang.db")}):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(cli.main(["--lang", "zh", "-s", "workday"]), 0)
                output = out.getvalue()
                self.assertIn("workday", output)
                zh_prefix = i18n.MESSAGES["zh"]["state.switched"].split("{", 1)[0]
                self.assertIn(zh_prefix, output)

                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(cli.main(["--lang", "en"]), 0)
                self.assertIn(i18n.MESSAGES["en"]["status.no_running"], out.getvalue())


class KillConfirmTest(unittest.TestCase):
    """``pomo -k`` must ask first; only an explicit yes kills the timer."""

    def _info(self):
        start = datetime.now() - timedelta(minutes=3)
        return {
            "id": "pomo-1",
            "at": start,
            "mins": 25.0,
            "tag": "study",
            "mark": None,
            "pid": 4242,
            "elapsed": 3.0,
            "remaining": 22.0,
            "progress": 0.12,
        }

    def test_no_keeps_running(self):
        from unittest import mock

        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=self._info()), \
                mock.patch.object(cli.session, "kill") as kill_mock, \
                mock.patch("builtins.input", return_value="n"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(None), 0)

        kill_mock.assert_not_called()
        self.assertIn(i18n.tr("kill.cancelled"), out.getvalue())

    def test_eof_counts_as_no(self):
        from unittest import mock

        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=self._info()), \
                mock.patch.object(cli.session, "kill") as kill_mock, \
                mock.patch("builtins.input", side_effect=EOFError), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_kill(None), 0)

        kill_mock.assert_not_called()

    def test_yes_kills(self):
        from unittest import mock

        from pomo import cli

        info = self._info()
        with mock.patch.object(cli.session, "get_running", return_value=info), \
                mock.patch.object(cli.session, "kill", return_value=info) as kill_mock, \
                mock.patch("builtins.input", return_value="y"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(None), 0)

        kill_mock.assert_called_once()
        self.assertIn(i18n.tr("kill.terminated", mins="25m", elapsed=3.0), out.getvalue())


if __name__ == "__main__":
    unittest.main()
