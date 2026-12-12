from dataclasses import dataclass
from datetime import datetime

GAMES = {"LOL": "League of Legends", "VAL": "VALORANT"}
UNITS = {"LOL": "LP", "VAL": "RR"}
RESULTS = {"W": "Victoria", "L": "Derrota", "D": "Empate", "R": "Remake"}
STATES = {"won": "Ganada", "lost": "Perdida", "active": "En progreso", "abandoned": "Abandonada"}


def clock():
    return datetime.now().astimezone()


def rate(wins, losses):
    return 100 * wins / (wins + losses) if wins + losses else None


@dataclass(frozen=True)
class Match:
    id: int
    played: datetime
    outcome: str
    points: int
    note: str

    def __post_init__(self):
        if self.outcome not in RESULTS or type(self.points) is not int or abs(self.points) > 9999:
            raise ValueError("Resultado o puntos no válidos.")
        if (self.outcome == "W" and self.points < 0) or (self.outcome == "L" and self.points > 0):
            raise ValueError("El signo no coincide con el resultado.")
        if not isinstance(self.note, str) or len(self.note) > 1000:
            raise ValueError("La observación admite hasta 1000 caracteres.")


@dataclass(frozen=True)
class Series:
    id: int
    game: str
    size: int
    started: datetime
    ended: datetime | None
    state: str
    revision: int
    matches: tuple[Match, ...] = ()
    paused_at: datetime | None = None
    paused_seconds: float = 0.0

    def elapsed_seconds(self, now):
        end = self.ended or now
        if self.paused_at is not None:
            end = min(end, self.paused_at)
        return max(0, int((end - self.started).total_seconds() - self.paused_seconds))

    @property
    def target(self):
        return self.size // 2 + 1

    @property
    def wins(self):
        return sum(m.outcome == "W" for m in self.matches)

    @property
    def losses(self):
        return sum(m.outcome == "L" for m in self.matches)

    @property
    def rate(self):
        return rate(self.wins, self.losses)

    @property
    def score(self):
        return f"{self.wins}–{self.losses}"

    @property
    def net(self):
        return sum(m.points for m in self.matches)

    @property
    def remaining(self):
        return self.size - self.wins - self.losses if self.state == "active" else 0

    def result(self):
        counts = {"W": 0, "L": 0}
        for i, m in enumerate(self.matches):
            if m.outcome in counts:
                counts[m.outcome] += 1
                if counts[m.outcome] == self.target:
                    if i != len(self.matches) - 1:
                        raise ValueError("La serie terminaría antes de la última partida. Corrige primero las partidas posteriores.")
                    return "won" if m.outcome == "W" else "lost"
        return None
