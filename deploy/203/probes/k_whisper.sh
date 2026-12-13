# N6: how fast faster-whisper hears a language outside SenseVoice on this Intel Mac.
# A French sentence spoken by the system voice, then one by the gateway's recogniser.
set -a; . $HOME/pen-hub/shared/env; set +a
export HF_HUB_DISABLE_XET=1
cd $HOME/pen-hub/shared
PY=$HOME/pen-hub/current/.venv/bin/python
W=$(mktemp -d)
echo "voices: $(say -v '?' | grep -E '^(Am.elie|Thomas|Kyoko|Tingting|Samantha) ' | awk '{print $1, $2}' | tr '\n' ';')"
say -v Thomas -o $W/fr.aiff "Bonjour, je voudrais un verre d eau" || say -o $W/fr.aiff "Bonjour, je voudrais un verre d eau"
ffmpeg -loglevel error -y -i $W/fr.aiff -ar 16000 -ac 1 $W/fr.wav
echo "clip: $(ffprobe -v error -show_entries format=duration -of csv=p=0 $W/fr.wav) s"
wall0=$(date +%s)
$PY -c "
import sys, time
t = time.perf_counter()
from faster_whisper import WhisperModel
m = WhisperModel('base', device='cpu', compute_type='int8')
loaded = time.perf_counter()
segments, info = m.transcribe(sys.argv[1], language='fr')
first = next(segments, None)
done = time.perf_counter()
rest = ' '.join(s.text for s in segments)
t2 = time.perf_counter()
segments2, _ = m.transcribe(sys.argv[1], language='fr')
warm0 = time.perf_counter()
warm = ' '.join(s.text for s in segments2)
warm1 = time.perf_counter()
print(f'model load {loaded - t:.1f} s; first decode {done - loaded:.1f} s (first segment at {first and round(first.start + 0, 1)}); warm decode {warm1 - warm0:.1f} s')
print('heard:', (first.text if first else '') + ' ' + rest)
" $W/fr.wav 2>&1 | grep -v Warning | tail -3
echo "wall $(( $(date +%s) - wall0 )) s in all, the model download included when it was not there"
rm -rf $W
