from datetime import datetime, timedelta, timezone

from test_core import Database
from stats import report, warnings


class StatsTests(Database):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 12, 12, 12, tzinfo=timezone(timedelta(hours=-3)))
        self.db.now = lambda: self.now

    def test_games_and_runs(self):
        self.play("WDLW")
        self.play("WLLL", 5)
        self.play("WW", 3, "VAL")
        self.db.abandon(self.play("R"))
        a = report(self.db.all(), "LOL", "Total", self.now)
        self.assertEqual((a.total, a.wins, a.losses, a.net), (9, 3, 4, -70))
        self.assertEqual((a.best, a.worst, a.won, a.lost), (2, 3, 1, 1))
        self.assertEqual((a.bo3, a.bo5, a.avg_win, a.avg_loss), (100, 0, 10, -25))
        self.assertAlmostEqual(a.rate, 300/7)
        self.assertEqual(a.curve[-1][1], -70)
        self.assertEqual([v for label,v in a.recent], [-5, -65, 0])
        self.assertEqual(report(self.db.all(), "VAL").net, 20)

    def test_periods(self):
        today = self.now
        self.now = today.replace(month=11, day=30)
        self.play("LL")
        self.now = today.replace(day=6)
        self.play("WW")
        self.now = today.replace(day=11, hour=23)
        s = self.play("W")
        self.now = today
        self.db.add(s, "W", 10)
        for period, total, won in [("Hoy", 1, 1), ("Semana", 2, 1), ("Mes", 4, 2), ("Total", 6, 2)]:
            a = report(self.db.all(), "LOL", period, today)
            self.assertEqual((a.total, a.won), (total, won))

    def test_limits(self):
        limits = dict(cap=4, loss=100, streak=2, goal=20, rest=10)
        self.play("LL")
        self.play("LL")
        self.assertEqual(len(warnings(self.db.all(), "LOL", limits, self.now)), 4)
        self.assertFalse(warnings(self.db.all(), "VAL", limits, self.now))
        self.assertFalse(warnings(self.db.all(), "LOL", {}, self.now))
        self.assertEqual(len(warnings(self.db.all(), "LOL", limits, self.now+timedelta(days=1))), 1)
        self.play("WW", game="VAL")
        self.assertEqual(len(warnings(self.db.all(), "VAL", limits, self.now)), 2)
        self.assertFalse(warnings(self.db.all(), "VAL", limits, self.now+timedelta(days=1)))
