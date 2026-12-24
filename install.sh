#!/usr/bin/env bash
# dhikr-hooks installer: finds your AI agents, installs the plugin into them, then sets it up.
#   curl -fsSL https://raw.githubusercontent.com/YahyaZekry/dhikr-hooks/main/install.sh | bash
#   ... | bash -s -- setup      (only change your choices)
set -euo pipefail

REPO="${DHIKR_HOOKS_REPO:-YahyaZekry/dhikr-hooks}"
REF="${DHIKR_HOOKS_REF:-main}"
CMD="${1:-install}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "dhikr-hooks needs Python 3.9 or newer. Install python3 and run this again." >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
  echo "dhikr-hooks needs Python 3.9 or newer (found $(python3 --version 2>&1))." >&2
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
for f in dhikr_setup.py dhikr_hooks.py; do
  curl -fsSL "https://raw.githubusercontent.com/${REPO}/${REF}/${f}" -o "${tmp}/${f}"
done

export DHIKR_HOOKS_SOURCE="${DHIKR_HOOKS_SOURCE:-$REPO}"
# Read answers from the keyboard even though this script arrives through a pipe.
if [ -r /dev/tty ]; then
  python3 "${tmp}/dhikr_setup.py" "$CMD" < /dev/tty
else
  python3 "${tmp}/dhikr_setup.py" "$CMD"
fi
