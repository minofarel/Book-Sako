#!/bin/bash
# Usage: bash scripts_tuto.sh [ajout|envoi ...]
# Rend chaque tutoriel en 4 morceaux parallèles (crf16), génère la bande-son,
# puis concatène + encode le livrable (crf20) avec l'audio.
set -e
NAMES=${@:-ajout envoi}
CH="$PWD/build/tuto"
mkdir -p "$CH" out
for N in $NAMES; do
  echo "=== $N : musique ==="
  python3 src/tuto_music.py $N out/tuto_${N}_music.wav
  echo "=== $N : rendu image ==="
  for i in 0 1 2 3; do
    python3 src/tuto.py $N "$CH/${N}_c$i.mp4" --chunk $i/4 > "$CH/${N}_c$i.log" 2>&1 &
  done
  wait
  printf "file '%s'\n" "$CH/${N}_c0.mp4" "$CH/${N}_c1.mp4" "$CH/${N}_c2.mp4" "$CH/${N}_c3.mp4" > "$CH/${N}_list.txt"
  ffmpeg -v error -y -f concat -safe 0 -i "$CH/${N}_list.txt" -i out/tuto_${N}_music.wav \
    -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -movflags +faststart \
    -c:a aac -b:a 192k -shortest out/tuto_${N}_9x16.mp4
  echo "=== $N : $(du -h out/tuto_${N}_9x16.mp4 | cut -f1) ==="
done
