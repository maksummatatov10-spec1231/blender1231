#!/usr/bin/env bash
# Full-quality render pass: three cameras, then numpy post-processing.
set -e
cd "$(dirname "$0")"
BL=${BL:-/home/user/bpy530/bl53}
say(){ echo "[$(date +%H:%M:%S)] $*"; }

say "hero";      $BL scripts/gen_amoeba.py -- --final --res 1400x1050 --samples 128 --suffix _hero
say "nucleus";   $BL scripts/gen_amoeba.py -- --final --res 1200x900  --samples 128 --cam nucleus --suffix _nucleus
say "vacuole";   $BL scripts/gen_amoeba.py -- --final --res 1200x900  --samples 128 --cam vac     --suffix _vacuole
say "postfx"
for f in renders/amoeba_hero.png renders/amoeba_nucleus.png renders/amoeba_vacuole.png; do
  $BL scripts/postfx.py -- "$f"
done
cp -f amoeba_proteus_hero.blend amoeba_proteus.blend
say "ALL DONE"
