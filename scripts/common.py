"""Shared helpers for broll-finder. Stdlib only."""
from __future__ import annotations
import os, re, sqlite3, sys

DEFAULT_HOME = os.path.join(os.path.expanduser("~"), ".broll-finder")
STOP = set("a an the of on in with and or to at for from by is are".split())


def paths(db=None, cache=None):
    home = os.environ.get("BROLL_HOME", DEFAULT_HOME)
    return (db or os.path.join(home, "index.sqlite"), cache or os.path.join(home, "frames"))


def has_fts(con):
    if os.environ.get("BROLL_NO_FTS"):
        return False
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _fts_probe USING fts5(x)")
        con.execute("DROP TABLE IF EXISTS _fts_probe")
        return True
    except sqlite3.OperationalError:
        return False


def connect(db):
    d = os.path.dirname(os.path.abspath(db))
    os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS videos(
      id INTEGER PRIMARY KEY, path TEXT UNIQUE, size INTEGER, mtime REAL, duration REAL, step REAL);
    CREATE TABLE IF NOT EXISTS frames(
      id INTEGER PRIMARY KEY, video_id INTEGER, ts REAL, thumb TEXT,
      description TEXT, tags TEXT);
    CREATE INDEX IF NOT EXISTS frames_video ON frames(video_id);
    """)
    if has_fts(con):
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5("
                    "description, tags, tokenize='porter unicode61')")
    return con


def fts_on(con):
    r = con.execute("SELECT name FROM sqlite_master WHERE name='frames_fts'").fetchone()
    return bool(r) and not os.environ.get("BROLL_NO_FTS")


def query_tokens(q):
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOP]


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)
