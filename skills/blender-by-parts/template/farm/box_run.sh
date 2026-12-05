#!/bin/bash
# box_run.sh N : render worker N's frames, zip them, and leave a DONE file.
#
# Unpack the package into /workspace/job, then start long work in the background:
#   cd /workspace/job && nohup bash box_run.sh 1 > box.log 2>&1 < /dev/null &
#
# Settings: WORK (folder), BLENDER (skip download when set), PY (default "python3").
WORK="${WORK:-/workspace/job}"
PY="${PY:-python3}"
N="$1"
cd "$WORK" || exit 2

BLENDER_VERSION=$("$PY" -c "import json;print(json.load(open('farm_job.json')).get('blender_version','3.6.23'))")
BLENDER="${BLENDER:-}"
if [ -z "$BLENDER" ]; then
  BLENDER_MAJOR_MINOR=$("$PY" -c "v='$BLENDER_VERSION'.split('.');print('.'.join(v[:2]))")
  CACHE_BASE=/workspace
  if [ ! -d "$CACHE_BASE" ] || [ ! -w "$CACHE_BASE" ]; then
    CACHE_BASE=/tmp
  fi
  TARBALL="$CACHE_BASE/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
  BLENDER_DIR="$CACHE_BASE/blender-${BLENDER_VERSION}-linux-x64"
  BLENDER="$BLENDER_DIR/blender"
  if [ ! -x "$BLENDER" ]; then
    if [ ! -f "$TARBALL" ]; then
      URL="https://download.blender.org/release/Blender${BLENDER_MAJOR_MINOR}/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
      echo "[farm] downloading $URL"
      curl -fL --retry 3 -o "$TARBALL" "$URL" || exit 2
    fi
    tar -xJf "$TARBALL" -C "$CACHE_BASE" || exit 2
  fi
fi

FRAMES=$("$PY" -c "import json;print(json.load(open('farm_job.json'))['frames']['$N'])")
Q=$("$PY" -c "import json;print(json.load(open('farm_job.json'))['quality'])")
ARGS=$("$PY" -c "import json;print(json.load(open('farm_job.json')).get('build_args','--mode shot'))")
rm -f DONE "frames_${N}.zip"
date +%s > t0
"$BLENDER" -b --factory-startup --python-exit-code 1 -P build.py -- $ARGS --frames "$FRAMES" --quality "$Q" --out "out_$N" --skip-done > "run_$N.log" 2>&1
RENDER_STATUS=$?
echo "blender exit $RENDER_STATUS" > "status_$N.txt"
"$PY" -c "import glob,zipfile; files=sorted(glob.glob('out_$N/*.png')); z=zipfile.ZipFile('frames_$N.zip','w',zipfile.ZIP_DEFLATED); [z.write(f) for f in files]; z.close(); print(len(files))" > "count_$N.txt"
ZIP_STATUS=$?
date +%s > t1
COUNT=$(cat "count_$N.txt" 2>/dev/null || echo 0)
ELAPSED=$(( $(cat t1) - $(cat t0) ))
echo "worker $N: $COUNT frames, blender exit $RENDER_STATUS, zip exit $ZIP_STATUS, $ELAPSED s" > DONE
cat DONE
if [ "$ZIP_STATUS" -ne 0 ]; then
  exit "$ZIP_STATUS"
fi
exit "$RENDER_STATUS"
