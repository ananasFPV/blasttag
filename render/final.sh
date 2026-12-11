#!/bin/bash
cd /home/user/blasttag/render
for v in "exploded 128" "cutaway 160" "helmet 128"; do set -- $v; blender -b -P render.py -- /home/user/blasttag/out $1 $2 > /tmp/render_$1.log 2>&1; echo "$1 done $(date +%T)"; done
