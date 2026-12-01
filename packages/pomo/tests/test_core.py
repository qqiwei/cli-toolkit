import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomo import command, config, db, i18n, session, stats  # noqa: E402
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

    def test_respects_a_configured_limit(self):
        self.assertEqual(parse_duration("30", max_minutes=30), 30)
        with self.assertRaises(DurationError):
            parse_duration("30.5", max_minutes=30)
        with self.assertRaises(DurationError):
            parse_duration("25h", max_minutes=120)


class LookupSpecTest(unittest.TestCase):
    def test_default_is_one_week(self):
        self.assertEqual(parse_lookup_spec(""), (7.0, False, False, False))

    def test_weeks_and_months(self):
        self.assertEqual(parse_lookup_spec("2w"), (14.0, False, False, False))
        self.assertEqual(parse_lookup_spec("1m"), (30.0, False, False, False))
        self.assertEqual(parse_lookup_spec("2"), (14.0, False, False, False))

    def test_state_flag(self):
        self.assertEqual(parse_lookup_spec("2,s"), (14.0, True, False, False))
        self.assertEqual(parse_lookup_spec("s"), (7.0, True, False, False))

    def test_unfinished_flag(self):
        self.assertEqual(parse_lookup_spec("2,s,f"), (14.0, True, True, False))
        self.assertEqual(parse_lookup_spec("f"), (7.0, False, True, False))

    def test_pick_flag(self):
        self.assertEqual(parse_lookup_spec("2,p"), (14.0, False, False, True))
        self.assertEqual(parse_lookup_spec("p"), (7.0, False, False, True))
        self.assertEqual(parse_lookup_spec("2,s,p"), (14.0, True, False, True))

    def test_configured_default_window(self):
        self.assertEqual(parse_lookup_spec("", default_days=3.0), (3.0, False, False, False))
        self.assertEqual(parse_lookup_spec("s", default_days=3.0), (3.0, True, False, False))
        self.assertEqual(parse_lookup_spec("2w", default_days=3.0), (14.0, False, False, False))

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

    def test_flow_suppresses_duration_suggestions(self):
        from types import SimpleNamespace

        from pomo import completion

        self.assertEqual(
            completion.complete_duration("", SimpleNamespace(flow=True)),
            [],
        )
        self.assertIn("25", completion.complete_duration("2", SimpleNamespace(flow=False)))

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


class ConfigTest(unittest.TestCase):
    """Tunables live in ``settings``; ``meta`` holds runtime state only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.db"
        self.conn = db.connect(self.path)
        self.addCleanup(self.conn.close)

    def test_defaults_are_seeded_into_settings(self):
        rows = {
            row["key"]: row["value"]
            for row in self.conn.execute("SELECT key, value FROM settings")
        }
        for key, default in config.DEFAULTS.items():
            self.assertEqual(rows.get(key), default)

    def test_meta_is_empty_while_nothing_runs(self):
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) AS n FROM meta").fetchone()["n"], 0
        )

    def test_user_values_survive_reopening(self):
        config.set_value(self.conn, "status_days", "3")
        self.conn.commit()
        self.conn.close()

        reopened = db.connect(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(config.get_int(reopened, "status_days"), 3)

    def test_moves_old_meta_tunables_into_settings(self):
        # Simulate a database from before the split: no settings table,
        # tuning rows still in meta, plus a runtime row.
        from unittest import mock

        self.conn.execute("DROP TABLE settings")
        self.conn.execute("INSERT INTO meta(key, value) VALUES('status_days', '3')")
        self.conn.execute("INSERT INTO meta(key, value) VALUES('lang', 'zh')")
        self.conn.execute("INSERT INTO meta(key, value) VALUES('running_id', 'abc')")
        self.conn.commit()
        self.conn.close()

        # Before any write, the read-only peek still sees the old location.
        with mock.patch.dict(os.environ, {"POMO_DB": str(self.path)}):
            self.assertEqual(config.peek("status_days"), "3")

        reopened = db.connect(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(config.get_int(reopened, "status_days"), 3)
        self.assertEqual(config.get_str(reopened, "lang"), "zh")
        stored = {row["key"] for row in reopened.execute("SELECT key FROM settings")}
        self.assertEqual(stored, set(config.DEFAULTS))
        # runtime state stays in meta, tuning keys do not
        self.assertEqual(db.get_meta(reopened, "running_id"), "abc")
        self.assertIsNone(db.get_meta(reopened, "status_days"))

    def test_numbers_fall_back_to_the_default_and_clamp(self):
        for raw, expected in (("abc", 1), ("", 1), ("0", 1), ("3", 3), ("999", 366)):
            config.set_value(self.conn, "status_days", raw)
            self.conn.commit()
            self.assertEqual(config.get_int(self.conn, "status_days"), expected, raw)

    def test_floats_and_choices_fall_back(self):
        config.set_value(self.conn, "lookup_days", "nope")
        config.set_value(self.conn, "poll_seconds", "0")
        config.set_value(self.conn, "initial_state", "nope")
        self.conn.commit()
        self.assertEqual(config.get_float(self.conn, "lookup_days"), 7.0)
        self.assertEqual(config.get_float(self.conn, "poll_seconds"), 0.1)
        self.assertEqual(
            config.get_choice(self.conn, "initial_state", stats.VALID_STATES),
            "vacation",
        )

    def test_state_config_is_used(self):
        config.set_value(self.conn, "initial_state", "weekend")
        self.conn.commit()
        self.assertEqual(stats.current_state(self.conn), ("weekend", None))

    def test_language_can_come_from_settings(self):
        from unittest import mock

        config.set_value(self.conn, "lang", "zh")
        self.conn.commit()
        with mock.patch.dict(os.environ, {"POMO_DB": str(self.path)}):
            os.environ.pop("POMO_LANG", None)
            self.assertEqual(i18n.detect_lang([]), "zh")
            # --lang and POMO_LANG still win over the stored value
            self.assertEqual(i18n.detect_lang(["--lang", "en"]), "en")
            with mock.patch.dict(os.environ, {"POMO_LANG": "en"}):
                self.assertEqual(i18n.detect_lang([]), "en")
        i18n.set_lang(i18n.DEFAULT_LANG)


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

    def test_update_days_folds_a_flow_completed_after_later_pomos(self):
        at = datetime.now().replace(hour=9, minute=0, second=0)
        first = db.insert_pomo(self.conn, 25, at=at)
        db.set_done(self.conn, first["id"])
        self.assertEqual(stats.update_days(self.conn), 1)

        flow = db.insert_pomo(
            self.conn,
            0.0,
            at=at - timedelta(hours=1),
        )
        db.finish_session(self.conn, flow["id"], 40.0)
        self.assertEqual(stats.update_days(self.conn), 1)
        self.assertEqual(stats.update_days(self.conn), 0)

        total = self.conn.execute("SELECT SUM(minutes) AS m FROM days").fetchone()["m"]
        self.assertEqual(total, 65)
        stored = db.get_pomo(self.conn, flow["id"])
        self.assertEqual(stored["mins"], 40.0)
        self.assertEqual(stored["days_done"], 1)

    def test_migrates_away_the_flow_column(self):
        path = Path(self.tmp.name) / "old-flow.db"
        legacy = sqlite3.connect(path)
        legacy.executescript(
            """
            CREATE TABLE pomos (
                id TEXT PRIMARY KEY,
                at TEXT NOT NULL,
                mins REAL NOT NULL,
                tag TEXT,
                mark TEXT,
                done INTEGER NOT NULL DEFAULT 0,
                flow INTEGER NOT NULL DEFAULT 0,
                days_done INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE days (
                day TEXT NOT NULL,
                hour INTEGER NOT NULL,
                minutes REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (day, hour)
            );
            CREATE TABLE states (at TEXT PRIMARY KEY, state TEXT NOT NULL);
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        legacy.execute(
            "INSERT INTO pomos(id, at, mins, done, flow, days_done) "
            "VALUES('old', '2026-03-01T09:00:00', 20, 1, 1, 1)"
        )
        legacy.commit()
        legacy.close()

        conn = db.connect(path)
        columns = {info["name"] for info in conn.execute("PRAGMA table_info(pomos)")}
        self.assertNotIn("flow", columns)
        row = db.get_pomo(conn, "old")
        self.assertEqual(row["mins"], 20)
        self.assertEqual(row["done"], 1)
        self.assertEqual(row["days_done"], 1)
        conn.close()

    def test_migrates_old_pomo_table_without_double_counting_days(self):
        path = Path(self.tmp.name) / "old.db"
        legacy = sqlite3.connect(path)
        legacy.executescript(
            """
            CREATE TABLE pomos (
                id TEXT PRIMARY KEY,
                at TEXT NOT NULL,
                mins REAL NOT NULL,
                tag TEXT,
                mark TEXT,
                done INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE days (
                day TEXT NOT NULL,
                hour INTEGER NOT NULL,
                minutes REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (day, hour)
            );
            CREATE TABLE states (at TEXT PRIMARY KEY, state TEXT NOT NULL);
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        legacy.execute(
            "INSERT INTO pomos(id, at, mins, done) "
            "VALUES('old', '2026-03-01T09:00:00', 25, 1)"
        )
        legacy.execute(
            "INSERT INTO days(day, hour, minutes) VALUES('2026-03-01', 9, 25)"
        )
        legacy.execute("INSERT INTO meta VALUES('days_cursor_at', '2026-03-01T09:00:00')")
        legacy.execute("INSERT INTO meta VALUES('days_cursor_id', 'old')")
        legacy.commit()
        legacy.close()

        conn = db.connect(path)
        row = db.get_pomo(conn, "old")
        columns = {info["name"] for info in conn.execute("PRAGMA table_info(pomos)")}
        self.assertNotIn("flow", columns)
        self.assertEqual(row["days_done"], 1)
        self.assertEqual(stats.update_days(conn), 0)
        total = conn.execute("SELECT SUM(minutes) AS m FROM days").fetchone()["m"]
        self.assertEqual(total, 25)
        self.assertIsNone(db.get_meta(conn, "days_cursor_at"))
        conn.close()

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


class ElapsedMinutesTest(unittest.TestCase):
    def test_rounds_to_whole_minutes_with_a_minimum_of_one(self):
        from datetime import timedelta

        now = db.now()
        self.assertEqual(db.elapsed_minutes(now - timedelta(seconds=20)), 1)
        self.assertEqual(db.elapsed_minutes(now - timedelta(seconds=89)), 1)
        self.assertEqual(db.elapsed_minutes(now - timedelta(seconds=91)), 2)
        self.assertEqual(
            db.elapsed_minutes(now - timedelta(minutes=25, seconds=29)), 25
        )
        self.assertEqual(
            db.elapsed_minutes(now - timedelta(minutes=25, seconds=31)), 26
        )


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

    def test_status_puts_a_rule_between_running_and_records(self):
        from pomo import cli

        info = {
            "id": "pomo-1",
            "at": db.now(),
            "mins": 25.0,
            "tag": None,
            "mark": None,
            "pid": 4242,
            "flow": False,
            "elapsed": 1.0,
            "remaining": 24.0,
            "progress": 0.04,
        }
        records = session.format_recent(
            self.conn, config.get_int(self.conn, "status_days")
        )
        with mock.patch.object(session, "get_running", return_value=info), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_status(self.conn), 0)

        text = out.getvalue()
        self.assertIn(cli.STATUS_RULE, text)
        self.assertLess(text.index(i18n.tr("running.header")), text.index(cli.STATUS_RULE))
        self.assertLess(text.index(cli.STATUS_RULE), text.index(records.splitlines()[0]))


    def test_today_aligns_tags_after_the_duration(self):
        now = db.now()
        for mins, tag in ((25, "prepare"), (5, "rest")):
            row = db.insert_pomo(
                self.conn, mins, tag=tag, at=now - timedelta(minutes=mins)
            )
            db.finish_session(self.conn, row["id"], mins, True)

        text = session.format_today(self.conn)
        self.assertNotIn("#", text)
        lines = [line for line in text.splitlines() if line.startswith("  ✓")]
        self.assertEqual(len(lines), 2, text)
        positions = {
            next(line for line in lines if tag in line).index(tag)
            for tag in ("prepare", "rest")
        }
        self.assertEqual(len(positions), 1, text)

    def test_today_separates_tag_and_mark_with_two_tabs(self):
        now = db.now()
        row = db.insert_pomo(self.conn, 25, tag="dev", mark="pomo cli", at=now)
        db.finish_session(self.conn, row["id"], 25, True)

        text = session.format_today(self.conn)
        self.assertIn("dev\t\tpomo cli", text)

    def test_today_shows_a_discarded_session_with_actual_minutes(self):
        row = db.insert_pomo(self.conn, 0.0, at=db.now())
        db.finish_session(self.conn, row["id"], 20, done=False)
        text = session.format_today(self.conn)
        self.assertIn("20m", text)
        self.assertIn("×", text)
        self.assertNotIn("flow", text)

    def test_today_marks_counted_running_and_not_counted(self):
        now = db.now()
        counted = db.insert_pomo(self.conn, 25, tag="done", at=now - timedelta(minutes=30))
        db.finish_session(self.conn, counted["id"], 25, True)
        discarded = db.insert_pomo(self.conn, 0.0, tag="gone", at=now - timedelta(minutes=20))
        db.finish_session(self.conn, discarded["id"], 10, done=False)
        running = db.insert_pomo(self.conn, 25, tag="live", at=now - timedelta(minutes=5))
        db.set_meta(self.conn, session.RUNNING_ID, running["id"])
        self.conn.commit()

        text = session.format_today(self.conn)
        lines = {
            tag: next(
                line
                for line in text.splitlines()
                if tag in line and line.lstrip()[:1] in "✓×…"
            )
            for tag in ("done", "gone", "live")
        }
        self.assertTrue(lines["done"].lstrip().startswith("✓"), text)
        self.assertTrue(lines["gone"].lstrip().startswith("×"), text)
        self.assertTrue(lines["live"].lstrip().startswith("…"), text)

    def test_today_shows_a_completed_open_session_like_any_other(self):
        row = db.insert_pomo(self.conn, 0.0, at=db.now())
        db.finish_session(self.conn, row["id"], 20)
        text = session.format_today(self.conn)
        self.assertIn("20m", text)
        self.assertNotIn("flow", text)

    def test_start_flow_records_an_open_ended_session(self):
        from unittest import mock

        fake = mock.Mock(pid=1234)
        with mock.patch.object(session, "_spawn_runner", return_value=fake):
            info = session.start(self.conn, 0.0, tag="deep", mark="notes", flow=True)

        row = db.get_pomo(self.conn, info["id"])
        self.assertEqual(row["mins"], 0.0)
        self.assertEqual(row["done"], 0)
        self.assertTrue(info["flow"])
        self.assertNotIn("end_at", info)

        rendered = session.format_running(info)
        self.assertIn(i18n.tr("running.flow_header"), rendered)
        self.assertNotIn(i18n.tr("running.remaining"), rendered)

    def test_skipping_a_flow_keeps_it_unfinished(self):
        from unittest import mock

        started = db.now() - timedelta(minutes=8)
        row = db.insert_pomo(self.conn, 0.0, at=started)
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, "4242")
        self.conn.commit()

        with mock.patch.object(session, "pid_alive", return_value=True), \
                mock.patch.object(session, "_terminate"):
            killed = session.kill(self.conn, done=False)

        self.assertFalse(killed["flow"] and killed["done"])
        stored = db.get_pomo(self.conn, row["id"])
        self.assertEqual(stored["done"], 0)
        self.assertAlmostEqual(stored["mins"], 8.0, delta=0.5)
        self.assertEqual(stored["days_done"], 0)
        self.assertEqual(stats.update_days(self.conn), 0)
        self.assertIsNone(db.get_meta(self.conn, session.RUNNING_ID))

    def test_kill_flow_records_elapsed_minutes_and_marks_done(self):
        from unittest import mock

        started = db.now() - timedelta(minutes=12)
        row = db.insert_pomo(self.conn, 0.0, at=started)
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, "4242")
        self.conn.commit()

        with mock.patch.object(session, "pid_alive", return_value=True), \
                mock.patch.object(session, "_terminate"):
            killed = session.kill(self.conn)

        self.assertTrue(killed["flow"])
        stored = db.get_pomo(self.conn, row["id"])
        self.assertEqual(stored["done"], 1)
        self.assertAlmostEqual(stored["mins"], 12.0, delta=0.5)
        self.assertEqual(stored["days_done"], 0)
        self.assertIsNone(db.get_meta(self.conn, session.RUNNING_ID))

    def test_kill_pomodoro_records_actual_minutes_and_done(self):
        from unittest import mock

        started = db.now() - timedelta(minutes=4)
        row = db.insert_pomo(self.conn, 25, at=started)
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, "4242")
        self.conn.commit()

        with mock.patch.object(session, "pid_alive", return_value=True), \
                mock.patch.object(session, "_terminate"):
            killed = session.kill(self.conn, done=True)

        stored = db.get_pomo(self.conn, row["id"])
        self.assertEqual(stored["done"], 1)
        self.assertAlmostEqual(stored["mins"], 4.0, delta=0.5)
        self.assertAlmostEqual(killed["elapsed"], 4.0, delta=0.5)

    def test_kill_pomodoro_can_discard_and_keeps_actual_minutes(self):
        from unittest import mock

        started = db.now() - timedelta(minutes=4)
        row = db.insert_pomo(self.conn, 25, at=started)
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, "4242")
        self.conn.commit()

        with mock.patch.object(session, "pid_alive", return_value=True), \
                mock.patch.object(session, "_terminate"):
            session.kill(self.conn, done=False)

        stored = db.get_pomo(self.conn, row["id"])
        self.assertEqual(stored["done"], 0)
        self.assertAlmostEqual(stored["mins"], 4.0, delta=0.5)
        self.assertEqual(stats.update_days(self.conn), 0)


class RecentDaysTest(unittest.TestCase):
    """Bare ``pomo`` lists meta ``status_days`` calendar days, today last."""

    def setUp(self):
        i18n.set_lang("en")
        self.addCleanup(i18n.set_lang, i18n.DEFAULT_LANG)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "recent.db"
        self.conn = db.connect(self.path)
        self.addCleanup(self.conn.close)
        self.now = db.now()
        for offset, tag in ((0, "today"), (2, "older")):
            row = db.insert_pomo(
                self.conn, 25, tag=tag, at=self.now - timedelta(days=offset)
            )
            db.finish_session(self.conn, row["id"], 25, True)

    def _date(self, offset):
        return (self.now - timedelta(days=offset)).strftime("%Y-%m-%d")

    def test_one_day_is_exactly_the_today_block(self):
        self.assertEqual(
            session.format_recent(self.conn, 1), session.format_today(self.conn)
        )

    def test_three_days_lists_every_day_newest_first(self):
        text = session.format_recent(self.conn, 3)
        dates = [self._date(offset) for offset in (2, 1, 0)]
        positions = [text.index(date) for date in dates]
        self.assertEqual(positions, sorted(positions, reverse=True))
        self.assertIn("older", text)
        self.assertIn("today", text)
        self.assertNotIn("#", text)
        self.assertIn(i18n.tr("days.empty"), text)  # the empty day in between
        self.assertIn(
            i18n.tr("days.total", days=3, count=2, done=2, mins="50m"), text
        )
        # days are packed together without blank separator lines
        self.assertNotIn("\n\n", text)

    def test_bare_pomo_uses_the_status_days_row(self):
        from pomo import cli

        config.set_value(self.conn, "status_days", "3")
        self.conn.commit()
        with mock.patch.dict(os.environ, {"POMO_DB": str(self.path)}):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(["--lang", "en"]), 0)
        text = out.getvalue()
        for offset in (2, 1, 0):
            self.assertIn(self._date(offset), text)
        self.assertIn("last 3 days", text)


class CommandPickTest(unittest.TestCase):
    """``pomo -c`` composes a runnable command from a past session."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = db.connect(Path(self.tmp.name) / "command.db")
        self.addCleanup(self.conn.close)
        self.now = db.now()

    def _add(self, days_ago, mins, tag=None, mark=None, done=True):
        at = self.now - timedelta(days=days_ago)
        row = db.insert_pomo(self.conn, mins, tag=tag, mark=mark, at=at)
        db.finish_session(self.conn, row["id"], mins, done=done)
        return row

    def test_compose_quotes_tag_and_mark(self):
        self.assertEqual(command.compose(25, None, None), "pomo 25")
        self.assertEqual(command.compose(25.5, "dev", None), "pomo 25.5 -t dev")
        self.assertEqual(
            command.compose(25, "dev", "read chapter 3"),
            "pomo 25 -t dev -m 'read chapter 3'",
        )

    def test_compose_uses_flow_without_minutes(self):
        self.assertEqual(command.compose(0, "deep", None), "pomo -f -t deep")

    def test_compose_flattens_line_breaks(self):
        self.assertEqual(
            command.compose(25, "a\nb", "line1\nline2"),
            "pomo 25 -t 'a b' -m 'line1 line2'",
        )

    def test_recent_rows_window_and_order(self):
        self._add(0, 25, tag="today")
        self._add(3, 50, tag="older")
        self._add(9, 25, tag="outside")
        rows = command.recent_rows(self.conn, 7)
        self.assertEqual([row["tag"] for row in rows], ["today", "older"])

    def test_choose_composes_the_selected_row(self):
        row = self._add(0, 25, tag="dev", mark="pomo cli")
        self._add(0, 50, tag="other")

        def runner(lines):
            self.assertTrue(all("\t" in line for line in lines))
            return next(line for line in lines if line.endswith(row["id"]))

        self.assertEqual(
            command.choose(
                command.recent_rows(self.conn, 7), 7, runner=runner
            ),
            "pomo 25 -t dev -m 'pomo cli'",
        )

    def test_choose_cancel_returns_none(self):
        self._add(0, 25, tag="dev")
        self.assertIsNone(
            command.choose(
                command.recent_rows(self.conn, 7), 7, runner=lambda lines: None
            )
        )

    def test_choose_without_records(self):
        with self.assertRaises(command.NoRecords):
            command.choose([], 7, runner=lambda lines: None)

    def test_choose_searches_tag_and_mark_fields(self):
        row = self._add(0, 25, tag="dev", mark="pomo cli")

        def runner(lines):
            fields = lines[0].split("\t")
            self.assertEqual(len(fields), 4)
            self.assertEqual(fields[1], "dev")
            self.assertEqual(fields[2], "pomo cli")
            self.assertEqual(fields[3], row["id"])
            return lines[0]

        self.assertEqual(
            command.choose(
                command.recent_rows(self.conn, 7),
                7,
                runner=runner,
                match_tag_mark=True,
            ),
            "pomo 25 -t dev -m 'pomo cli'",
        )

    def test_lookup_rows_use_a_rolling_window(self):
        self._add(0, 25, tag="today")
        self._add(3, 50, tag="older")
        self._add(9, 25, tag="outside")
        rows = command.lookup_rows(self.conn, 7)
        self.assertEqual([row["tag"] for row in rows], ["today", "older"])

    def test_display_keeps_one_line_per_record(self):
        row = self._add(0, 25, tag="a\tb", mark="line1\nline2", done=False)
        text = command.display(db.get_pomo(self.conn, row["id"]))
        self.assertNotIn("\t", text)
        self.assertNotIn("\n", text)
        self.assertIn("a b", text)
        self.assertIn("line1 line2", text)


class NotifyTest(unittest.TestCase):
    def _dialog(self, stdout="", stderr="", returncode=0):
        from unittest import mock

        from pomo import notify

        proc = mock.Mock(stdout=stdout, stderr=stderr, returncode=returncode)
        with mock.patch.object(notify.sys, "platform", "darwin"), \
                mock.patch.object(notify.shutil, "which", return_value="/usr/bin/osascript"), \
                mock.patch.object(notify.subprocess, "run", return_value=proc):
            return notify._macos_dialog("title", "body")

    def test_macos_done_button(self):
        self.assertEqual(self._dialog(stdout="button returned:Done"), "done")

    def test_macos_discard_button(self):
        self.assertEqual(self._dialog(stdout="button returned:Discard"), "discard")

    def test_macos_cancel_counts_as_discard(self):
        self.assertEqual(
            self._dialog(stderr="execution error: User canceled. (-128)", returncode=1),
            "discard",
        )


class TimerTest(unittest.TestCase):
    """The background runner records the popup choice with actual minutes."""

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
                    timer.notify, "notify_and_wait",
                    return_value=("done", "stub", []),
                ):
                    self.assertEqual(timer.run(row["id"]), 0)

                conn = db.connect()
                stored = db.get_pomo(conn, row["id"])
                self.assertEqual(stored["done"], 1)
                # The row started five minutes ago with a one-minute target;
                # the actual time (including waiting for the popup) wins.
                self.assertEqual(stored["mins"], 5)
                self.assertIsNone(db.get_meta(conn, session.RUNNING_ID))
                conn.close()

    def test_completion_discard_keeps_the_record_but_not_done(self):
        import os
        from unittest import mock

        from pomo import timer

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.db")
            with mock.patch.dict(os.environ, {"POMO_DB": path}):
                conn = db.connect()
                row = db.insert_pomo(conn, 1, at=db.now() - timedelta(minutes=5))
                db.set_meta(conn, session.RUNNING_ID, row["id"])
                db.set_meta(conn, session.RUNNING_PID, "12345")
                conn.commit()
                conn.close()

                with mock.patch.object(
                    timer.notify, "notify_and_wait",
                    return_value=("discard", "stub", []),
                ):
                    self.assertEqual(timer.run(row["id"]), 0)

                conn = db.connect()
                stored = db.get_pomo(conn, row["id"])
                self.assertEqual(stored["done"], 0)
                self.assertEqual(stored["mins"], 5)
                self.assertIsNone(db.get_meta(conn, session.RUNNING_ID))
                conn.close()


    def test_flow_runner_waits_without_a_popup(self):
        import os
        from unittest import mock

        from pomo import timer

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.db")
            with mock.patch.dict(os.environ, {"POMO_DB": path}):
                conn = db.connect()
                row = db.insert_pomo(conn, 0.0)
                conn.close()

                with mock.patch.object(
                    timer.db, "get_pomo", side_effect=[row, {"done": 1}]
                ), mock.patch.object(timer.time, "sleep"), mock.patch.object(
                    timer.notify, "notify_and_wait"
                ) as notify_mock:
                    self.assertEqual(timer.run(row["id"]), 0)

                notify_mock.assert_not_called()


    def test_popup_uses_tag_updated_while_waiting(self):
        import os
        from unittest import mock

        from pomo import timer

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.db")
            with mock.patch.dict(os.environ, {"POMO_DB": path}):
                conn = db.connect()
                row = db.insert_pomo(
                    conn, 1, tag="old", at=db.now() - timedelta(minutes=5)
                )
                db.set_meta(conn, session.RUNNING_ID, row["id"])
                db.set_meta(conn, session.RUNNING_PID, "12345")
                conn.commit()
                conn.close()

                def change_tag(_target, _poll=None):
                    update = db.connect()
                    db.update_session_meta(update, row["id"], tag="new")
                    update.close()

                with mock.patch.object(timer, "sleep_until", side_effect=change_tag), \
                        mock.patch.object(
                            timer.notify, "notify_and_wait",
                            return_value=("done", "stub", []),
                        ) as notify_mock:
                    self.assertEqual(timer.run(row["id"]), 0)

                _title, message = notify_mock.call_args.args
                self.assertIn("tag: new", message)


class CliTest(unittest.TestCase):
    def test_flow_rejects_a_duration(self):
        from pomo import cli

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli.main(["-f", "25"])
        self.assertEqual(caught.exception.code, 2)

    def test_flow_rejects_other_actions(self):
        from pomo import cli

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli.main(["-f", "-k"])
        self.assertEqual(caught.exception.code, 2)

    def test_db_path_flag(self):
        from pomo import cli

        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--db-path"]), 0)
        self.assertTrue(out.getvalue().strip().endswith("pomo.db"))


    def test_command_cannot_be_combined_with_duration(self):
        from pomo import cli

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli.main(["-c", "25"])
        self.assertEqual(caught.exception.code, 2)

    def test_command_cannot_be_combined_with_other_actions(self):
        from pomo import cli

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli.main(["-c", "-k"])
        self.assertEqual(caught.exception.code, 2)

    def test_command_prints_the_picked_command(self):
        import os
        from unittest import mock

        from pomo import cli, command

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"POMO_DB": str(Path(tmp) / "pick.db")}):
                with mock.patch.object(
                    command, "choose", return_value="pomo 25 -t dev"
                ), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(cli.main(["-c"]), 0)
        self.assertEqual(out.getvalue(), "pomo 25 -t dev\n")

    def test_lookup_pick_prints_a_command(self):
        import os
        from unittest import mock

        from pomo import cli, command

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"POMO_DB": str(Path(tmp) / "pick.db")}):
                with mock.patch.object(
                    command, "choose", return_value="pomo 25 -t dev"
                ) as choose_mock, contextlib.redirect_stdout(io.StringIO()) as out:
                    # s is accepted but has no effect in pick mode
                    self.assertEqual(cli.main(["-l", "2,s,p"]), 0)

        self.assertEqual(out.getvalue(), "pomo 25 -t dev\n")
        self.assertEqual(choose_mock.call_args.args[1], 14.0)
        self.assertTrue(choose_mock.call_args.kwargs["match_tag_mark"])

    def test_command_reports_a_missing_fzf(self):
        import os
        from unittest import mock

        from pomo import cli, command

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"POMO_DB": str(Path(tmp) / "pick.db")}):
                with mock.patch.object(
                    command, "choose", side_effect=command.FzfMissing("no fzf")
                ), contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(cli.main(["-c"]), 1)
        self.assertIn("no fzf", err.getvalue())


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


class UpdateMetaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "update.db"
        self.conn = db.connect(self.path)
        row = db.insert_pomo(self.conn, 25, tag="old", mark="old note")
        db.set_meta(self.conn, session.RUNNING_ID, row["id"])
        db.set_meta(self.conn, session.RUNNING_PID, str(os.getpid()))
        self.conn.commit()
        self.row_id = row["id"]
        patcher = mock.patch.object(session, "pid_alive", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.conn.close()

    def args(self, tag=None, mark=None):
        from types import SimpleNamespace

        return SimpleNamespace(tag=tag, mark=mark)

    def test_updates_tag_only(self):
        from pomo import cli

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_update(self.conn, self.args(tag="new")), 0)
        row = db.get_pomo(self.conn, self.row_id)
        self.assertEqual(row["tag"], "new")
        self.assertEqual(row["mark"], "old note")

    def test_updates_mark_only(self):
        from pomo import cli

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_update(self.conn, self.args(mark="new note")), 0)
        row = db.get_pomo(self.conn, self.row_id)
        self.assertEqual(row["tag"], "old")
        self.assertEqual(row["mark"], "new note")

    def test_empty_string_clears_the_field(self):
        from pomo import cli

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(
                cli.cmd_update(self.conn, self.args(tag="", mark="")), 0
            )
        row = db.get_pomo(self.conn, self.row_id)
        self.assertIsNone(row["tag"])
        self.assertIsNone(row["mark"])

    def test_no_running_session(self):
        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=None), \
                mock.patch.object(cli.db, "update_session_meta") as update_mock, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.cmd_update(self.conn, self.args(tag="new")), 1)
        update_mock.assert_not_called()
        self.assertIn(i18n.tr("update.none"), err.getvalue())

    def test_main_dispatches_tag_updates(self):
        from pomo import cli

        with mock.patch.dict(os.environ, {"POMO_DB": str(self.path)}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["-t", "new"]), 0)
        row = db.get_pomo(self.conn, self.row_id)
        self.assertEqual(row["tag"], "new")

    def test_meta_cannot_be_combined_with_actions(self):
        from pomo import cli

        with contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as caught:
            cli.main(["-k", "-t", "new"])
        self.assertEqual(caught.exception.code, 2)


class KillConfirmTest(unittest.TestCase):
    """``pomo -k`` must ask first; only an explicit yes kills the timer."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = db.connect(Path(self.tmp.name) / "kill.db")
        self.addCleanup(self.conn.close)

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

    def test_empty_answer_keeps_running(self):
        from unittest import mock

        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=self._info()), \
                mock.patch.object(cli.session, "kill") as kill_mock, \
                mock.patch("builtins.input", return_value=""), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_not_called()
        self.assertIn(i18n.tr("kill.cancelled"), out.getvalue())

    def test_discard_stops_without_completing(self):
        from unittest import mock

        from pomo import cli

        info = self._info()
        killed = dict(info, done=0, mins=3.0, elapsed=3.0)
        with mock.patch.object(cli.session, "get_running", return_value=info), \
                mock.patch.object(cli.session, "kill", return_value=killed) as kill_mock, \
                mock.patch("builtins.input", return_value="n"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_called_once_with(self.conn, done=False)
        self.assertIn(i18n.tr("kill.discarded", elapsed=3.0), out.getvalue())

    def test_eof_counts_as_no(self):
        from unittest import mock

        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=self._info()), \
                mock.patch.object(cli.session, "kill") as kill_mock, \
                mock.patch("builtins.input", side_effect=EOFError), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_not_called()

    def _flow_info(self):
        info = self._info()
        info.update({"flow": True, "mins": 0.0, "remaining": None, "progress": None})
        return info

    def test_yes_stops_a_flow_and_records_it(self):
        from unittest import mock

        from pomo import cli

        info = self._flow_info()
        killed = dict(info, done=1, mins=5.0, elapsed=5.0)
        with mock.patch.object(cli.session, "get_running", return_value=info), \
                mock.patch.object(cli.session, "kill", return_value=killed) as kill_mock, \
                mock.patch("builtins.input", return_value="y") as input_mock, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        input_mock.assert_called_once_with(f"{i18n.tr('kill.confirm')} ")
        kill_mock.assert_called_once_with(self.conn, done=True)
        self.assertIn(
            i18n.tr("kill.done", elapsed=5.0), out.getvalue()
        )

    def test_skip_stops_a_flow_without_completing_it(self):
        from unittest import mock

        from pomo import cli

        info = self._flow_info()
        killed = dict(info, done=0, mins=5.0, elapsed=5.0)
        with mock.patch.object(cli.session, "get_running", return_value=info), \
                mock.patch.object(cli.session, "kill", return_value=killed) as kill_mock, \
                mock.patch("builtins.input", return_value="s"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_called_once_with(self.conn, done=False)
        self.assertIn(i18n.tr("kill.discarded", elapsed=5.0), out.getvalue())

    def test_empty_answer_cancels_a_flow(self):
        from unittest import mock

        from pomo import cli

        with mock.patch.object(cli.session, "get_running", return_value=self._flow_info()), \
                mock.patch.object(cli.session, "kill") as kill_mock, \
                mock.patch("builtins.input", return_value=""), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_not_called()
        self.assertIn(i18n.tr("kill.cancelled"), out.getvalue())

    def test_yes_kills(self):
        from unittest import mock

        from pomo import cli

        info = self._info()
        with mock.patch.object(cli.session, "get_running", return_value=info), \
                mock.patch.object(cli.session, "kill", return_value=info) as kill_mock, \
                mock.patch("builtins.input", return_value="y"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.cmd_kill(self.conn), 0)

        kill_mock.assert_called_once_with(self.conn, done=True)
        self.assertIn(
            i18n.tr("kill.done", elapsed=3.0), out.getvalue()
        )


if __name__ == "__main__":
    unittest.main()
