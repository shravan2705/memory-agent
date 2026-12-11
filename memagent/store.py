"""Long-term memory in SQLite.

Each memory has:
  key         a slot like "user.cloud". A new memory with the same key replaces the
              old one (the old one is kept, marked superseded), so facts can change.
  text        the fact itself, in plain words
  importance  0..1, how much it matters
  created_at  used for recency

recall() ranks memories by   0.6 * relevance + 0.25 * recency + 0.15 * importance
(the "generative agents" recipe), so recent, important, on-topic facts win.
"""
from __future__ import annotations

import math
import re
import sqlite3
import time
from dataclasses import dataclass
from typing import List, Optional

DAY = 86400.0
STOP = set("a an the and or of to in on for with is are was be it my i me you your we our do does did "
           "what which who how why where when should can could would will that this at by from as".split())

W_RELEVANCE, W_RECENCY, W_IMPORTANCE = 0.6, 0.25, 0.15
HALF_LIFE_DAYS = 14.0


def words(text: str) -> set:
    out = set()
    for w in re.findall(r"[a-z0-9+#.]+", text.lower()):
        w = w.strip(".")
        if w and w not in STOP:
            out.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


@dataclass
class Memory:
    id: int
    key: str
    text: str
    importance: float
    created_at: float
    score: float = 0.0
    relevance: float = 0.0
    recency: float = 0.0


class MemoryStore:
    def __init__(self, path: str = "memory.db", clock=time.time):
        self.db = sqlite3.connect(path)
        self.clock = clock
        self.db.execute("""CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY, key TEXT, text TEXT, importance REAL,
            created_at REAL, superseded_by INTEGER)""")
        self.db.commit()

    def remember(self, key: str, text: str, importance: float = 0.5) -> int:
        importance = max(0.0, min(1.0, float(importance)))
        cur = self.db.execute("INSERT INTO memories (key, text, importance, created_at) VALUES (?,?,?,?)",
                              (key, text, importance, self.clock()))
        new_id = cur.lastrowid
        self.db.execute("UPDATE memories SET superseded_by=? WHERE key=? AND id<>? AND superseded_by IS NULL",
                        (new_id, key, new_id))
        self.db.commit()
        return new_id

    def active(self) -> List[Memory]:
        rows = self.db.execute("SELECT id, key, text, importance, created_at FROM memories "
                               "WHERE superseded_by IS NULL ORDER BY id").fetchall()
        return [Memory(*r) for r in rows]

    def history(self, key: str) -> List[str]:
        return [r[0] for r in self.db.execute("SELECT text FROM memories WHERE key=? ORDER BY id", (key,))]

    def recall(self, query: str, k: int = 3, min_relevance: float = 0.0) -> List[Memory]:
        q = words(query)
        now = self.clock()
        scored = []
        for m in self.active():
            m_words = words(m.text + " " + m.key.replace(".", " ").replace("_", " "))
            m.relevance = len(q & m_words) / math.sqrt(len(q) * len(m_words)) if q and m_words else 0.0
            age_days = max(0.0, (now - m.created_at) / DAY)
            m.recency = 0.5 ** (age_days / HALF_LIFE_DAYS)
            m.score = W_RELEVANCE * m.relevance + W_RECENCY * m.recency + W_IMPORTANCE * m.importance
            if m.relevance >= min_relevance:
                scored.append(m)
        return sorted(scored, key=lambda m: m.score, reverse=True)[:k]

    def forget(self, key: str) -> int:
        n = self.db.execute("DELETE FROM memories WHERE key=?", (key,)).rowcount
        self.db.commit()
        return n

    def close(self):
        self.db.close()
