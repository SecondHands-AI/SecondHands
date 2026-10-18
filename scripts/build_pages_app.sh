#!/usr/bin/env bash
# Rebuild docs/app/, the static GitHub Pages copy of the tracker UI (VITE_REPLAY=1).
# Keeps docs/app/replays/ (recorded by scripts/record_replays.py) and replaces the rest:
# relative asset paths, the site theme script, and the "Replay" page title.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
(cd "$root/ui" && VITE_REPLAY=1 bun --bun vite build --base ./ --outDir "$out" --emptyOutDir)
rm -rf "$root/docs/app/assets"
cp -R "$out/assets" "$root/docs/app/assets"
cp "$out/motionvitals-mark.svg" "$root/docs/app/motionvitals-mark.svg"
perl -pe 's#<meta charset="UTF-8" />#<meta charset="UTF-8" />\n    <script src="../theme.js"></script>#; s#<title>MotionVitals AI</title>#<title>MotionVitals AI · Replay</title>#' \
    "$out/index.html" > "$root/docs/app/index.html"
echo "docs/app rebuilt"
