#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# The packager sets the program this launcher starts.
PROGRAM=LibertyPatrol-Setup.exe
TITLE='Liberty Patrol Setup'
if [[ "${1:-}" == --help ]]; then
  printf '%s\n' "$TITLE (Wine)" "Usage: ./$(basename -- "${BASH_SOURCE[0]}") [EXISTING_WINE_PREFIX] [WINE_RUNNER]" 'Or set WINEPREFIX and WINE. No prefix, registry or trust-store changes are made by this launcher.'
  exit 0
fi
PREFIX="${1:-${WINEPREFIX:-}}"
RUNNER="${2:-${WINE:-wine}}"
if [[ -z "$PREFIX" ]]; then
  if command -v zenity >/dev/null 2>&1; then
    PREFIX="$(zenity --file-selection --directory --title='Choose the existing Wine prefix used for GTA IV')" || exit 1
  elif command -v kdialog >/dev/null 2>&1; then
    PREFIX="$(kdialog --getexistingdirectory "$HOME" --title 'Choose the existing GTA IV Wine prefix')" || exit 1
  elif [[ -t 0 ]]; then
    read -r -p 'Existing GTA IV Wine prefix: ' PREFIX
  else
    printf '%s\n' "Choose an existing prefix: ./$(basename -- "${BASH_SOURCE[0]}") /path/to/prefix /path/to/wine" >&2
    exit 2
  fi
fi
[[ "$PREFIX" = /* && -d "$PREFIX/drive_c" && -f "$PREFIX/system.reg" ]] || { printf '%s\n' 'Select an existing absolute Wine prefix, not the GTA IV game folder. This launcher does not create prefixes.' >&2; exit 2; }
if [[ "$RUNNER" == */* ]]; then
  [[ -x "$RUNNER" ]] || { printf '%s\n' 'The selected Wine runner is not executable.' >&2; exit 2; }
else
  RUNNER="$(command -v "$RUNNER")" || { printf '%s\n' 'Wine is missing. Select the Wine runner used by your game.' >&2; exit 2; }
fi
[[ -f "$HERE/$PROGRAM" && -f "$HERE/runtime/python.exe" ]] || { printf '%s\n' 'Extract the complete archive before launching.' >&2; exit 2; }
cd -- "$HERE"
export WINEPREFIX="$PREFIX"
# A native Linux Steam keeps its library lists outside the Wine prefix, so pass them in.
export LP_SETUP_STEAM_ROOTS="${LP_SETUP_STEAM_ROOTS:-$(printf '%s\n' "$HOME/.steam/steam" "$HOME/.local/share/Steam" "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")}"
exec "$RUNNER" "$HERE/$PROGRAM"
