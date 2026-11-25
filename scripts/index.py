#!/usr/bin/env python3
"""Index a folder of your own footage.

  index.py scan FOLDER [--every 3] [--db DB] [--cache DIR]   extract keyframes, record files
  index.py pending [--limit 20] [--db DB]                     JSON list of frames still without a description
  index.py describe FILE.json [--db DB]                       store descriptions Claude wrote
  index.py stats [--db DB]
  index.py prune [--apply] [--db DB]                          drop index rows for files that no longer exist

describe JSON: [{"frame_id": 12, "description": "...", "tags": "a, b"}]
           or  [{"file": "clip.mp4", "ts": 3, "description": "...", "tags": "..."}]
Keyframes are small JPEGs in the cache folder. Nothing is uploaded anywhere.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, fts_on, paths, die

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts"}


def probe_duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", path], capture_output=True, text=True, check=True).stdout.strip()
        return float(out)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None


def drop_frames(con, video_id):
    ids = [r[0] for r in con.execute("SELECT id FROM frames WHERE video_id=?", (video_id,))]
    if fts_on(con):
        for i in ids:
            con.execute("DELETE FROM frames_fts WHERE rowid=?", (i,))
    con.execute("DELETE FROM frames WHERE video_id=?", (video_id,))


def extract(path, step, outdir):
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        os.remove(os.path.join(outdir, f))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", "fps=1/%s,scale=480:-2" % step,
                    "-q:v", "5", os.path.join(outdir, "f_%05d.jpg")], check=True)
    return sorted(os.listdir(outdir))


def cmd_scan(a):
    db, cache = paths(a.db, a.cache)
    con = connect(db)
    folder = os.path.abspath(a.folder)
    if not os.path.isdir(folder):
        die("not a folder: " + folder)
    new = skipped = failed = 0
    for root, _, files in os.walk(folder):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() not in VIDEO_EXT:
                continue
            p = os.path.join(root, name)
            st = os.stat(p)
            row = con.execute("SELECT * FROM videos WHERE path=?", (p,)).fetchone()
            if row and row["size"] == st.st_size and abs(row["mtime"] - st.st_mtime) < 1e-3 and row["step"] == a.every:
                skipped += 1
                continue
            dur = probe_duration(p)
            if not dur:
                print("skip (ffprobe could not read): " + p, file=sys.stderr)
                failed += 1
                continue
            if row:
                drop_frames(con, row["id"])
                con.execute("UPDATE videos SET size=?, mtime=?, duration=?, step=? WHERE id=?",
                            (st.st_size, st.st_mtime, dur, a.every, row["id"]))
                vid = row["id"]
            else:
                vid = con.execute("INSERT INTO videos(path,size,mtime,duration,step) VALUES(?,?,?,?,?)",
                                  (p, st.st_size, st.st_mtime, dur, a.every)).lastrowid
            outdir = os.path.join(cache, hashlib.sha1(p.encode()).hexdigest()[:12])
            try:
                thumbs = extract(p, a.every, outdir)
            except subprocess.CalledProcessError:
                print("skip (ffmpeg failed): " + p, file=sys.stderr)
                con.execute("DELETE FROM videos WHERE id=?", (vid,))
                failed += 1
                continue
            for i, t in enumerate(thumbs):
                con.execute("INSERT INTO frames(video_id, ts, thumb) VALUES(?,?,?)",
                            (vid, i * a.every, os.path.join(outdir, t)))
            con.commit()
            new += 1
            print("indexed %s (%.1fs, %d frames)" % (p, dur, len(thumbs)))
    con.commit()
    print("indexed %d, skipped %d unchanged, failed %d" % (new, skipped, failed))


def cmd_pending(a):
    con = connect(paths(a.db)[0])
    rows = con.execute("""SELECT f.id, v.path, f.ts, f.thumb FROM frames f JOIN videos v ON v.id=f.video_id
                          WHERE f.description IS NULL ORDER BY v.path, f.ts LIMIT ?""", (a.limit,)).fetchall()
    left = con.execute("SELECT COUNT(*) FROM frames WHERE description IS NULL").fetchone()[0]
    print(json.dumps({"remaining": left, "frames": [
        {"frame_id": r["id"], "file": r["path"], "ts": r["ts"], "thumb": r["thumb"]} for r in rows]}, indent=2))


def cmd_describe(a):
    con = connect(paths(a.db)[0])
    try:
        items = json.load(open(a.file, encoding="utf-8"))
    except (OSError, ValueError) as e:
        die("cannot read %s: %s" % (a.file, e))
    n = 0
    for it in items:
        desc = (it.get("description") or "").strip()
        if not desc:
            die("empty description in " + json.dumps(it))
        tags = it.get("tags", "")
        if isinstance(tags, list):
            tags = ", ".join(tags)
        fid = it.get("frame_id")
        if fid is None:
            r = con.execute("""SELECT f.id FROM frames f JOIN videos v ON v.id=f.video_id
                               WHERE (v.path=? OR v.path LIKE ?) AND f.ts=?""",
                            (it.get("file", ""), "%/" + os.path.basename(it.get("file", "")), float(it.get("ts", -1)))).fetchone()
            if not r:
                die("no frame for " + json.dumps(it))
            fid = r[0]
        if not con.execute("SELECT 1 FROM frames WHERE id=?", (fid,)).fetchone():
            die("unknown frame_id %s" % fid)
        con.execute("UPDATE frames SET description=?, tags=? WHERE id=?", (desc, tags, fid))
        if fts_on(con):
            con.execute("DELETE FROM frames_fts WHERE rowid=?", (fid,))
            con.execute("INSERT INTO frames_fts(rowid, description, tags) VALUES(?,?,?)", (fid, desc, tags))
        n += 1
    con.commit()
    print("described %d frames" % n)


def cmd_stats(a):
    con = connect(paths(a.db)[0])
    v = con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    f = con.execute("SELECT COUNT(*) FROM frames").fetchone()[0]
    d = con.execute("SELECT COUNT(*) FROM frames WHERE description IS NOT NULL").fetchone()[0]
    print("videos %d, frames %d, described %d, search %s" % (v, f, d, "fts5" if fts_on(con) else "like"))


def cmd_prune(a):
    con = connect(paths(a.db)[0])
    gone = [r for r in con.execute("SELECT id, path FROM videos") if not os.path.exists(r["path"])]
    for r in gone:
        print(("dropping " if a.apply else "would drop ") + r["path"])
        if a.apply:
            drop_frames(con, r["id"])
            con.execute("DELETE FROM videos WHERE id=?", (r["id"],))
    con.commit()
    if gone and not a.apply:
        print("dry run: add --apply to drop these rows (files are never deleted)")
    print("%d missing" % len(gone))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan"); s.add_argument("folder"); s.add_argument("--every", type=float, default=3.0)
    s.add_argument("--db"); s.add_argument("--cache"); s.set_defaults(fn=cmd_scan)
    s = sub.add_parser("pending"); s.add_argument("--limit", type=int, default=20); s.add_argument("--db"); s.set_defaults(fn=cmd_pending)
    s = sub.add_parser("describe"); s.add_argument("file"); s.add_argument("--db"); s.set_defaults(fn=cmd_describe)
    s = sub.add_parser("stats"); s.add_argument("--db"); s.set_defaults(fn=cmd_stats)
    s = sub.add_parser("prune"); s.add_argument("--apply", action="store_true"); s.add_argument("--db"); s.set_defaults(fn=cmd_prune)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
