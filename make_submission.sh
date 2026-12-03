#!/usr/bin/env bash
# Build the course submission: ./make_submission.sh TeamName [other-video]
# Packs every committed file: code, config, tests, docs, the report PDF, eval results
# and the demo video (docs/RunCheck_demo.mp4). Pass a video only to add a different one.
set -euo pipefail
team=${1:?usage: $0 TeamName [other-video]}
video=${2:-}
[ -z "$video" ] || [ -f "$video" ] || { echo "video not found: $video" >&2; exit 1; }
cd "$(dirname "$0")"
[ -z "$(git status --porcelain)" ] || echo "warning: uncommitted changes are NOT included" >&2

out="$PWD/$team.zip"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git archive --format=tar --prefix="$team/" HEAD | tar -x -C "$tmp"
[ -z "$video" ] || cp "$video" "$tmp/$team/demo_video.${video##*.}"
rm -f "$out"
(cd "$tmp" && zip -qr "$out" "$team")
echo "wrote $out ($(du -h "$out" | cut -f1))"
