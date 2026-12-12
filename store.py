import csv
import json
import sqlite3
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from core import Series, Match, GAMES, UNITS, clock

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS series(
 id INTEGER PRIMARY KEY, game TEXT NOT NULL CHECK(game IN ('LOL','VAL')),
 size INTEGER NOT NULL CHECK(size IN (3,5)), started TEXT NOT NULL, ended TEXT,
 state TEXT NOT NULL CHECK(state IN ('active','won','lost','abandoned')),
 revision INTEGER NOT NULL DEFAULT 0, CHECK((state='active')=(ended IS NULL)));
CREATE UNIQUE INDEX IF NOT EXISTS single_active ON series(state) WHERE state='active';
CREATE TABLE IF NOT EXISTS matches(
 id INTEGER PRIMARY KEY, series_id INTEGER NOT NULL REFERENCES series(id),
 played TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('W','L','D','R')),
 points INTEGER NOT NULL CHECK(points BETWEEN -9999 AND 9999),
 note TEXT NOT NULL CHECK(length(note)<=1000));
CREATE INDEX IF NOT EXISTS by_series ON matches(series_id);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, path, now=clock):
        self.path = Path(path).resolve()
        self.now = now
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        if self.db.execute("PRAGMA user_version").fetchone()[0] > 2:
            self.close()
            raise ValueError("Esta base requiere una versión más reciente de Ranked Control.")
        self.db.executescript(SCHEMA)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:
                self.db.execute("ALTER TABLE series ADD COLUMN paused_at TEXT")
                self.db.execute("ALTER TABLE series ADD COLUMN paused_seconds REAL NOT NULL DEFAULT 0")
                self.db.execute("PRAGMA user_version = 2")

    def close(self):
        self.db.close()

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def all(self):
        groups = defaultdict(list)
        parse = datetime.fromisoformat
        for mid, sid, played, result, pts, note in self.db.execute("SELECT * FROM matches ORDER BY id"):
            groups[sid].append(Match(mid, parse(played), result, pts, note))
        rows = self.db.execute("""SELECT id, game, size, started, ended, state, revision,
                                  paused_at, paused_seconds FROM series ORDER BY id DESC""")
        return [Series(sid, game, size, parse(start), end and parse(end), state, rev,
                       tuple(groups[sid]), paused_at and parse(paused_at), paused_seconds)
                for sid, game, size, start, end, state, rev, paused_at, paused_seconds in rows]

    def start(self, game, size):
        if game not in GAMES or type(size) is not int or size not in (3, 5):
            raise ValueError("Selecciona el juego y el formato.")
        now = self.now()
        with self.db:
            cur = self.db.execute("""INSERT INTO series(game,size,started,state)
                SELECT ?,?,?,'active' WHERE NOT EXISTS(SELECT 1 FROM series WHERE state='active')""",
                                  (game, size, now.isoformat()))
            if not cur.rowcount:
                raise ValueError("Ya tienes una serie en progreso.")
            return Series(cur.lastrowid, game, size, now, None, "active", 0)

    def toggle_pause(self, s):
        if s.state != "active":
            raise ValueError("La serie ya terminó.")
        now = self.now()
        paused_at = now if s.paused_at is None else None
        seconds = s.paused_seconds
        if s.paused_at is not None:
            seconds += max(0, (now - s.paused_at).total_seconds())
        with self.db:
            cur = self.db.execute("""UPDATE series SET paused_at=?, paused_seconds=?, revision=revision+1
                                   WHERE id=? AND revision=? AND state='active'""",
                                  (paused_at and paused_at.isoformat(), seconds, s.id, s.revision))
            if not cur.rowcount:
                raise ValueError("La serie ya cambió. Actualiza la vista.")
        return replace(s, paused_at=paused_at, paused_seconds=seconds, revision=s.revision+1)

    def _save(self, s, matches, abandon=False):
        updated = replace(s, matches=matches, revision=s.revision+1)
        state = updated.result()
        if not state:
            latest = self.db.execute("SELECT max(id) FROM series").fetchone()[0]
            state = "abandoned" if abandon or s.state == "abandoned" or latest != s.id else "active"
        end = None if state == "active" else (s.ended or (self.now() if abandon else matches[-1].played))
        cur = self.db.execute("""UPDATE series SET state=?, ended=?, revision=revision+1
                               WHERE id=? AND revision=?""",
                              (state, end and end.isoformat(), s.id, s.revision))
        if not cur.rowcount:
            raise ValueError("El resultado ya se modificó. Actualiza la vista.")
        return replace(updated, state=state, ended=end)

    def add(self, s, outcome, points, note=""):
        if s.state != "active":
            raise ValueError("La serie ya terminó.")
        m = Match(0, self.now(), outcome, points, note)
        with self.db:
            cur = self.db.execute("""INSERT INTO matches(series_id,played,outcome,points,note)
                                  VALUES (?,?,?,?,?)""", (s.id, m.played.isoformat(), outcome, points, note))
            return self._save(s, s.matches + (replace(m, id=cur.lastrowid),))

    def edit(self, s, index, outcome, points, note=""):
        if not 0 <= index < len(s.matches):
            raise ValueError("Partida no encontrada.")
        m = replace(s.matches[index], outcome=outcome, points=points, note=note)
        with self.db:
            self.db.execute("UPDATE matches SET outcome=?,points=?,note=? WHERE id=? AND series_id=?",
                            (outcome, points, note, m.id, s.id))
            return self._save(s, s.matches[:index] + (m,) + s.matches[index+1:])

    def undo(self, s):
        if not s.matches:
            raise ValueError("Todavía no hay partidas.")
        with self.db:
            self.db.execute("DELETE FROM matches WHERE id=? AND series_id=?", (s.matches[-1].id, s.id))
            return self._save(s, s.matches[:-1])

    def abandon(self, s):
        if s.state != "active":
            raise ValueError("La serie ya terminó.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            return self._save(s, s.matches, True)

    def _destination(self, path):
        dest = Path(path).resolve()
        if dest == self.path or (dest.exists() and dest.samefile(self.path)):
            raise ValueError("Elige un archivo diferente a la base en uso.")
        return dest

    def backup(self, path):
        dest = self._destination(path)
        with NamedTemporaryFile(dir=dest.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            copy = sqlite3.connect(tmp)
            try:
                self.db.backup(copy)
            finally:
                copy.close()
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)

    def export(self, path):
        dest = self._destination(path)
        rows = self.all()
        if dest.suffix.lower() == ".json":
            dest.write_text(json.dumps([dict(asdict(s), score=s.score, net=s.net, unit=UNITS[s.game])
                                        for s in rows], default=datetime.isoformat, ensure_ascii=False, indent=2), "utf8")
            return
        if dest.suffix.lower() != ".csv":
            raise ValueError("Elige CSV o JSON.")
        with dest.open("w", encoding="utf-8-sig", newline="") as f:
            out = csv.writer(f)
            out.writerow("series_id game size started ended state score net unit match_id played outcome points note".split())
            for s in rows:
                base = [s.id, s.game, s.size, s.started.isoformat(), s.ended and s.ended.isoformat(),
                        s.state, s.score, s.net, UNITS[s.game]]
                if not s.matches:
                    out.writerow(base + [""] * 5)
                for m in s.matches:
                    note = m.note
                    if note.lstrip().startswith(("=", "+", "-", "@")) or note.startswith(("\t", "\r", "\n")):
                        note = "'" + note
                    out.writerow(base + [m.id, m.played.isoformat(), m.outcome, m.points, note])
