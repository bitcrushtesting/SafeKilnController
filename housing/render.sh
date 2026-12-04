#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Render the housing pictures used by the README (and the Hackaday project)
# from safekiln.sc. Run it again after changing the model.
#
#   ./render.sh            # all three, into ../docs/images
#   ./render.sh front      # just one: front, back or inside
#
# Needs solidcraft-cli (ships with SolidCraft) on PATH.

set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
design="$here/safekiln.sc"
out="$here/../docs/images"
size=(--width 1600 --height 1200)

colours=(
  --body "Base:color=#3b3f45"
  --body "Barrier:color=#6b7078"
  --body "Hood:color=#d9d4c7"
  --body "Knob:color=#e2611f"
  --body "E1 heatsink:color=#2b2d30"
  --body "OLED module:color=#0b1626"
  --body "PCB:color=#1f6b3a"
  --body "G1 supply:color=#e9e9e9"
  --body "K1 relay:color=#1d4f9c"
  --body "V1 SSR:color=#2e3135"
  --body "X1 PE connector:color=#f0a020"
)
for g in "M20 gland 1" "M20 gland 2" "M20 locknut 1" "M20 locknut 2" \
         "M12 gland 1" "M12 gland 2" "M12 gland 3" \
         "M12 locknut 1" "M12 locknut 2" "M12 locknut 3"; do
  colours+=(--body "$g:color=#1b1c1e")
done

render() {
  local name="$1" camera="$2"; shift 2
  solidcraft-cli snapshot --in "$design" --out "$out/housing-$name.png" \
    "${size[@]}" --camera "$camera" --no-grid --no-axes --quality fine \
    "${colours[@]}" "$@" >/dev/null
  echo "housing-$name.png"
}

want="${1:-all}"
if [[ "$want" == all || "$want" == front ]]; then
  render front '{"target":[28,0,52],"yaw":-0.7,"pitch":0.5,"distance":330}'
fi
if [[ "$want" == all || "$want" == back ]]; then
  render back '{"target":[18,0,52],"yaw":2.4,"pitch":0.42,"distance":330}'
fi
if [[ "$want" == all || "$want" == inside ]]; then
  render inside '{"target":[28,0,52],"yaw":-0.7,"pitch":0.62,"distance":330}' \
    --body "Hood:opacity=0.12,color=#d9d4c7" \
    --body "Barrier:opacity=0.15,color=#6b7078" \
    --body "Base:opacity=0.35,color=#3b3f45"
fi
