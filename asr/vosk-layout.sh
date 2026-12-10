#!/bin/sh
# Lay out a Nabaztag Kaldi model (asr/kaldi-nabaztag-*.tar.xz, extracted)
# the way Vosk expects it (am/, conf/, graph/, ivector/), with symbolic links.
# usage: vosk-layout.sh <extracted kaldi-nabaztag model dir> <vosk model dir>
set -e
src=$(cd "$1" && pwd); dst="$2"
mkdir -p "$dst/am" "$dst/conf" "$dst/ivector"
ln -sfn "$src/model/final.mdl" "$dst/am/final.mdl"
ln -sfn "$src/model/tree" "$dst/am/tree"
ln -sfn "$src/model/graph" "$dst/graph"
cp "$src/conf/mfcc_hires.conf" "$dst/conf/mfcc.conf"
cat > "$dst/conf/model.conf" <<CONF
--min-active=200
--max-active=7000
--beam=13.0
--lattice-beam=6.0
--acoustic-scale=1.0
--frame-subsampling-factor=3
--endpoint.silence-phones=$(cat "$src/model/graph/phones/silence.csl")
--endpoint.rule2.min-trailing-silence=0.5
--endpoint.rule3.min-trailing-silence=1.0
--endpoint.rule4.min-trailing-silence=2.0
CONF
for f in final.ie final.dubm final.mat global_cmvn.stats; do ln -sfn "$src/extractor/$f" "$dst/ivector/$f"; done
cp "$src/ivectors_test_hires/conf/splice.conf" "$dst/ivector/splice.conf"
cp "$src/ivectors_test_hires/conf/online_cmvn.conf" "$dst/ivector/online_cmvn.conf"
