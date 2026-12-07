"""Free local voice for the afternoon/night prayers (owner's decision 7 Dec 2026: replaces ElevenLabs "Omar").
Usage: python3 prayer/tts_kokoro.py spec.json outdir   -> writes outdir/p01.wav ... and adds "voices" to spec.json
Voice: Kokoro am_michael (warm American male), speed 0.9. Model files download once into prayer/models/."""
import json, os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(HERE, 'models')
VOICE, SPEED, LANG = 'am_michael', 0.9, 'en-us'
os.makedirs(M, exist_ok=True)
for f in ('kokoro-v1.0.onnx', 'voices-v1.0.bin'):
    if not os.path.exists(os.path.join(M, f)) or os.path.getsize(os.path.join(M, f)) == 0:
        subprocess.run(['curl', '-sSL', '-o', os.path.join(M, f), f'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{f}'], check=True)
import soundfile as sf
from kokoro_onnx import Kokoro
spec_path, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
spec = json.load(open(spec_path)); k = Kokoro(os.path.join(M, 'kokoro-v1.0.onnx'), os.path.join(M, 'voices-v1.0.bin'))
voices = []
for i, p in enumerate(spec['paragraphs'], 1):
    s, sr = k.create(p, voice=VOICE, speed=SPEED, lang=LANG); f = os.path.join(out, f'p{i:02}.wav'); sf.write(f, s, sr); voices.append(f)
spec['voices'] = voices; spec.pop('voice', None); json.dump(spec, open(spec_path, 'w'), indent=2)
print(f'{len(voices)} clips -> {out}')
