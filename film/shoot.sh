#!/usr/bin/env bash
# NIGHT SHIFT v7 - rendered by our own rasteriser, in CI, frame by frame.
#
# No engine, no window server, no screen capture: tools/render.py draws every
# pixel from the same box rigs, the same physics samples and the same solved
# camera that the checks read.  1080x1920, 30 fps, nearest sampling, no
# mipmaps, no HUD, no cursor, no upscale.
set -u
set -o pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
FILM="out/film"
FRAMES="film/frames"
FPS=30
LEN=75.0                 # final length of the cut, seconds
NFRAMES="$(python3 -c "print(int($LEN*$FPS))")"
JOBS="${JOBS:-$(nproc)}"

mkdir -p "$FILM" "$FILM/stills"
rm -rf "$FRAMES"

echo "[film] python $(python3 -V 2>&1 | cut -d' ' -f2), $JOBS render jobs"

# ---- everything the film is made of, generated from code, in order
python3 tools/mkcast.py luanti/skit || exit 2
python3 tools/skins.py             || exit 2
python3 tools/scenery.py           || exit 2
python3 tools/motion.py            || { echo "::error::the physics would put a body through the floor"; exit 3; }
python3 tools/camera.py            || { echo "::error::a shot would cut a body or shoot through the set"; exit 3; }
python3 tools/script.py            || exit 3
for f in film/subs.ass film/skins/bo.png film/skins/wick.png film/skins/pip.png; do
  [ -f "$f" ] || { echo "::error::missing $f"; exit 4; }
done
VOICE_BYTES="$(du -cb film/vo/*.wav | tail -1 | cut -f1)"
echo "[film] dialogue: $(ls film/vo/*.wav | wc -l) recorded lines, $VOICE_BYTES bytes"
[ "$VOICE_BYTES" -gt 500000 ] || { echo "::error::the recorded dialogue is missing"; exit 4; }

# ---- the picture: every frame, drawn here
echo "[film] drawing $NFRAMES frames"
T0=$(date +%s)
python3 tools/render.py --range 0 "$NFRAMES" -j "$JOBS" || { echo "::error::the renderer failed"; exit 5; }
T1=$(date +%s)
GOT="$(ls "$FRAMES" | wc -l)"
echo "[film] $GOT frames in $((T1-T0))s ($(( (T1-T0) / (NFRAMES>0?NFRAMES:1) ))s/frame... ok)"
[ "$GOT" -eq "$NFRAMES" ] || { echo "::error::expected $NFRAMES frames, got $GOT"; exit 5; }

# ---- the voices, cut from film/vo by the same table that wrote the subtitles
( ffmpeg -hide_banner -loglevel error -y \
    $(tr '\n' ' ' < film/mix.args) \
    -filter_complex "$(cat film/mix.filter)" -map "[voice]" \
    -c:a pcm_s16le out/voice.wav ) || { echo "::error::voice mix failed"; exit 6; }

# ---- a score, synthesised here: a wind bed and two low drones
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "anoisesrc=color=brown:amplitude=0.09:duration=$LEN:sample_rate=48000" \
  -f lavfi -i "sine=frequency=55:duration=$LEN:sample_rate=48000" \
  -f lavfi -i "sine=frequency=82.5:duration=$LEN:sample_rate=48000" \
  -filter_complex "[0:a]lowpass=f=650,volume=0.24[w];\
[1:a]volume=0.050[a1];\
[2:a]volume=0.028[a2];\
[w][a1][a2]amix=inputs=3:duration=first:normalize=0,\
afade=t=in:st=0:d=3.0,afade=t=out:st=70:d=5.0[o]" \
  -map "[o]" -c:a pcm_s16le out/bed.wav || { echo "::error::score failed"; exit 6; }

# ---- the cut: dialogue burned in, fade to black, voices and score mixed
ffmpeg -hide_banner -loglevel error -y \
  -framerate $FPS -i "$FRAMES/%05d.png" -i out/voice.wav -i out/bed.wav \
  -filter_complex "[0:v]format=yuv420p,\
subtitles=$ROOT/film/subs.ass:fontsdir=$ROOT/film/fonts,\
fade=t=out:st=72.6:d=2.4[v];\
[2:a]volume=0.32[b];\
[1:a][b]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]" \
  -map "[v]" -map "[a]" -t "$LEN" -r $FPS \
  -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -tune animation \
  -c:a aac -b:a 160k -movflags +faststart \
  "$FILM/night-shift_1080x1920.mp4" || { echo "::error::encode failed"; exit 7; }

DUR_OUT="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$FILM/night-shift_1080x1920.mp4")"
SIZE_OUT="$(stat -c%s "$FILM/night-shift_1080x1920.mp4")"
WH="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$FILM/night-shift_1080x1920.mp4")"
echo "[film] finished: ${DUR_OUT}s, ${WH}, ${SIZE_OUT} bytes"
[ "$WH" = "1080x1920" ] || { echo "::error::wrong frame size $WH"; exit 8; }
python3 - "$DUR_OUT" <<'PY' || exit 8
import sys
d = float(sys.argv[1])
if d < 70.0:
    print("::error::the film is shorter than a minute (%.2fs)" % d)
    sys.exit(1)
PY

# ---- a black frame is never shipped
YAVG="$(ffmpeg -hide_banner -nostats -i "$FILM/night-shift_1080x1920.mp4" \
        -vf "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null - 2>/dev/null \
        | awk -F= '/YAVG/{s+=$2;n++} END{if(n==0)print 0; else printf "%.1f", s/n}')"
echo "[film] mean luma: ${YAVG:-0}"
awk -v y="${YAVG:-0}" 'BEGIN{exit !(y < 12)}' && { echo "::error::the film is black"; exit 9; }

# ---- stills, a contact sheet, a poster, a gif
for t in 2 7 14 22 27 30 36 41 50 56 60 64; do
  ffmpeg -hide_banner -loglevel error -y -ss "$t" -i "$FILM/night-shift_1080x1920.mp4" \
         -frames:v 1 "$FILM/stills/take_${t}.png" || true
done
ffmpeg -hide_banner -loglevel error -y -i "$FILM/night-shift_1080x1920.mp4" \
       -vf "fps=0.16,scale=300:-1:flags=neighbor,tile=4x3" -frames:v 1 "$FILM/sheet.png" || true
ffmpeg -hide_banner -loglevel error -y -ss 64 -i "$FILM/night-shift_1080x1920.mp4" \
       -frames:v 1 "$FILM/poster.png" || true
ffmpeg -hide_banner -loglevel error -y -i "$FILM/night-shift_1080x1920.mp4" \
       -vf "fps=8,scale=360:-1:flags=neighbor,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse" \
       "$FILM/night-shift.gif" || true

# ---- the paper trail, next to the film
cp -f film/subs.ass "$FILM/" 2>/dev/null || true
cp -f film/skins/*.png "$FILM/" 2>/dev/null || true
cp -f luanti/skit/cast.lua luanti/skit/lines.lua "$FILM/" 2>/dev/null || true
cp -f film/vo/*.wav "$FILM/" 2>/dev/null || true
cat > "$FILM/README.txt" <<'TXT'
NIGHT SHIFT
vertical short, 75 s, 1080x1920, 30 fps, English dialogue

A guard is posted in front of a haystack for the night.  A wolf, a sheep and a
chicken all want to sleep in it.  He rolls a bale at the wolf and it rolls back
over him; he props a plank and trips over it; the chicken walks round him; the
wolf simply stands in the hay and waits him out.  By the time the relief guard
arrives, the guard has given up.  Nobody is hurt.  That is the whole film.

made only by code:
  tools/mkcast.py   9 rigs from box lists; bo and nan on the vanilla player
                    proportions (head 8x8x8, body 8x12x4, arms and legs 4x12x4)
  tools/skins.py    real 64x64 skins: head (0,0), body (16,16), right arm
                    (40,16), left arm (32,48), right leg (0,16), left leg
                    (16,48).  One face, on the front, and nowhere else.
  tools/motion.py   the physics: gravity, restitution, contact, sampled at
                    30 Hz - no hand-placed keys anywhere
  tools/camera.py   one lens per shot, solved once and then held: a tripod,
                    not a drone.  Every frame is then projected back into the
                    frame, body by body; a shot that would cut a body, or a
                    lens inside the set, stops the build
  tools/render.py   the picture: our own rasteriser.  Nearest sampling, per
                    face UVs into the skin, flat light, no mipmaps, no fog, no
                    HUD, no crosshair, no cursor, no upscale
  tools/script.py   one table of dialogue -> subtitles, audio mix
  film/vo/*.wav     the recorded voices (Bo, Nan)
  ffmpeg            subtitles, score, encode

self-checks that gate the build:
  [camera] shots that clip the subject: 0
  [continuity] clashes: 0
  frame count, resolution, duration, mean luma
TXT

rm -rf "$FRAMES"
ls -l "$FILM"
echo "[film] done"
