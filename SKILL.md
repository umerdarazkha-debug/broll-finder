---
name: broll-finder
description: Build a local, searchable index of your own video footage and find the right b-roll fast. Extracts a keyframe every few seconds with ffmpeg, you (Claude) look at the frames and write a short description and tags for each, and a SQLite index (FTS5, or LIKE as fallback) answers searches like "hand typing on laptop" with file, timestamp and thumbnail, then cuts the matching segment with ffmpeg stream copy. Re-indexing skips files that have not changed. Use when the user says "find b-roll", "search my footage", "which clip has", "index my videos", "where is the shot of", "cut that clip out of my library".
---

# B-roll finder

Everything stays on the machine. Frames are small JPEGs in a cache folder. The index is one SQLite file.

Default location: `$BROLL_HOME` or `~/.broll-finder/` (index.sqlite plus frames/). Pass `--db` and `--cache` to use another place.

## 1. Index a folder

```bash
python3 scripts/index.py scan "/path/to/footage" --every 3
```

- Reads `.mp4 .mov .m4v .mkv .webm .avi .mts`, including sub-folders.
- Files already indexed with the same size, modified time and step are skipped. A changed file is re-extracted and its descriptions are cleared.
- Files ffprobe cannot read are reported and skipped.
- Large libraries: tell the user how many frames this makes (duration / step) before describing them all. Offer a bigger `--every` (5 or 10) for long clips.

## 2. Describe the frames (this is your job)

Repeat until `remaining` is 0:

1. `python3 scripts/index.py pending --limit 20` prints JSON with `frame_id`, `file`, `ts`, `thumb`.
2. Read each `thumb` image with the Read tool.
3. Write `/tmp`-style scratch JSON (use the scratchpad folder), one entry per frame:

```json
[{"frame_id": 12, "description": "Close-up of hands typing on a laptop at a wooden desk, warm light", "tags": "typing, laptop, hands, desk, close-up"}]
```

4. `python3 scripts/index.py describe batch.json`

Writing good descriptions:
- One sentence, plain words, what is visible: subject, action, setting, shot size (close-up, wide), light, colour.
- Tags are single words a person would search: objects, actions, places, mood. Add synonyms ("laptop, computer").
- Describe only what you can see. Do not invent names or brands. If readable text or a logo is on screen, say so.
- Do not describe audio. Frames carry no sound.

## 3. Search

```bash
python3 scripts/search.py "hand typing on laptop" --limit 5
```

Prints rank, file, start-end seconds, score, thumbnail path and description. Show the user the best matches and open the thumbnails with Read if they want to see them. Add `--json` for machine output. If nothing matches, try synonyms before saying there is no such shot. Frames not yet described cannot match: run step 2.

## 4. Cut the clip

```bash
python3 scripts/clip.py --query "hand typing on laptop" --rank 1 --pad 1 --out cut.mp4
# or exact times
python3 scripts/clip.py --file clip.mp4 --start 12 --end 18 --out cut.mp4
```

Stream copy, no re-encode, so it is fast and lossless. The cut starts at the keyframe before the start time, so it may begin a little early. It refuses to overwrite `--out` unless `--force`.

## Housekeeping

- `python3 scripts/index.py stats` shows counts and whether FTS5 or LIKE is in use.
- `python3 scripts/index.py prune` lists index rows for files that no longer exist. `--apply` removes the rows. It never deletes video files.

## Limits

- A frame every N seconds can miss a shot shorter than N seconds. Use a smaller `--every` for fast edits.
- Search quality depends on your descriptions.
- Segment end is start + step, not a detected scene boundary.
