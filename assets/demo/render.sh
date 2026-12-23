#!/usr/bin/env bash
# Re-render assets/demo.gif from demo.html (needs chromium and ffmpeg).
set -euo pipefail
cd "$(dirname "$0")"
frames=$(mktemp -d)
trap 'rm -rf "$frames"' EXIT
for i in $(seq 0 185); do
  t=$(awk "BEGIN{print $i/12}")
  printf '%s %s\n' "$i" "$t"
done | xargs -P 8 -n 2 sh -c '
  chromium --headless=new --disable-gpu --hide-scrollbars --window-size=960,440 \
    --virtual-time-budget=300 --user-data-dir="'"$frames"'/profile-$0" \
    --screenshot="'"$frames"'/$(printf %04d "$0").png" "file://$PWD/demo.html?t=$1" >/dev/null 2>&1'
ffmpeg -loglevel error -y -framerate 12 -i "$frames/%04d.png" \
  -vf "split[a][b];[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle" \
  -loop 0 ../demo.gif
echo "wrote assets/demo.gif"
