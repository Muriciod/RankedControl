from dataclasses import dataclass
from datetime import timedelta
from itertools import accumulate
from math import ceil

from core import rate, clock, UNITS

PERIODS = ("Hoy", "Semana", "Mes", "Total")
LIMITS = {"cap": "Partidas diarias", "loss": "Pérdida neta diaria", "streak": "Series perdidas seguidas",
          "goal": "Objetivo diario", "rest": "Descanso entre series"}
DEFAULTS = dict(cap=5, loss=50, streak=2, goal=50, rest=10)


@dataclass(frozen=True)
class Report:
    total: int
    wins: int
    losses: int
    rate: float | None
    net: int
    won: int
    lost: int
    bo3: float | None
    bo5: float | None
    avg_win: float | None
    avg_loss: float | None
    best: int
    worst: int
    curve: list
    recent: list
    streak: int


def report(series, game, period="Total", now=None):
    today = (now or clock()).date()
    start = {"Hoy": today, "Semana": today - timedelta(days=today.weekday()),
             "Mes": today.replace(day=1), "Total": None}[period]

    def included(dt):
        return start is None or start <= dt.date() <= today

    rows = [s for s in reversed(series) if s.game == game]
    matches = [m for s in rows for m in s.matches if included(m.played)]
    ended = [s for s in rows if s.ended and included(s.ended)]
    completed = [s for s in ended if s.state in ("won", "lost")]
    won = sum(s.state == "won" for s in completed)
    streak = 0
    for s in reversed(completed):
        if s.state == "won":
            break
        streak += 1

    def by_format(size):
        subset = [s for s in completed if s.size == size]
        wins = sum(s.state == "won" for s in subset)
        return rate(wins, len(subset)-wins)

    win_points = [m.points for m in matches if m.outcome == "W"]
    loss_points = [m.points for m in matches if m.outcome == "L"]
    w, l = len(win_points), len(loss_points)
    best = worst = run = 0
    for m in matches:
        if m.outcome == "W":
            run = max(0, run) + 1
            best = max(run, best)
        elif m.outcome == "L":
            run = min(0, run) - 1
            worst = max(-run, worst)
    values = list(accumulate(m.points for m in matches))
    curve = [(f"{m.played:%d/%m %H:%M}  ·  #{i}", v)
             for i, (m, v) in enumerate(zip(matches, values), 1)]
    recent = [(f"{s.ended:%d/%m}  ·  BO{s.size}  ·  {s.score}", s.net) for s in ended[-12:]]
    return Report(len(matches), w, l, rate(w, l), values[-1] if values else 0,
                  won, len(completed)-won, by_format(3), by_format(5),
                  sum(win_points)/w if w else None, sum(loss_points)/l if l else None,
                  best, worst, curve, recent, streak)


def warnings(series, game, limits, now=None):
    now = now or clock()
    daily = report(series, game, "Hoy", now)
    streak = 0
    last = None
    for s in series:
        if s.game != game or not s.ended:
            continue
        last = last or s.ended
        if s.state == "won":
            break
        streak += s.state == "lost"
    unit = UNITS[game]
    messages = []
    for key, value, message in [
        ("cap", daily.total, f"Ya registraste {daily.total} partidas hoy."),
        ("loss", -daily.net, f"Tu balance de hoy es {daily.net} {unit}."),
        ("streak", streak, f"Llevas {streak} series perdidas seguidas."),
        ("goal", daily.net, f"Objetivo alcanzado con +{daily.net} {unit} hoy.")]:
        if limits.get(key) and value >= limits[key]:
            messages.append(message)
    if last and limits.get("rest"):
        left = ceil(limits["rest"] - (now-last).total_seconds()/60)
        if left > 0:
            messages.append(f"Quedan {left} min de descanso recomendado.")
    return messages
