#!/usr/bin/env bash
# Measures a reel for the reel-critic and director skills: format, audio, still stretches and
# beats (`reelforge motion`, the same measure `reelforge render` stops on), a contact sheet and
# frames with the zones the Instagram interface covers drawn in red.
#
# Usage, from the project (a folder with reelforge.toml, or below one):
#   measure.sh <post | reel.mp4> [--out <folder>] [seconds…]
#
# A post name is looked up with `reelforge info --json`: the reel is
# <renders>/<post>/reel.mp4, or <examples>/<post>/reel.mp4 for a trial post, and its texts are the
# copy.json of the post in one of the states (or next to the trial post). The output folder is
# `critique/` next to the reel unless --out names another. The extra seconds (for example the
# middle of each scene) give more frames with the zones, after 0, 0.5, 1, 2 and 3.
set -euo pipefail

fail() {
	echo "measure.sh: $*" >&2
	exit 1
}

[[ $# -ge 1 ]] || fail "usage: measure.sh <post | reel.mp4> [--out <folder>] [seconds…]"
target=$1
shift
out=""
if [[ ${1:-} == "--out" ]]; then
	[[ $# -ge 2 ]] || fail "--out needs a folder"
	out=$2
	shift 2
fi

for tool in ffmpeg ffprobe python3; do
	command -v "$tool" >/dev/null 2>&1 || fail "$tool is not on PATH"
done
if ! command -v reelforge >/dev/null 2>&1; then
	fail "the reelforge command is not on PATH: install it at the plugin's version" \
		"(uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v<version>)"
fi

copy=""
if [[ -f $target ]]; then
	reel=$target
else
	# A post: its folders come from the project's configuration, never from fixed paths.
	info=$(reelforge info --json) || fail "reelforge info failed: no project here, or a broken brand pack"
	found=$(
		printf '%s' "$info" | python3 -c '
import json, os, sys
info, post = json.load(sys.stdin), sys.argv[1]
folders = [info["folders"]["renders"], info["folders"]["examples"]]
reel = next((os.path.join(f, post, "reel.mp4") for f in folders
             if f and os.path.isfile(os.path.join(f, post, "reel.mp4"))), "")
texts = [state["path"] for state in info["states"].values()] + [info["folders"]["examples"]]
copy = next((os.path.join(f, post, "copy.json") for f in texts
             if f and os.path.isfile(os.path.join(f, post, "copy.json"))), "")
print(reel)
print(copy)
print(" or ".join(os.path.join(f, post, "reel.mp4") for f in folders if f))
' "$target"
	)
	reel=$(sed -n 1p <<<"$found")
	copy=$(sed -n 2p <<<"$found")
	[[ -n $reel ]] || fail "no reel for $target: neither $(sed -n 3p <<<"$found") exists (reelforge render $target)"
fi

folder=$(cd "$(dirname "$reel")" && pwd)
# A trial post keeps its texts next to the reel.
[[ -n $copy || ! -f $folder/copy.json ]] || copy="$folder/copy.json"
[[ -n $out ]] || out="$folder/critique"
mkdir -p "$out"

duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$reel")
video=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate -of csv=p=0 "$reel")
volume=$(ffmpeg -i "$reel" -af volumedetect -vn -f null - 2>&1 | grep -oE "mean_volume: [-0-9.]+ dB" || echo "no audio")

echo "reel: $reel"
echo "copy: ${copy:-not found}"
if [[ -f $folder/reel/index.html ]]; then
	echo "project: $folder/reel/index.html (scene times in data-start and data-duration)"
else
	echo "project: not found"
fi
echo "video (width,height,fps): $video"
echo "audio: $volume"

# Still stretches, beats and thresholds: the measure `reelforge render` stops on.
reelforge motion "$reel"

# Contact sheet: 2 frames per second, 6 per row, read left to right.
frames=$(awk -v d="$duration" 'BEGIN { print int(d * 2 + 0.999) }')
rows=$(((frames + 5) / 6))
ffmpeg -v error -y -i "$reel" -vf "fps=2,scale=270:-1,tile=6x$rows" -frames:v 1 "$out/contact-sheet.png"

# Full-height frames with Meta's zones in red: 14% at the top, 35% at the bottom, 6% on the sides.
# The strictest percentages around: the text that matters stays out of the red.
safe="drawbox=x=0:y=0:w=iw:h=ih*0.14:color=red@0.35:t=fill,drawbox=x=0:y=ih*0.65:w=iw:h=ih*0.35:color=red@0.35:t=fill,drawbox=x=0:y=0:w=iw*0.06:h=ih:color=red@0.35:t=fill,drawbox=x=iw*0.94:y=0:w=iw*0.06:h=ih:color=red@0.35:t=fill"
for t in 0 0.5 1 2 3 "$@"; do
	ffmpeg -v error -y -ss "$t" -i "$reel" -frames:v 1 -vf "$safe,scale=540:-1" "$out/frame-${t}s.png"
done
echo "images: $out/contact-sheet.png and $out/frame-<seconds>s.png for 0 0.5 1 2 3 $*"
