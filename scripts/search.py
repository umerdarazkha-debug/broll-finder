#!/usr/bin/env python3
"""Search the broll index.

  search.py "hand typing on laptop" [--limit 5] [--db DB] [--json]

Prints file, timestamp, score, thumbnail path and description, best first.
Uses SQLite FTS5 (bm25, porter stemming) when available, otherwise LIKE matching.
"""
from __future__ import annotations
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, fts_on, paths, query_tokens, die


def search(con, q, limit=5):
    toks = query_tokens(q)
    if not toks:
        return []
    if fts_on(con):
        match = " OR ".join('"%s"*' % t for t in toks)
        rows = con.execute("""SELECT f.id, v.path, f.ts, f.thumb, f.description, f.tags, v.step, bm25(frames_fts, 1.0, 2.0) AS score
                              FROM frames_fts JOIN frames f ON f.id=frames_fts.rowid JOIN videos v ON v.id=f.video_id
                              WHERE frames_fts MATCH ? ORDER BY score LIMIT ?""", (match, limit)).fetchall()
        return [dict(r, score=round(-r["score"], 3)) for r in rows]
    rows = con.execute("""SELECT f.id, v.path, f.ts, f.thumb, f.description, f.tags, v.step FROM frames f
                          JOIN videos v ON v.id=f.video_id WHERE f.description IS NOT NULL""").fetchall()
    out = []
    for r in rows:
        text = ((r["description"] or "") + " " + (r["tags"] or "")).lower()
        tagtext = (r["tags"] or "").lower()
        score = sum(1.0 for t in toks if t in text) + sum(0.5 for t in toks if t in tagtext)
        if score:
            out.append(dict(r, score=score))
    out.sort(key=lambda x: (-x["score"], x["path"], x["ts"]))
    return out[:limit]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--db")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    db = paths(a.db)[0]
    if not os.path.exists(db):
        die("no index at %s. Run index.py scan first." % db)
    con = connect(db)
    hits = search(con, a.query, a.limit)
    if a.json:
        print(json.dumps(hits, indent=2))
        return
    if not hits:
        print("no matches (frames need descriptions: run index.py pending)")
        return
    for i, h in enumerate(hits, 1):
        end = h["ts"] + h["step"]
        print("%d. %s  %.1f-%.1fs  score %s" % (i, h["path"], h["ts"], end, h["score"]))
        print("   thumb: %s" % h["thumb"])
        print("   %s" % h["description"])


if __name__ == "__main__":
    main()
