#!/usr/bin/env python3
"""Cut a segment with ffmpeg stream copy (no re-encode).

  clip.py --query "hand typing on laptop" [--rank 1] [--pad 0] --out cut.mp4 [--db DB]
  clip.py --file clip.mp4 --start 3 --end 6 --out cut.mp4

Stream copy cuts at the nearest keyframe before the start time, so the cut can begin
a little early and the length can be off by up to one GOP. Re-encode yourself if you need frame accuracy.
Refuses to overwrite an existing --out unless --force.
"""
from __future__ import annotations
import argparse, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, paths, die
from search import search


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query"); ap.add_argument("--rank", type=int, default=1)
    ap.add_argument("--file"); ap.add_argument("--start", type=float); ap.add_argument("--end", type=float)
    ap.add_argument("--pad", type=float, default=0.0, help="seconds added each side")
    ap.add_argument("--out", required=True); ap.add_argument("--db"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.query:
        con = connect(paths(a.db)[0])
        hits = search(con, a.query, max(a.rank, 1))
        if len(hits) < a.rank:
            die("no match at rank %d for %r" % (a.rank, a.query), 1)
        h = hits[a.rank - 1]
        src, start, end = h["path"], h["ts"], h["ts"] + h["step"]
    elif a.file and a.start is not None and a.end is not None:
        src, start, end = a.file, a.start, a.end
    else:
        die("give --query, or --file with --start and --end")
    if not os.path.exists(src):
        die("source file missing: " + src)
    if end <= start:
        die("end must be after start")
    start = max(0.0, start - a.pad)
    end = end + a.pad
    if os.path.exists(a.out) and not a.force:
        die("%s exists (use --force)" % a.out)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % start, "-i", src, "-t", "%.3f" % (end - start),
                    "-c", "copy", "-avoid_negative_ts", "make_zero", a.out], check=True)
    print("cut %s %.1f-%.1fs -> %s" % (src, start, end, a.out))


if __name__ == "__main__":
    main()
