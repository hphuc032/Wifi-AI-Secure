"""Disk-backed evidence index. Temporary database is never released."""
import sqlite3
from collections import Counter

from .source import digest


class Lineage:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            PRAGMA cache_size=-8192;
            CREATE TABLE records(id TEXT PRIMARY KEY, source TEXT, ordinal INTEGER,
                                 UNIQUE(source,ordinal));
            CREATE TABLE seen(kind TEXT, key TEXT, source TEXT, label TEXT,
                              PRIMARY KEY(kind,key)) WITHOUT ROWID;
        """)
        self.stats = Counter(duplicate_rows=0, repeated_across_sources=0,
                             duplicate_features=0, conflicting_labels=0,
                             repeated_adjacent_pairs=0)
        self.previous = None

    def observe(self, kind, key, source, label=None):
        old = self.db.execute("SELECT source,label FROM seen WHERE kind=? AND key=?",
                              (kind, key)).fetchone()
        if old:
            self.stats[kind] += 1
            if kind == "duplicate_rows" and old[0] != source:
                self.stats["repeated_across_sources"] += 1
            if kind == "duplicate_features" and old[1] != label:
                self.stats["conflicting_labels"] += 1
        else:
            self.db.execute("INSERT INTO seen VALUES (?,?,?,?)", (kind, key, source, label))

    def add(self, source_id, row):
        key = digest([source_id, row.ordinal])
        self.db.execute("INSERT INTO records VALUES (?,?,?)", (key, source_id, row.ordinal))
        self.observe("duplicate_rows", row.checksum, source_id)
        features = digest(row.fields[:-1])
        self.observe("duplicate_features", features, source_id, row.fields[-1])
        if self.previous and self.previous[:2] == (source_id, row.ordinal - 1):
            self.observe("repeated_adjacent_pairs", digest([self.previous[2], features]), source_id)
        self.previous = source_id, row.ordinal, features
        return dict(id=key, source=source_id, ordinal=row.ordinal, offset=row.offset,
                    length=row.length, record_sha256=row.checksum, features_sha256=features)
