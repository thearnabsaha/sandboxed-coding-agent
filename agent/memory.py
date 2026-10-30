"""External long-term memory (MemGPT-style 'archival' tier): every observation is written to SQLite
with an FTS5 index; the context manager retrieves relevant past observations by BM25."""
from __future__ import annotations
import re, sqlite3

class MemoryStore:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS obs USING fts5(step UNINDEXED, tool UNINDEXED, args, content)")

    def add(self, step: int, tool: str, args: str, content: str):
        self.db.execute("INSERT INTO obs VALUES (?,?,?,?)", (step, tool, args, content))
        self.db.commit()

    def search(self, query: str, k=2, exclude_steps=()):
        terms = [t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", query)][:20]
        if not terms:
            return []
        q = " OR ".join(f'"{t}"' for t in dict.fromkeys(terms))
        rows = self.db.execute("SELECT step, tool, args, content FROM obs WHERE obs MATCH ? ORDER BY bm25(obs) LIMIT ?",
                               (q, k + len(exclude_steps))).fetchall()
        return [r for r in rows if r[0] not in exclude_steps][:k]

    def count(self):
        return self.db.execute("SELECT count(*) FROM obs").fetchone()[0]
