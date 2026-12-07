"""Daily prayer video renderer.
Usage: python3 prayer/make_prayer.py spec.json
spec = {
  "slot": "afternoon",                  # morning | afternoon | night (sets colours and default title)
  "title": "Afternoon Prayer",
  "kicker": "LET US PRAY",
  "paragraphs": ["Let us pray.", "Father God, bless ...", ...],   # exactly the paragraphs sent to the voice, in order
  "voice": "/path/voice.mp3",           # ElevenLabs mp3 of the paragraphs joined by blank lines
  "bg": "prayer/bg/meadow.mp4",
  "hook": "God bless the works of my hands",   # big line on the cover
  "out": "videos/2026-12-07-afternoon-prayer"  # writes <out>.mp4 and <out>-cover.jpg
}
Splits the voice at its longest pauses (one per paragraph break), adds a short extra pause at each break,
shows each paragraph on screen while it is spoken, mixes a soft original piano + strings bed (music_bed.py) under the voice, and encodes
a 1080x1920 H.264 mp4 (faststart). Prints the duration; it should be >= 60 s.
"""
import json, os, subprocess, sys, tempfile, textwrap
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from music_bed import build as music_bed
from scipy.io import wavfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, SR, FPS = 1080, 1920, 44100, 30
LEAD, TAIL, GAP = 2.0, 5.0, 1.1
FS = '/usr/share/fonts/truetype/liberation/LiberationSerif-'
FI = '/usr/share/fonts/opentype/inter/Inter-'
THEME = {'morning': {'accent': (255, 214, 120), 'chord': [261.63, 329.63, 392.00, 493.88], 'key': 'C'},
         'afternoon': {'accent': (150, 230, 160), 'chord': [220.00, 277.18, 329.63, 415.30], 'key': 'A'},
         'night': {'accent': (170, 190, 255), 'chord': [196.00, 246.94, 293.66, 369.99], 'key': 'G'}}

def font(path, size): return ImageFont.truetype(path, size)

def wrap(draw, text, fnt, maxw):
    words, lines, cur = text.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=fnt) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def shadow_text(img, xy, s, fnt, fill, anchor='mm', blur=6, alpha=170):
    sh = Image.new('RGBA', img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(sh)
    d.text((xy[0], xy[1] + 3), s, font=fnt, fill=(0, 0, 0, alpha), anchor=anchor)
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text(xy, s, font=fnt, fill=fill, anchor=anchor)

def header_png(spec, path):
    acc = THEME[spec['slot']]['accent']
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    shadow_text(img, (W // 2, 250), spec.get('kicker', 'LET US PRAY'), font(FI + 'SemiBold.otf', 34), (*acc, 255))
    d = ImageDraw.Draw(img); d.line([(W // 2 - 60, 290), (W // 2 + 60, 290)], fill=(*acc, 200), width=3)
    shadow_text(img, (W // 2, 360), spec['title'], font(FS + 'Italic.ttf', 78), (255, 255, 255, 255))
    img.save(path)

def para_png(text, path, acc, final=False):
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    size = 66
    while True:
        f = font(FS + ('Bold.ttf' if final else 'Regular.ttf'), size)
        lines = wrap(d, text, f, 860); lh = int(size * 1.32)
        if len(lines) * lh <= 760 or size <= 44: break
        size -= 2
    bh = len(lines) * lh + 110; top = 960 - bh // 2
    panel = Image.new('RGBA', (W, H), (0, 0, 0, 0)); pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle([70, top, W - 70, top + bh], 44, fill=(8, 10, 20, 120))
    img.alpha_composite(panel.filter(ImageFilter.GaussianBlur(2)))
    ImageDraw.Draw(img).rounded_rectangle([70, top, W - 70, top + bh], 44, outline=(*acc, 90), width=2)
    for i, ln in enumerate(lines):
        shadow_text(img, (W // 2, top + 55 + lh // 2 + i * lh), ln, f, (255, 255, 255, 255), blur=5, alpha=200)
    img.save(path)

def cta_png(path, pressed, acc):
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    shadow_text(img, (W // 2, 1640), 'Follow for a new prayer every day', font(FI + 'SemiBold.otf', 38), (235, 238, 245, 255))
    d = ImageDraw.Draw(img); bw, bh, cy = 300, 84, 1745
    d.rounded_rectangle([W // 2 - bw // 2, cy - bh // 2, W // 2 + bw // 2, cy + bh // 2], bh // 2, fill=(42, 45, 53, 255) if pressed else (*acc, 255))
    d.text((W // 2, cy), 'Following' if pressed else 'Follow', font=font(FI + 'Bold.otf', 38), fill=(255, 255, 255, 255) if pressed else (17, 17, 17, 255), anchor='mm')
    img.save(path)

def shade_png(path):
    """Darkens the background so white text stays readable (stronger in the middle and at the top)."""
    yy = np.linspace(0, 1, H)[:, None]
    a = 0.30 + 0.28 * np.exp(-((yy - 0.5) / 0.22) ** 2) + 0.30 * np.clip(1 - yy / 0.25, 0, 1) + 0.25 * np.clip((yy - 0.8) / 0.2, 0, 1)
    arr = np.zeros((H, W, 4), np.uint8); arr[..., 3] = (np.clip(a, 0, 0.85) * 255).astype(np.uint8) * np.ones((1, W), np.uint8)
    Image.fromarray(arr, 'RGBA').save(path)

def load_voice(mp3, tmp):
    wav = os.path.join(tmp, 'v.wav')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', mp3, '-ac', '1', '-ar', str(SR), wav], check=True)
    sr, x = wavfile.read(wav); return x.astype(np.float32) / 32768.0

def trim(x):
    """Cuts leading/trailing silence from one paragraph clip (keeps 60 ms of air either side)."""
    hop = int(0.01 * SR); fr = len(x) // hop
    rms = np.sqrt(np.mean(x[:fr * hop].reshape(fr, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / rms.max()); v = np.where(db > -35)[0]
    a = max(0, v[0] * hop - int(0.06 * SR)); b = min(len(x), (v[-1] + 1) * hop + int(0.06 * SR))
    seg = x[a:b].copy(); f = int(0.02 * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
    return seg

def split_points(x, paras):
    """Finds one pause per paragraph break. Expected break times come from each paragraph's share of the text;
    dynamic programming picks, in order, the pauses closest to those times (longer pauses preferred)."""
    n_breaks = len(paras) - 1
    hop = int(0.02 * SR); fr = len(x) // hop
    rms = np.sqrt(np.mean(x[:fr * hop].reshape(fr, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / rms.max()); db = np.convolve(db, np.ones(3) / 3, 'same')
    quiet = db < np.percentile(db, 5) + 8   # noise floor + 8 dB
    runs, i = [], 0
    while i < fr:
        if quiet[i]:
            j = i
            while j < fr and quiet[j]: j += 1
            runs.append((i, j)); i = j
        else: i += 1
    voiced = np.where(~quiet)[0]; first, last = voiced[0], voiced[-1]
    runs = [(a, b) for a, b in runs if a > first and b < last and (b - a) * 0.02 >= 0.18]
    if len(runs) < n_breaks: raise SystemExit(f'only {len(runs)} pauses found for {n_breaks} paragraph breaks')
    w = np.array([len(p) + 25 for p in paras], float); cum = np.cumsum(w)[:-1] / w.sum()
    exp = first * 0.02 + cum * (last - first) * 0.02
    mids = np.array([(a + b) / 2 * 0.02 for a, b in runs]); lens = np.array([(b - a) * 0.02 for a, b in runs])
    span = (last - first) * 0.02
    cost = lambda k, c: ((mids[c] - exp[k]) / (0.06 * span)) ** 2 - 2.5 * min(lens[c], 1.0)
    R = len(runs); INF = 1e18; D = np.full((n_breaks, R), INF); P = np.zeros((n_breaks, R), int)
    for c in range(R): D[0, c] = cost(0, c)
    for k in range(1, n_breaks):
        best, bi = INF, -1
        for c in range(R):
            if c - 1 >= 0 and D[k - 1, c - 1] < best: best, bi = D[k - 1, c - 1], c - 1
            if bi >= 0: D[k, c] = best + cost(k, c); P[k, c] = bi
    c = int(np.argmin(D[-1])); sel = [c]
    for k in range(n_breaks - 1, 0, -1): c = P[k, c]; sel.append(c)
    sel = sel[::-1]
    return first * hop, last * hop + hop, [int(mids[c] / 0.02) * hop for c in sel]

def split_points_longest(x, n_breaks):
    hop = int(0.02 * SR); fr = len(x) // hop
    rms = np.sqrt(np.mean(x[:fr * hop].reshape(fr, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / rms.max()); quiet = db < -38
    runs, i = [], 0
    while i < fr:
        if quiet[i]:
            j = i
            while j < fr and quiet[j]: j += 1
            runs.append((i, j)); i = j
        else: i += 1
    voiced = np.where(~quiet)[0]; first, last = voiced[0], voiced[-1]
    runs = [(a, b) for a, b in runs if a > first and b < last and (b - a) * 0.02 >= 0.2]
    best = sorted(sorted(runs, key=lambda r: r[1] - r[0], reverse=True)[:n_breaks])
    if len(best) < n_breaks: raise SystemExit(f'only {len(best)} pauses found for {n_breaks} paragraph breaks')
    return first * hop, last * hop + hop, [((a + b) // 2) * hop for a, b in best]

def pad_music(n, chord, rs=np.random.RandomState(1)):
    t = np.arange(n) / SR; out = np.zeros(n, np.float32)
    for k, f in enumerate(chord):
        lfo = 1 + 0.003 * np.sin(2 * np.pi * (0.07 + 0.02 * k) * t)
        for det in (-0.6, 0.6):
            out += (np.sin(2 * np.pi * f * det / 440 + 2 * np.pi * f * lfo * t) * (0.5 + 0.5 * np.sin(2 * np.pi * (0.05 + 0.013 * k) * t + k))).astype(np.float32)
        out += 0.5 * np.sin(2 * np.pi * f / 2 * t).astype(np.float32) * (k == 0)
    return out / np.max(np.abs(out))

def main(spec_path):
    spec = json.load(open(spec_path)); paras = spec['paragraphs']; th = THEME[spec['slot']]; acc = th['accent']
    tmp = tempfile.mkdtemp()
    if 'voices' in spec:   # preferred: one mp3 per paragraph, so on-screen text timing is exact
        if len(spec['voices']) != len(paras): raise SystemExit('need one voice clip per paragraph')
        segs = [trim(load_voice(v, tmp)) for v in spec['voices']]
    else:                  # fallback: one mp3 for the whole prayer, split at pauses (approximate)
        x = load_voice(spec['voice'], tmp)
        s0, s1, cuts = split_points(x, paras); edges = [s0] + cuts + [s1]
        segs = [x[edges[i]:edges[i + 1]] for i in range(len(paras))]
    pieces, bounds = [], []
    gap = np.zeros(int(GAP * SR), np.float32); pos = LEAD
    for i in range(len(paras)):
        seg = segs[i]; pieces.append(seg)
        bounds.append((pos, pos + len(seg) / SR)); pos += len(seg) / SR
        if i < len(paras) - 1: pieces.append(gap); pos += GAP
    voice = np.concatenate([np.zeros(int(LEAD * SR), np.float32)] + pieces + [np.zeros(int(TAIL * SR), np.float32)])
    total = len(voice) / SR
    # owner's decision 7 Dec 2026: soft piano + strings bed (music_bed.py) instead of the synth drone
    bed = music_bed(total, th['key'])[:len(voice)] * 0.16
    v = voice / max(1e-6, np.max(np.abs(voice))) * 0.9
    mix = np.stack([v, v], 1) + bed
    mix = mix / np.max(np.abs(mix)) * 0.95
    wavfile.write(os.path.join(tmp, 'mix.wav'), SR, (mix * 32767).astype(np.int16))
    # overlays
    shade_png(os.path.join(tmp, 'shade.png')); header_png(spec, os.path.join(tmp, 'head.png'))
    for i, p in enumerate(paras): para_png(p, os.path.join(tmp, f'p{i}.png'), acc, final=(i == len(paras) - 1))
    cta_png(os.path.join(tmp, 'cta0.png'), False, acc); cta_png(os.path.join(tmp, 'cta1.png'), True, acc)
    end_v = bounds[-1][1]; t_cta = end_v + 0.5; t_press = t_cta + 1.8
    items = [('head.png', 0.3, total, 0.8)]
    for i, (a, b) in enumerate(bounds):
        start = a - 0.25; stop = (bounds[i + 1][0] - 0.3) if i < len(paras) - 1 else total
        items.append((f'p{i}.png', start, stop, 0.35))
    items += [('cta0.png', t_cta, t_press, 0.4), ('cta1.png', t_press, total, 0.0)]
    inputs = ['-stream_loop', '-1', '-i', spec['bg'], '-loop', '1', '-i', os.path.join(tmp, 'shade.png')]
    for f, *_ in items: inputs += ['-loop', '1', '-i', os.path.join(tmp, f)]
    inputs += ['-i', os.path.join(tmp, 'mix.wav')]
    fc = [f'[0:v]trim=0:{total:.3f},setpts=PTS-STARTPTS,fps={FPS},scale={W}:{H}[b0]', '[b0][1:v]overlay=0:0:shortest=1[c0]']
    last = 'c0'
    for k, (f, a, b, fd) in enumerate(items):
        idx = k + 2; chain = f'[{idx}:v]format=rgba,trim=0:{total:.3f}'
        if fd > 0: chain += f',fade=t=in:st={max(0, a):.3f}:d={fd}:alpha=1'
        if b < total - 0.01 and fd > 0: chain += f',fade=t=out:st={b - 0.3:.3f}:d=0.3:alpha=1'
        fc.append(chain + f'[o{k}]')
        en = f":enable='between(t,{max(0, a):.3f},{b:.3f})'"
        fc.append(f'[{last}][o{k}]overlay=0:0{en}[c{k + 1}]'); last = f'c{k + 1}'
    fc.append(f'[{last}]fade=t=in:st=0:d=0.8,fade=t=out:st={total - 1.2:.3f}:d=1.2[v]')
    out = spec['out']; os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    aidx = len(items) + 2
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *inputs, '-filter_complex', ';'.join(fc), '-map', '[v]', '-map', f'{aidx}:a',
                    '-t', f'{total:.3f}', '-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out + '.mp4'], check=True)
    # cover: background frame + shade + header + hook
    fr = os.path.join(tmp, 'f.png'); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', '3', '-i', spec['bg'], '-frames:v', '1', fr], check=True)
    cov = Image.open(fr).convert('RGBA').resize((W, H)); cov.alpha_composite(Image.open(os.path.join(tmp, 'shade.png'))); cov.alpha_composite(Image.open(os.path.join(tmp, 'head.png')))
    d = ImageDraw.Draw(cov); hf = font(FS + 'Bold.ttf', 92); lines = wrap(d, spec.get('hook', paras[1]), hf, 900)
    for i, ln in enumerate(lines): shadow_text(cov, (W // 2, 900 + (i - (len(lines) - 1) / 2) * 112), ln, hf, (255, 255, 255, 255), blur=8, alpha=220)
    shadow_text(cov, (W // 2, 1250), 'Pray along', font(FI + 'SemiBold.otf', 40), (*acc, 255))
    cov.convert('RGB').save(out + '-cover.jpg', quality=90)
    print(json.dumps({'mp4': out + '.mp4', 'cover': out + '-cover.jpg', 'duration': round(total, 2),
                      'paragraph_times': [[round(a, 2), round(b, 2)] for a, b in bounds]}))

if __name__ == '__main__':
    main(sys.argv[1])
