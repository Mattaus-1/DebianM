#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
wallpaper=${1:?Escolha uma imagem}
test -f "$wallpaper"
mkdir -p "$HOME/.cache/wal" "$HOME/.local/state"
exec 9>"$HOME/.cache/wal/iridescent.lock"
flock 9
# Validate and generate colors before changing the visible wallpaper.
python3 "$HOME/.config/hypr/scripts/wal-palette.py" "$wallpaper"
# Waypaper already applied the image; its post-command only updates colors.
if [[ ${2:-} != --colors-only ]]; then
    swww img "$wallpaper" --transition-type fade --transition-duration 1
fi
state_tmp=$(mktemp "$HOME/.local/state/wallpaper-current.XXXXXX")
trap 'rm -f "$state_tmp"' EXIT
printf '%s\n' "$wallpaper" > "$state_tmp"
mv -f "$state_tmp" "$HOME/.local/state/wallpaper-current"
ln -sfn "$wallpaper" "$HOME/.cache/wal/current_wallpaper"
python3 "$HOME/.config/hypr/scripts/sync-palette.py"
python3 "$HOME/.config/hypr/scripts/waybar-kitty-sync.py" --already-locked || printf 'Falha ao atualizar Waybar/Kitty/CAVA\n' >&2
bash "$HOME/.config/hypr/scripts/btop-pywal-theme.sh" || printf 'Falha ao atualizar tema do btop\n' >&2
if pgrep -u "$UID" -x swaync >/dev/null; then timeout 3 swaync-client -rs >/dev/null 2>&1 || true; fi
