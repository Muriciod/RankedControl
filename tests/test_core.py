import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from store import Store


class Database(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Store(self.root / "history.db")
        self.addCleanup(self.db.close)

    def play(self, seq, size=3, game="LOL"):
        s = self.db.start(game, size)
        for result in seq:
            s = self.db.add(s, result, {"W": 10, "L": -25}.get(result, 0))
        return s


class SeriesTests(Database):
    def test_every_finish(self):
        for size, paths in [(3, "WW WLW LWW"), (5, "WWW WWLW WLWW LWWW WWLLW WLWLW WLLWW LWWLW LWLWW LLWWW")]:
            for seq in paths.split():
                for winner, results in (("won", seq), ("lost", seq.translate(str.maketrans("WL","LW")))):
                    s = self.play(results, size)
                    self.assertEqual((s.state, s.remaining), (winner, 0))
                    with self.assertRaises(ValueError):
                        self.db.add(s, "W", 10)

    def test_score_is_independent(self):
        s = self.play("WDLRW")
        self.assertEqual((s.score, s.net, s.state), ("2–1", -5, "won"))
        self.assertAlmostEqual(s.rate, 200/3)
        s = self.play("L")
        s = self.db.add(s, "W", 60)
        self.assertEqual(self.db.add(s, "L", -10).state, "lost")

    def test_reopen_and_stale_submit(self):
        s = self.play("DR", 5, "VAL")
        self.assertEqual(s.remaining, 5)
        other = Store(self.root/"history.db")
        self.addCleanup(other.close)
        self.assertEqual(other.all(), [s])
        self.db.add(s, "W", 23)
        with self.assertRaises(ValueError):
            other.add(s, "W", 23)
        with self.assertRaises(ValueError):
            other.start("LOL", 3)
        self.assertEqual(other.all()[0].net, 23)

    def test_undo_and_edit(self):
        s = self.play("WLW")
        with self.assertRaises(ValueError):
            self.db.edit(s, 1, "W", 22)
        self.assertEqual(self.db.all()[0], s)
        s = self.db.edit(s, 2, "L", -12)
        self.assertEqual((s.state, s.net), ("lost", -27))
        s = self.db.undo(s)
        self.assertEqual((s.state, s.ended, s.score), ("active", None, "1–1"))
        self.assertEqual(self.db.abandon(s).state, "abandoned")

    def test_older_correction_keeps_current(self):
        old = self.play("WW")
        new = self.play("D")
        self.assertEqual(self.db.edit(old, 0, "L", -15).state, "abandoned")
        self.assertEqual(self.db.all()[0], new)

    def test_invalid_input(self):
        for game, size in [("LOL", 4), ("other", 3)]:
            with self.assertRaises(ValueError):
                self.db.start(game, size)
        s = self.play("")
        for outcome, pts in [("W", -2), ("L", 1), ("X", 0), ("D", 1.5)]:
            with self.assertRaises(ValueError):
                self.db.add(s, outcome, pts)
        self.assertEqual(self.db.all(), [s])

    def test_backup_export(self):
        s = self.db.add(self.play(""), "W", 25, "=1+1, ñ")
        self.db.set("VAL", {"cap": 3})
        self.db.backup(self.root/"backup.db")
        copy = Store(self.root/"backup.db")
        self.addCleanup(copy.close)
        self.assertEqual(copy.all(), [s])
        self.assertEqual(copy.get("VAL"), {"cap": 3})
        self.db.export(self.root/"out.json")
        self.db.export(self.root/"out.csv")
        data = json.loads((self.root/"out.json").read_text("utf8"))
        self.assertEqual(data[0]["matches"][0]["note"], "=1+1, ñ")
        with (self.root/"out.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.DictReader(f))["note"], "'=1+1, ñ")
        with self.assertRaises(ValueError):
            self.db.backup(self.root/"history.db")

    def test_paused_time_survives_reopen_and_completion(self):
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 12, 12, 20, tzinfo=timezone.utc)
        self.db.now = lambda: now
        s = self.play("W", game="VAL")
        now += timedelta(minutes=10)
        original = s
        paused = self.db.toggle_pause(s)
        now += timedelta(minutes=30)
        reopened = Store(self.root / "history.db", now=lambda: now)
        self.addCleanup(reopened.close)
        s = reopened.all()[0]
        self.assertEqual(s, paused)
        self.assertEqual(s.elapsed_seconds(now), 600)
        with self.assertRaises(ValueError):
            self.db.toggle_pause(original)
        s = reopened.toggle_pause(s)
        now += timedelta(minutes=5)
        s = reopened.toggle_pause(s)
        now += timedelta(minutes=20)
        s = reopened.add(s, "W", 15)
        self.assertEqual(s.state, "won")
        self.assertEqual(s.elapsed_seconds(now), 900)
        self.assertEqual(reopened.all()[0], s)

    def test_migrate_version_one_with_active_series(self):
        import sqlite3

        path = self.root / "v1.sqlite3"
        with sqlite3.connect(path) as old:
            old.executescript("""
                CREATE TABLE series (id INTEGER PRIMARY KEY, game TEXT, size INTEGER,
                    started TEXT, ended TEXT, state TEXT, revision INTEGER);
                INSERT INTO series VALUES
                    (1,'VAL',5,'2026-12-12T20:00:00+00:00',NULL,'active',0);
                PRAGMA user_version=1;
            """)
        old.close()
        migrated = Store(path)
        self.addCleanup(migrated.close)
        s = migrated.all()[0]
        self.assertEqual((s.game, s.paused_at, s.paused_seconds), ("VAL", None, 0))
        self.assertEqual(s.elapsed_seconds(s.started), 0)
