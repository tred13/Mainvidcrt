#!/usr/bin/env bash
# Shoot NIGHT SHIFT: a 75 s vertical comedy inside Luanti +
# VoxeLibre, with recorded dialogue, then grade, subtitles and score it with
# ffmpeg.  Every image and every sound is generated from code.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/out/luanti"
FILM="$ROOT/out/film"
SHARE="$HOME/.luanti"
OLD="$HOME/.minetest"
WORLD="$SHARE/worlds/skit"
GAME="$SHARE/games/voxelibre"
VL_URL="${VL_URL:-https://cdn.content.luanti.org/uploads/3e11bd7181.zip}"

W=1080 H=1920 FPS=30     # capture at the final size: no upscale, no softening
DUR=77.0                 # length of the timeline
TAKE=79.5                # we record a little past the end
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

# ---- everything the film is made of, generated from code, in order
python3 "$ROOT/tools/mkcast.py" "$ROOT/luanti/skit"
python3 "$ROOT/tools/scenery.py"
python3 "$ROOT/tools/motion.py"   || { echo "[film] the physics would put a body through the floor"; exit 4; }
python3 "$ROOT/tools/camera.py"   || { echo "[film] a shot would cut a body or shoot through the set"; exit 4; }
for f in cast.lua motion.lua camera.lua scenery.lua lines.lua; do
  [ -f "$ROOT/luanti/skit/$f" ] || { echo "[film] missing $f"; exit 4; }
done

# ---- the dialogue: subtitles, lip sync and the audio mix from one table
python3 "$ROOT/tools/script.py"
[ -f "$ROOT/luanti/skit/lines.lua" ] || { echo "[film] no lines.lua"; exit 4; }
VOICE_BYTES="$(du -cb "$ROOT"/film/vo/*.wav | tail -1 | cut -f1)"
echo "[film] dialogue: $(ls "$ROOT"/film/vo/*.wav | wc -l) recorded lines, $VOICE_BYTES bytes"
[ "$VOICE_BYTES" -gt 500000 ] || { echo "[film] the recorded dialogue is missing"; exit 4; }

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
[ -f "$WORLD/worldmods/skit/lines.lua" ] || { echo "[film] lines.lua did not ship"; exit 4; }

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

echo "[film] waiting for the take marker (pre-flight in the engine)"
for i in $(seq 1 360); do
  [ -f "$WORLD/skit_t0" ] && break
  kill -0 $MT_PID 2>/dev/null || { echo "[film] engine exited early"; break; }
  sleep 1
done
if [ ! -f "$WORLD/skit_t0" ]; then
  echo "[film] NO MARKER - the shoot refused to start"
  grep -a "FRAMING\|CLEARANCE\|CLASH\|framing\|clearance\|refusing\|step error\|cast failed\|build_set" \
       "$OUT/stdout.log" | tail -40 || true
  tail -40 "$OUT/minetest.log" 2>/dev/null || true
  kill $MT_PID $WM_PID $XVFB_PID 2>/dev/null
  exit 2
fi

# how far behind the timeline the first captured frame lands
T0="$(cat "$WORLD/skit_t0")"
START="$(date +%s.%N)"
SHIFT="$(python3 -c "import sys;print(max(0.0,min(2.0,float(sys.argv[1])-float(sys.argv[2]))))" "$START" "$T0")"
echo "[film] capture starts ${SHIFT}s after T0 - dialogue and subtitles will be shifted by that"

echo "[film] recording ${TAKE}s"
ffmpeg -hide_banner -loglevel error -y \
  -f x11grab -video_size ${W}x${H} -framerate $FPS -draw_mouse 0 -i :99 \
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
if ! grep -aq "\[skit\] clearance OK" "$OUT/stdout.log"; then
  echo "::error::bodies or scenery intersect during the take:"
  grep -a "CLASH\|CLEARANCE" "$OUT/stdout.log" | head -12
  FAIL=1
fi
if ! grep -aq "\[skit\] framing OK" "$OUT/stdout.log"; then
  echo "::error::characters are badly framed:"
  grep -a "FRAMING" "$OUT/stdout.log" | head -12
  FAIL=1
fi
grep -a "FRAMING\|framing OK\|CLEARANCE\|clearance OK" "$OUT/stdout.log" || true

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

# ---- the dialogue track, cut from film/vo with the measured shift
python3 "$ROOT/tools/script.py" --shift "$SHIFT"
( cd "$ROOT" && ffmpeg -hide_banner -loglevel error -y \
    $(tr '\n' ' ' < film/mix.args) \
    -filter_complex "$(cat film/mix.filter)" -map "[voice]" \
    -c:a pcm_s16le "$OUT/voice.wav" ) || { echo "::error::voice mix failed"; exit 6; }
ffprobe -v error -show_entries format=duration -of default=nw=1 "$OUT/voice.wav" | sed 's/^/[film] voice /'

# ---- a score, synthesised here: wind bed + two low drones
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "anoisesrc=color=brown:amplitude=0.09:duration=$TAKE:sample_rate=48000" \
  -f lavfi -i "sine=frequency=55:duration=$TAKE:sample_rate=48000" \
  -f lavfi -i "sine=frequency=82.5:duration=$TAKE:sample_rate=48000" \
  -filter_complex "[0:a]lowpass=f=650,volume=0.24[w];\
[1:a]volume=0.050[a1];\
[2:a]volume=0.028[a2];\
[w][a1][a2]amix=inputs=3:duration=first:normalize=0,\
afade=t=in:st=0:d=3.0,afade=t=out:st=70:d=6.0[o]" \
  -map "[o]" -c:a pcm_s16le "$OUT/bed.wav" || true

LEN="$(python3 -c "import sys;print(max(20.0,float(sys.argv[1])-float(sys.argv[2])))" "$DUR" "$SHIFT")"
echo "[film] cutting the film to ${LEN}s"

# ---- grade: 9:16 at 1080x1920, English dialogue burned in, voices + score
ffmpeg -hide_banner -loglevel error -y \
  -i "$OUT/take_raw.mp4" -i "$OUT/voice.wav" -i "$OUT/bed.wav" \
  -filter_complex "[0:v]setsar=1,format=yuv420p,\
subtitles=$ROOT/film/subs.ass:fontsdir=$ROOT/film/fonts,\
fade=t=out:st=74.2:d=2.8[v];\
[2:a]volume=0.32[b];\
[1:a][b]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]" \
  -map "[v]" -map "[a]" -t "$LEN" -r 30 \
  -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -tune animation \
  -c:a aac -b:a 160k -movflags +faststart \
  "$FILM/night-shift_1080x1920.mp4" || { echo "::error::encode failed"; exit 7; }

DUR_OUT="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$FILM/night-shift_1080x1920.mp4")"
echo "[film] finished film: ${DUR_OUT}s"
if awk -v d="$DUR_OUT" 'BEGIN{exit !(d < 70)}'; then
  echo "::error::the film is shorter than a minute (${DUR_OUT}s)"
  exit 8
fi

for t in 2 7 14 22 27 30 36 41 50 56 60 64; do
  ffmpeg -hide_banner -loglevel error -y -ss "$t" -i "$FILM/night-shift_1080x1920.mp4" \
         -frames:v 1 "$FILM/stills/take_${t}.png" || true
done
ffmpeg -hide_banner -loglevel error -y -i "$FILM/night-shift_1080x1920.mp4" \
       -vf "fps=0.16,scale=300:-1,tile=4x3" -frames:v 1 "$FILM/sheet.png" || true
ffmpeg -hide_banner -loglevel error -y -ss 60 -i "$FILM/night-shift_1080x1920.mp4" \
       -frames:v 1 "$FILM/poster.png" || true
ffmpeg -hide_banner -loglevel error -y -i "$FILM/night-shift_1080x1920.mp4" \
       -vf "fps=8,scale=360:-1:flags=neighbor,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse" \
       "$FILM/night-shift.gif" || true

# ---- keep everything that made the film, next to the film
cp -f "$ROOT/film/subs.ass" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/models/"*.obj "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/textures/"*.png "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/cast.bbmodel" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/cast.lua" "$FILM/" 2>/dev/null || true
cp -f "$ROOT/luanti/skit/lines.lua" "$FILM/" 2>/dev/null || true
cp -f "$ROOT"/film/vo/*.wav "$FILM/" 2>/dev/null || true
cp -f "$OUT/voice.wav" "$OUT/bed.wav" "$FILM/" 2>/dev/null || true
cp -f "$OUT/stdout.log" "$FILM/engine.log" 2>/dev/null || true
cp -f "$OUT/take_raw.mp4" "$FILM/take_raw_1080x1920.mp4" 2>/dev/null || true
cat > "$FILM/README.txt" <<TXT
NIGHT SHIFT
vertical short, 75 s, 1080x1920, 30 fps, English dialogue

A guard is posted in front of a haystack for the night.  A wolf, a sheep and a
chicken all want to sleep in it.  He rolls a bale at the wolf and it rolls back
over him; he props a plank and trips over it; the chicken walks round him; the
wolf simply lies down in the hay.  By the time the relief guard arrives, the
guard has given up and joined them.  Nobody is hurt.  That is the whole film.

made only by code:
  tools/mkcast.py   9 rigs from box lists (bo and nan, people on the vanilla
                    player proportions; wick the wolf, wooly the sheep, pip the
                    chicken; a bale, a net, a plank)
  tools/motion.py   the physics: gravity 26, restitution, contact, rope tension,
                    sampled at 30 Hz - no hand-placed keys anywhere
  tools/camera.py   every frame of every shot solved, then the eight corners of
                    every subject projected back into the frame; a shot that
                    would cut a body, or a lens that would sit inside the set,
                    stops the build
  tools/scenery.py  the field, one block at a time; the camera department uses
                    the same list to keep the set out of the way
  tools/script.py   one table of dialogue -> subtitles, jaw sync, audio mix
  film/vo/*.wav     the recorded voices (Bo, Nan)
  ffmpeg            capture, grade, score, subtitles

self-checks that gate the build:
  [skit] framing OK      every subject is inside the frame, corner by corner
  [skit] clearance OK    no body sinks into another body or into the set
  luma gate              a black take is never shipped
TXT

kill $MT_PID 2>/dev/null; sleep 1; kill -9 $MT_PID 2>/dev/null
kill $WM_PID $XVFB_PID 2>/dev/null
echo "[film] recorder exit: $REC"
grep -a "\[skit\]" "$OUT/minetest.log" | tail -40 || true
ls -l "$FILM"
ffprobe -v error -show_entries format=duration,size -of default=nw=1 \
        "$FILM/night-shift_1080x1920.mp4" || true
