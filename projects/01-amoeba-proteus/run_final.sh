#!/usr/bin/env bash
# Final render pass: hero + top views + post-processing.
set -e
cd "$(dirname "$0")"
BL=${BL:-/home/user/bpy530/bl53}
say(){ echo "[$(date +%H:%M:%S)] $*"; }

say "hero";  $BL scripts/gen_amoeba2.py -- --res 900x675 --samples 28 --cam hero --suffix _hero
say "top";   $BL scripts/gen_amoeba2.py -- --res 900x675 --samples 24 --cam top  --suffix _top
say "postfx"; $BL scripts/postfx.py -- renders/amoeba2_hero.png
cp -f amoeba_proteus_v2_hero.blend amoeba_proteus.blend
say "ALL DONE"
