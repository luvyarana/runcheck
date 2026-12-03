#!/usr/bin/env bash
# Build the course submission: ./make_submission.sh TeamName path/to/demo.mp4
# Packs every committed file (code, config, tests, docs, report PDF, eval results) plus the video.
set -euo pipefail
team=${1:?usage: $0 TeamName demo-video}
video=${2:?usage: $0 TeamName demo-video}
[ -f "$video" ] || { echo "video not found: $video" >&2; exit 1; }
cd "$(dirname "$0")"
[ -z "$(git status --porcelain)" ] || echo "warning: uncommitted changes are NOT included" >&2

out="$PWD/$team.zip"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git archive --format=tar --prefix="$team/" HEAD | tar -x -C "$tmp"
cp "$video" "$tmp/$team/demo_video.${video##*.}"
rm -f "$out"
(cd "$tmp" && zip -qr "$out" "$team")
echo "wrote $out ($(du -h "$out" | cut -f1))"
