#!/bin/sh
# Encode render.py's transparent frames as two looping GIFs whose background matches GitHub's light and dark pages.
#   encode_gif.sh <frames dir> <output prefix>      -> <prefix>-dark.gif, <prefix>-light.gif   (needs ffmpeg)
set -e
for t in dark:0x0d1117 light:0xffffff; do
	name=${t%%:*}; bg=${t##*:}
	ffmpeg -v error -y -framerate 20 -i "$1/f%03d.png" -filter_complex \
		"color=$bg:s=960x640:r=20[bg];[bg][0:v]overlay=shortest=1:format=auto,scale=720:-1:flags=lanczos,split[a][b];\
[a]palettegen=max_colors=144:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" \
		-loop 0 "$2-$name.gif"
done
