#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
F=tests/fixtures
T="$(mktemp -d)"
mkdir -p "$T/footage/sub"
export BROLL_HOME="$T/home"
fail=0
expect() { if grep -qF -- "$3" <<<"$2"; then echo "ok   $1"; else echo "FAIL $1: missing '$3'"; fail=1; fi; }
refute() { if grep -qF -- "$3" <<<"$2"; then echo "FAIL $1: should not contain '$3'"; fail=1; else echo "ok   $1"; fi; }

# two tiny synthetic videos (coloured test patterns), 6 s each, keyframe every second
ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10:duration=6 -g 10 -pix_fmt yuv420p "$T/footage/desk.mp4"
ffmpeg -v error -y -f lavfi -i testsrc2=size=320x240:rate=10:duration=6 -g 10 -pix_fmt yuv420p "$T/footage/sub/street.mp4"
echo "not a video" > "$T/footage/notes.txt"
echo "garbage" > "$T/footage/broken.mp4"

run_search_suite() { # label
  out=$(python3 scripts/search.py "hand typing on laptop" --limit 5)
  first=$(grep -E '^1\. ' <<<"$out")
  expect "$1-top-file" "$first" "desk.mp4  0.0-3.0s"
  expect "$1-thumb" "$out" "f_00001.jpg"
  refute "$1-street-night-not-matched" "$out" "headlights"
  out=$(python3 scripts/search.py "night street cars" --limit 3)
  expect "$1-street" "$(grep -E '^1\. ' <<<"$out")" "street.mp4  0.0-3.0s"
  out=$(python3 scripts/search.py "submarine" --limit 3)
  expect "$1-nomatch" "$out" "no matches"
}

out=$(python3 scripts/index.py scan "$T/footage" --every 3 2>&1)
expect scan-count "$out" "indexed 2, skipped 0 unchanged, failed 1"
expect scan-frames "$out" "2 frames"
refute scan-ignores-txt "$out" "notes.txt"
out=$(python3 scripts/index.py pending --limit 10)
expect pending-all "$out" '"remaining": 4'
out=$(python3 scripts/search.py "laptop"); expect undescribed-search "$out" "no matches"

out=$(python3 scripts/index.py describe $F/descriptions.json); expect describe "$out" "described 4 frames"
out=$(python3 scripts/index.py pending); expect pending-none "$out" '"remaining": 0'
out=$(python3 scripts/index.py stats); expect fts "$out" "search fts5"
run_search_suite fts

# ranking: typing frame beats the coffee-laptop frame, which beats nothing
out=$(python3 scripts/search.py "typing on laptop" --limit 5)
expect rank1 "$(grep -E '^1\. ' <<<"$out")" "desk.mp4  0.0-3.0s"
expect rank2-is-laptop-or-typing "$(grep -E '^2\. ' <<<"$out")" "desk.mp4  3.0-6.0s"

# LIKE fallback gives the same top hit
out=$(BROLL_NO_FTS=1 python3 scripts/index.py stats); expect like-mode "$out" "search like"
BROLL_NO_FTS=1 run_search_suite like

# incremental: second scan skips both
out=$(python3 scripts/index.py scan "$T/footage" --every 3 2>&1)
expect rescan-skip "$out" "indexed 0, skipped 2 unchanged"
out=$(python3 scripts/index.py pending); expect descriptions-kept "$out" '"remaining": 0'

# change one file (mtime): only that file is re-indexed, its descriptions reset, the other kept
touch -t 203001010000 "$T/footage/desk.mp4"
out=$(python3 scripts/index.py scan "$T/footage" --every 3 2>&1)
expect changed-reindex "$out" "indexed 1, skipped 1 unchanged"
out=$(python3 scripts/index.py pending); expect changed-pending "$out" '"remaining": 2'
out=$(python3 scripts/search.py "headlights"); expect other-file-kept "$out" "street.mp4"
out=$(python3 scripts/search.py "keyboard"); expect changed-file-reset "$out" "no matches"

# clip: stream copy of best match
python3 scripts/index.py describe $F/descriptions.json >/dev/null
out=$(python3 scripts/clip.py --query "headlights night street" --out "$T/cut.mp4")
expect clip-msg "$out" "street.mp4 0.0-3.0s"
d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$T/cut.mp4")
python3 -c "import sys; d=float(sys.argv[1]); sys.exit(0 if 2.0<=d<=4.5 else 1)" "$d" && echo "ok   clip-duration ($d s)" || { echo "FAIL clip duration $d"; fail=1; }
python3 scripts/clip.py --query "headlights" --out "$T/cut.mp4" >/dev/null 2>&1 && { echo "FAIL overwrote existing out"; fail=1; } || echo "ok   clip-no-overwrite"
python3 scripts/clip.py --query "submarine" --out "$T/none.mp4" >/dev/null 2>&1 && { echo "FAIL clip for no match"; fail=1; } || echo "ok   clip-nomatch-fails"
[ -e "$T/none.mp4" ] && { echo "FAIL none.mp4 created"; fail=1; }

# prune is dry-run by default
rm "$T/footage/sub/street.mp4"
out=$(python3 scripts/index.py prune); expect prune-dry "$out" "dry run"
out=$(python3 scripts/index.py stats); expect prune-kept "$out" "videos 2"
python3 scripts/index.py prune --apply >/dev/null
out=$(python3 scripts/index.py stats); expect prune-applied "$out" "videos 1"

[ $fail -eq 0 ] && echo "ALL PASS" || { echo "FAILED"; exit 1; }
