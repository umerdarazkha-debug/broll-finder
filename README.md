# broll-finder

Years of footage, no way to find "the shot of hands typing on a laptop". This skill indexes your own clips locally and searches them by what is on screen.

## How it works

1. `scripts/index.py scan` extracts a keyframe every N seconds (ffmpeg) and records file, timestamp and duration in SQLite.
2. Claude looks at the frames in batches and writes a one-line description and tags for each.
3. `scripts/search.py "query"` returns file, timestamp, thumbnail and description, best first (FTS5 with stemming, LIKE fallback).
4. `scripts/clip.py` cuts the segment with ffmpeg stream copy.

Re-scans skip unchanged files (same size and modified time).

## Install

```bash
git clone https://github.com/umerdarazkha-debug/broll-finder ~/.claude/skills/broll-finder
```

Copy to `~/.claude/skills/broll-finder/`. Needs `python3` (3.9+, stdlib only), `ffmpeg`, `ffprobe`.

## Limits

- Describing frames uses Claude's vision, so a big library costs tokens. Use a larger `--every` for long footage.
- Stream-copy cuts land on keyframes.
- No audio or speech search.

## Tests

`bash tests/run.sh`. Makes two small test-pattern videos with ffmpeg, indexes them, inserts fixture descriptions, and checks ranking, the LIKE fallback, incremental skipping, clipping and prune dry-run.

## License

MIT
