#!/usr/bin/env bash
# Shoot THE GUARDIAN: 24 s vertical short inside Luanti + VoxeLibre, then grade,
# subtitle and score it with ffmpeg.  Everything is generated from code.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/out/luanti"
FILM="$ROOT/out/film"
SHARE="$HOME/.luanti"
OLD="$HOME/.minetest"
WORLD="$SHARE/worlds/skit"
GAME="$SHARE/games/voxelibre"
VL_URL="${VL_URL:-https://cdn.content.luanti.org/uploads/3e11bd7181.zip}"

W=810 H=1440 FPS=30 TAKE=25.0
FW=1080 FH=1920

mkdir -p "$OUT/stills" "$FILM/stills" "$WORLD/worldmods" "$SHARE/games"

MT="$(command -v luanti || command -v minetest || true)"
[ -n "$MT" ] || { echo "[film] no engine on PATH"; exit 1; }
echo "[film] engine: $MT ($("$MT" --version 2>&1 | head -1))"

VNUM="$("$MT" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -1)"
VMAJ="${VNUM%%.*}"; VMIN="${VNUM##*.}"
if [ "${VMAJ:-0}" -lt 5 ] || { [ "${VMAJ:-0}" -eq 5 ] && [ "${VMIN:-0}" -lt 10 ]; }; then
  echo "[film] engine $VNUM too old for VoxeLibre (need >= 5.10)"; exit 3
fi

# ---- the cast: generated from code, never drawn by hand
python3 "$ROOT/tools/mkcast.py" "$ROOT/luanti/skit"

# ---- VoxeLibre
if [ ! -d "$GAME" ] || [ ! -f "$GAME/game.conf" ]; then
  echo "[film] fetching VoxeLibre"
  curl -sL --retry 3 "$VL_URL" -o /tmp/vl.zip
  rm -rf /tmp/vlx && mkdir -p /tmp/vlx && unzip -qo /tmp/vl.zip -d /tmp/vlx
  TOP="$(ls /tmp/vlx | head -1)"
  echo "[film] zip top dir: $TOP"
  [ -f "/tmp/vlx/$TOP/game.conf" ] || { echo "[film] no game.conf"; exit 2; }
  rm -rf "$GAME" && mv "/tmp/vlx/$TOP" "$GAME"
fi
echo "[film] game: $(grep -m1 '^title' "$GAME/game.conf" 2>/dev/null) $(du -sh "$GAME" | cut -f1)"

# engines >= 5.10 read ~/.luanti, older ones ~/.minetest
mkdir -p "$OLD"
ln -sfn "$SHARE/games" "$OLD/games"
ln -sfn "$SHARE/worlds" "$OLD/worlds"
cp "$ROOT/luanti/minetest.conf" "$SHARE/minetest.conf"
cp "$ROOT/luanti/minetest.conf" "$OLD/minetest.conf"

# ---- the world (VoxeLibre needs an explicit seed and refuses the v6 mapgen)
rm -rf "$WORLD" && mkdir -p "$WORLD/worldmods"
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
grep -q '^seed' "$WORLD/map_meta.txt" || { echo "[film] map_meta has no seed"; exit 4; }
rm -rf "$WORLD/worldmods/skit"
cp -r "$ROOT/luanti/skit" "$WORLD/worldmods/skit"
ls -l "$WORLD/worldmods/skit/models" "$WORLD/worldmods/skit/textures" | sed 's/^/[film] /'

# ---- display
export DISPLAY=:99
Xvfb :99 -screen 0 ${W}x${H}x24 -ac >/dev/null 2>&1 & XVFB_PID=$!
sleep 1
openbox >/dev/null 2>&1 & WM_PID=$!
sleep 1
xdpyinfo -display :99 | grep -m1 dimensions | sed 's/^/[film] display /'

# ---- engine
export SDL_VIDEODRIVER=x11
"$MT" --go --gameid voxelibre --worldname skit --name Cam \
      > "$OUT/stdout.log" 2>&1 &
MT_PID=$!

echo "[film] waiting for the take marker"
for i in $(seq 1 240); do
  [ -f "$WORLD/skit_t0" ] && break
  kill -0 $MT_PID 2>/dev/null || { echo "[film] engine exited early"; break; }
  sleep 1
done
if [ ! -f "$WORLD/skit_t0" ]; then
  echo "[film] NO MARKER - the shoot refused to start"
  grep -a "FRAMING\|CLEARANCE\|CLASH\|framing\|clearance\|refusing\|step error" \
       "$OUT/stdout.log" | tail -30 || true
  tail -40 "$OUT/minetest.log" 2>/dev/null || true
  kill $MT_PID $WM_PID $XVFB_PID 2>/dev/null
  exit 2
fi

echo "[film] recording ${TAKE}s"
ffmpeg -hide_banner -loglevel error -y \
  -f x11grab -video_size ${W}x${H} -framerate $FPS -i :99 \
  -t $TAKE -c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p \
  "$OUT/take_raw.mp4"
REC=$?

# ---- quality gate: a black take or a dead server must fail the job loudly
if ! kill -0 $MT_PID 2>/dev/null; then
  echo "::error::engine died during the take"
  grep -a "ServerError" "$OUT/stdout.log" | head -3 || true
  FAIL=1
fi
if grep -aq "step error" "$OUT/stdout.log"; then
  echo "::error::actor step error:"
  grep -a "step error" "$OUT/stdout.log" | head -3
  FAIL=1
fi
if grep -aq "ServerError" "$OUT/stdout.log"; then
  echo "::error::lua error during the take:"
  grep -a "ServerError" "$OUT/stdout.log" | head -3
  FAIL=1
fi
# framing: the shoot itself reports how big the cast lands in frame
if ! grep -aq "\[skit\] clearance OK" "$OUT/stdout.log"; then
  echo "::error::bodies or scenery intersect during the take:"
  grep -a "CLASH\|CLEARANCE" "$OUT/stdout.log" | head -10
  FAIL=1
fi
if ! grep -aq "\[skit\] framing OK" "$OUT/stdout.log"; then
  echo "::error::characters are badly framed:"
  grep -a "FRAMING" "$OUT/stdout.log" | head -10
  FAIL=1
fi
grep -a "FRAMING\|framing OK" "$OUT/stdout.log" || true

YAVG="$(ffmpeg -hide_banner -nostats -i "$OUT/take_raw.mp4" \
        -vf "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null - 2>/dev/null \
        | awk -F= '/YAVG/{s+=$2;n++} END{if(n==0)print 0; else printf "%.1f", s/n}')"
echo "[film] take mean luma: ${YAVG:-0}"
if awk -v y="${YAVG:-0}" 'BEGIN{exit !(y < 12)}'; then
  echo "::error::the take is black (mean luma ${YAVG:-0}) - not shipping it"
  FAIL=1
fi
if [ "${FAIL:-0}" = "1" ]; then
  cp -f "$OUT/stdout.log" "$OUT/film_failed_stdout.log" 2>/dev/null || true
  kill $MT_PID $WM_PID $XVFB_PID 2>/dev/null
  exit 5
fi

# ---- a score, synthesised here: wind bed + two low drones
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "anoisesrc=color=brown:amplitude=0.10:duration=$TAKE:sample_rate=48000" \
  -f lavfi -i "sine=frequency=55:duration=$TAKE:sample_rate=48000" \
  -f lavfi -i "sine=frequency=82.5:duration=$TAKE:sample_rate=48000" \
  -filter_complex "\
[0:a]lowpass=f=700,volume=0.20[w];\
[1:a]volume=0.055[a1];\
[2:a]volume=0.030[a2];\
[w][a1][a2]amix=inputs=3:duration=first:normalize=0,\
afade=t=in:st=0:d=2.5,afade=t=out:st=21.5:d=3.5[o]" \
  -map "[o]" -c:a aac -b:a 128k -ac 2 "$FILM/bed.m4a" || true

# ---- grade: 9:16 at 1080x1920, Arabic dialogue burned in
echo "[film] arabic fonts available: $(fc-list :lang=ar 2>/dev/null | wc -l)"
( cd "$ROOT" && ffmpeg -hide_banner -loglevel error -y \
    -i "$OUT/take_raw.mp4" -i "$FILM/bed.m4a" \
    -filter_complex "[0:v]scale=${FW}:${FH}:flags=lanczos,setsar=1,subtitles=film/subs.ass[v]" \
    -map "[v]" -map 1:a -r 30 -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p \
    -c:a aac -b:a 128k -movflags +faststart -shortest \
    "$FILM/al-hami_1080x1920.mp4" ) || \
( cd "$ROOT" && ffmpeg -hide_banner -loglevel error -y \
    -i "$OUT/take_raw.mp4" \
    -filter_complex "[0:v]scale=${FW}:${FH}:flags=lanczos,setsar=1,subtitles=film/subs.ass[v]" \
    -map "[v]" -r 30 -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p \
    -movflags +faststart "$FILM/al-hami_1080x1920.mp4" )

for t in 1 4 7 10 13 16 19 22; do
  ffmpeg -hide_banner -loglevel error -y -ss "$t" -i "$FILM/al-hami_1080x1920.mp4" \
         -frames:v 1 "$FILM/stills/take_${t}.png" || true
done
ffmpeg -hide_banner -loglevel error -y -i "$FILM/al-hami_1080x1920.mp4" \
       -vf "fps=0.5,scale=300:-1,tile=4x3" -frames:v 1 "$FILM/sheet.png" || true
ffmpeg -hide_banner -loglevel error -y -ss 13 -i "$FILM/al-hami_1080x1920.mp4" \
       -frames:v 1 "$FILM/poster.png" || true
ffmpeg -hide_banner -loglevel error -y -i "$FILM/al-hami_1080x1920.mp4" \
       -vf "fps=10,scale=360:-1:flags=neighbor,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse" \
       "$FILM/al-hami.gif" || true

# ---- keep everything that made the film, next to the film
cp -f "$ROOT/film/subs.ass" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/models/"*.obj "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/textures/cast.png" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/cast.bbmodel" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/cast.lua" "$FILM/" 2>/dev/null || true
cp -f "$OUT/stdout.log" "$FILM/engine.log" 2>/dev/null || true
cat > "$FILM/README.txt" <<TXT
THE GUARDIAN / الْحَامِي
vertical short, 24 s, 1080x1920, 30 fps

made only by code:
  tools/mkcast.py   four characters (knight, mage, archer, captain) -> obj + pixel atlas
  luanti/skit       the keep, the blocking, the camera, the timing
  film/subs.ass     the dialogue, burned in by ffmpeg
  ffmpeg            capture, grade, score, subtitles

engine : Luanti + VoxeLibre (real world, real render, headless X)
TXT

kill $MT_PID 2>/dev/null; sleep 1; kill -9 $MT_PID 2>/dev/null
kill $WM_PID $XVFB_PID 2>/dev/null
echo "[film] recorder exit: $REC"
grep -a "\[skit\]" "$OUT/minetest.log" | tail -30 || true
ls -l "$FILM"
ffprobe -v error -show_entries format=duration,size -of default=nw=1 \
        "$FILM/al-hami_1080x1920.mp4" || true
