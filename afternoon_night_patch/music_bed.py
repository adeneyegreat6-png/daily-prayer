"""Original ambient worship bed: soft felt-piano chords + warm string pad + reverb. No samples, royalty-free.
Usage: python3 music_bed.py out.wav seconds [key: C|A|G]"""
import sys, numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve, butter, sosfilt
SR = 44100
KEYS = {'C': 261.63, 'A': 220.0, 'G': 196.0}
# I - vi - IV - V style progression (semitones from root), add9 voicings
PROG = [[0, 4, 7, 14], [-3, 0, 4, 11], [-7, -3, 0, 7], [-5, -1, 2, 9]]
def piano(f, dur, rs):
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-t * 1.1) * (1 - np.exp(-t * 300))
    tone = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * (1 + 0.0004 * k * k) * t) for k in range(6))
    return tone * env * (0.8 + 0.4 * rs.rand())
def pad(f, dur):
    t = np.arange(int(dur * SR)) / SR
    s = sum(np.sin(2 * np.pi * f * d * t + d) for d in (0.997, 1.0, 1.003))
    s += 0.3 * sum(np.sin(2 * np.pi * 2 * f * d * t) for d in (0.998, 1.002))
    a = np.minimum(1, t / 2.5) * np.minimum(1, (dur - t) / 2.5)
    return s * np.clip(a, 0, 1)
def reverb(x, secs=3.5, rs=np.random.RandomState(7)):
    n = int(secs * SR); ir = rs.randn(n) * np.exp(-np.arange(n) / SR * 6.5 / secs)
    ir = sosfilt(butter(2, 5000, 'low', fs=SR, output='sos'), ir)
    return fftconvolve(x, ir)[:len(x)] / np.sqrt(np.sum(ir ** 2))
def build(seconds, key='C'):
    root = KEYS[key]; rs = np.random.RandomState(3); n = int(seconds * SR)
    L = np.zeros(n + SR * 8); R = np.zeros_like(L); bar = 4.0; i = 0
    while i * bar < seconds:
        ch = PROG[i % 4]; t0 = int(i * bar * SR)
        p = pad(root / 2 * 2 ** (ch[0] / 12), bar + 1.5) * 0.10
        for s in ch[1:]: p += pad(root * 2 ** (s / 12), bar + 1.5) * 0.06
        L[t0:t0 + len(p)] += p; R[t0:t0 + len(p)] += p
        for j, s in enumerate(ch):  # gently rolled piano chord, plus one soft melody note mid-bar
            f = root * 2 ** (s / 12); o = t0 + int(j * 0.09 * SR); k = piano(f, 5, rs) * 0.22
            pan = 0.35 + 0.1 * j; L[o:o + len(k)] += k * (1 - pan); R[o:o + len(k)] += k * pan
        m = root * 2 * 2 ** (rs.choice([ch[1], ch[2], ch[3]]) / 12); o = t0 + int(2.0 * SR); k = piano(m, 4, rs) * 0.12
        L[o:o + len(k)] += k * 0.4; R[o:o + len(k)] += k * 0.6
        i += 1
    L, R = L[:n], R[:n]
    L = 0.55 * L + 0.45 * reverb(L); R = 0.55 * R + 0.45 * reverb(R, rs=np.random.RandomState(9))
    lp = butter(2, 6000, 'low', fs=SR, output='sos'); L, R = sosfilt(lp, L), sosfilt(lp, R)
    x = np.stack([L, R], 1); fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (3 * SR))[:, None]
    x *= fade; return (x / np.abs(x).max() * 0.9).astype(np.float32)
if __name__ == '__main__':
    x = build(float(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else 'C')
    wavfile.write(sys.argv[1], SR, (x * 32767).astype(np.int16))
