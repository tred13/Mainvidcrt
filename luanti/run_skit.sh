#!/usr/bin/env bash
# Shoot the crusader knight inside Luanti + VoxeLibre on a headless X display.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/out/luanti"
SHARE="$HOME/.luanti"
OLD="$HOME/.minetest"
WORLD="$SHARE/worlds/skit"
GAME="$SHARE/games/voxelibre"
VL_URL="${VL_URL:-https://cdn.content.luanti.org/uploads/3e11bd7181.zip}"
W=1280 H=720 FPS=30 TAKE=4.8

mkdir -p "$OUT/stills" "$WORLD/worldmods" "$SHARE/games"

MT="$(command -v luanti || command -v minetest || true)"
[ -n "$MT" ] || { echo "[skit] no engine on PATH"; exit 1; }
echo "[skit] engine: $MT ($("$MT" --version 2>&1 | head -1))"

VNUM="$("$MT" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -1)"
VMAJ="${VNUM%%.*}"; VMIN="${VNUM##*.}"
if [ "${VMAJ:-0}" -lt 5 ] || { [ "${VMAJ:-0}" -eq 5 ] && [ "${VMIN:-0}" -lt 10 ]; }; then
  echo "[skit] engine $VNUM too old for VoxeLibre 0.92 (need >= 5.10)"; exit 3
fi

# ---- the character: generated from code, never hand drawn
python3 "$ROOT/tools/mkcharacter.py" "$ROOT/luanti/skit"

# ---- VoxeLibre
if [ ! -d "$GAME" ] || [ ! -f "$GAME/game.conf" ]; then
  echo "[skit] fetching VoxeLibre"
  curl -sL --retry 3 "$VL_URL" -o /tmp/vl.zip
  rm -rf /tmp/vlx && mkdir -p /tmp/vlx && unzip -qo /tmp/vl.zip -d /tmp/vlx
  TOP="$(ls /tmp/vlx | head -1)"
  echo "[skit] zip top dir: $TOP"
  [ -f "/tmp/vlx/$TOP/game.conf" ] || { echo "[skit] no game.conf"; exit 2; }
  rm -rf "$GAME" && mv "/tmp/vlx/$TOP" "$GAME"
fi
echo "[skit] game: $(grep -m1 '^title' "$GAME/game.conf" 2>/dev/null) $(du -sh "$GAME" | cut -f1)"

# engines >= 5.10 read ~/.luanti, older ones ~/.minetest
mkdir -p "$OLD"
ln -sfn "$SHARE/games" "$OLD/games"
ln -sfn "$SHARE/worlds" "$OLD/worlds"
cp "$ROOT/luanti/minetest.conf" "$SHARE/minetest.conf"
cp "$ROOT/luanti/minetest.conf" "$OLD/minetest.conf"

# ---- the world
rm -rf "$WORLD" && mkdir -p "$WORLD/worldmods"
# VoxeLibre reads the world seed before anything else and dies on a missing one,
# and it disallows the v6 mapgen, so the world is v7 with an explicit seed.
printf '%s\n' \
  'gameid = voxelibre' \
  'world_name = skit' \
  'backend = sqlite3' \
  'player_backend = sqlite3' \
  'auth_backend = sqlite3' \
  'mod_storage_backend = sqlite3' \
  'enable_damage = false' \
  'creative_mode = true' \
  'mg_name = v7' \
  "seed = ${SKIT_SEED:-20261112}" \
  'mg_flags = caves,dungeons,light,decorations,biomes,ores' \
  '[end_of_params]' > "$WORLD/map_meta.txt"
grep -q '^seed' "$WORLD/map_meta.txt" || { echo "[skit] map_meta has no seed"; exit 4; }
rm -rf "$WORLD/worldmods/skit"
cp -r "$ROOT/luanti/skit" "$WORLD/worldmods/skit"
ls -l "$WORLD/worldmods/skit/models" "$WORLD/worldmods/skit/textures" | sed 's/^/[skit] /'

# ---- display
export DISPLAY=:99
Xvfb :99 -screen 0 ${W}x${H}x24 -ac >/dev/null 2>&1 & XVFB_PID=$!
sleep 1
openbox >/dev/null 2>&1 & WM_PID=$!
sleep 1
xdpyinfo -display :99 | grep -m1 dimensions | sed 's/^/[skit] display /'

# ---- engine
export SDL_VIDEODRIVER=x11
"$MT" --go --gameid voxelibre --worldname skit --name Cam \
      > "$OUT/stdout.log" 2>&1 &
MT_PID=$!

echo "[skit] waiting for the take marker"
for i in $(seq 1 200); do
  [ -f "$WORLD/skit_t0" ] && break
  kill -0 $MT_PID 2>/dev/null || { echo "[skit] engine exited early"; break; }
  sleep 1
done
if [ ! -f "$WORLD/skit_t0" ]; then
  echo "[skit] NO MARKER - log tail:"
  tail -40 "$OUT/minetest.log" 2>/dev/null || true
  kill $MT_PID $WM_PID $XVFB_PID 2>/dev/null
  exit 2
fi

echo "[skit] recording ${TAKE}s"
sleep 0.4
ffmpeg -hide_banner -loglevel error -y \
  -f x11grab -video_size ${W}x${H} -framerate $FPS -i :99 \
  -t $TAKE -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p \
  "$OUT/scene.mp4"
REC=$?

for t in 0.4 1.2 1.9 2.8 3.8; do
  ffmpeg -hide_banner -loglevel error -y -i "$OUT/scene.mp4" \
         -ss "$t" -frames:v 1 "$OUT/stills/take_${t}.png" || true
done
ffmpeg -hide_banner -loglevel error -y -i "$OUT/scene.mp4" \
       -vf "fps=2,scale=320:-1,tile=6x3" -frames:v 1 "$OUT/stills/sheet.png" || true
ffmpeg -hide_banner -loglevel error -y -i "$OUT/scene.mp4" \
       -vf "fps=12,scale=480:-1:flags=neighbor,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse" \
       "$OUT/scene.gif" || true

cp -f "$WORLD/skit_t0" "$OUT/skit_t0" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/models/crusader.obj" "$OUT/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/textures/crusader.png" "$OUT/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/crusader.bbmodel" "$OUT/" 2>/dev/null || true

kill $MT_PID 2>/dev/null; sleep 1; kill -9 $MT_PID 2>/dev/null
kill $WM_PID $XVFB_PID 2>/dev/null
echo "[skit] recorder exit: $REC"
grep -a "\[skit\]" "$OUT/minetest.log" | tail -25 || true
ls -l "$OUT"
