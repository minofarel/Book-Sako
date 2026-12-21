"""
Fond sonore original des tutoriels Mobile Money : groove afro-pop léger,
~104 BPM, Do majeur (I-vi-IV-V), mailloches façon balafon, guitare
highlife en Karplus-Strong, basse ronde, kick doux, shaker, rim.
Mixé assez bas pour accompagner l'écran sans le couvrir, avec de petits
« clics » sur chaque tap, un souffle sur les glissés et un carillon de
succès. Tout est synthétisé en numpy (aucune musique préexistante).

Usage : python3 src/tuto_music.py <ajout|envoi> <out.wav>
        (les instants des taps sont lus depuis src/tuto.py)
"""
import json
import subprocess
import sys
import wave
import os

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from music import SR, env, fft_band, add, ks_pluck, bass, shaker, whoosh  # noqa: E402

BPM = 104.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
RNG = np.random.default_rng(7)

# C major: I - vi - IV - V
C3, D3, E3, F3, G3, A3, B3 = 130.81, 146.83, 164.81, 174.61, 196.0, 220.0, 246.94
CHORDS = [
    ("C", [C3, E3, G3], 65.41),
    ("Am", [A3 / 2 * 2, C3 * 2, E3 * 2], 55.0),
    ("F", [F3, A3, C3 * 2], 87.31),
    ("G", [G3, B3, D3 * 2], 98.0),
]


def mallet(freq, dur=0.5, amp=0.3):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * freq * t) * np.exp(-t / 0.28)
         + 0.35 * np.sin(2 * np.pi * freq * 3.98 * t) * np.exp(-t / 0.05)
         + 0.12 * np.sin(2 * np.pi * freq * 9.1 * t) * np.exp(-t / 0.015))
    x *= env(n, a=0.002)
    return x.astype(np.float32) * amp


def soft_kick(amp=0.55):
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 48 + 70 * np.exp(-t / 0.03)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)
    return np.tanh(x * 1.3).astype(np.float32) * amp


def rim(amp=0.18):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 1750 * t) * np.exp(-t / 0.012)
    x += fft_band(RNG.uniform(-1, 1, n), 2000, 6000) * np.exp(-t / 0.006) * 0.5
    return x.astype(np.float32) * amp


def warm_pad(freqs, dur, amp=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n, dtype=np.float32)
    for f in freqs:
        for det in (-0.12, 0.0, 0.12):
            ff = f * 2 ** (det / 12)
            x += np.sin(2 * np.pi * ff * t) + 0.25 * np.sin(2 * np.pi * 2 * ff * t)
    x /= len(freqs) * 3
    fade = np.clip(t / 0.35, 0, 1) * np.clip((dur - t) / 0.35, 0, 1)
    return (x * fade).astype(np.float32) * amp


def tap_click(amp=0.16):
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 2300 * t) * np.exp(-t / 0.006)
    x += fft_band(RNG.uniform(-1, 1, n), 3000, 9000) * np.exp(-t / 0.003) * 0.4
    return x.astype(np.float32) * amp


def chime(amp=0.22):
    out = np.zeros(int(1.4 * SR), dtype=np.float32)
    for i, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0)):
        s = mallet(f, 1.0, 1.0)
        o = int(i * 0.07 * SR)
        out[o:o + len(s)] += s[:len(out) - o]
    return out * amp


def build(ev):
    dur = ev["duration"]
    main = ev["main"]
    N = int((dur + 0.3) * SR)
    buf = np.zeros((N, 2), dtype=np.float32)
    nbars = int(main / BAR) + 2
    arp_pat = [0, 2, 1, 2, 0, 1, 2, 1]                 # 8th-note mallet pattern
    for b in range(nbars):
        t0 = b * BAR
        if t0 > main + 0.2:
            break
        name, tri, root = CHORDS[b % 4]
        drums = b >= 2
        # pad
        add(buf, warm_pad(tri, BAR + 0.3), t0, 0.5, 1.0)
        # mallet arpeggio (balafon-ish), syncopated
        for k, idx in enumerate(arp_pat):
            if k in (3, 7) and b % 2 == 0:
                continue
            f = tri[idx] * 2
            add(buf, mallet(f, 0.5, 0.11 if k % 2 else 0.14), t0 + k * BEAT / 2, 0.35 + 0.3 * (k % 2))
        # highlife guitar on the off-beats (enters bar 4)
        if b >= 4:
            for k in (1, 3, 5, 6):
                f = tri[(k + b) % 3] * 4
                add(buf, ks_pluck(f, 0.4, damp=0.993, drive=1.2, amp=0.07), t0 + k * BEAT / 2 + 0.01, 0.75)
        # bass
        if b >= 1:
            for pos, mul, d in ((0, 1, 0.55), (1.5, 1, 0.3), (2.5, 1.5, 0.3), (3, 1, 0.45)):
                add(buf, bass(root * mul, d, 0.30), t0 + pos * BEAT, 0.5)
        if drums:
            for beat in range(4):
                add(buf, soft_kick(0.42 if beat in (0, 2) else 0.22), t0 + beat * BEAT, 0.5)
            add(buf, rim(), t0 + 1 * BEAT, 0.45)
            add(buf, rim(), t0 + 3 * BEAT, 0.45)
            add(buf, rim(0.10), t0 + 2.75 * BEAT, 0.55)
            for s16 in range(16):
                sw = 0.02 if s16 % 2 else 0.0
                add(buf, shaker(0.10 if s16 % 4 == 2 else 0.055), t0 + s16 * BEAT / 4 + sw,
                    0.62)
    # ending: last bar fades under the logo, final C chord rings out
    tail = main + 0.1
    fade_a, fade_b = int((tail - 0.4) * SR), int((tail + 0.5) * SR)
    ramp = np.ones(N, dtype=np.float32)
    ramp[fade_a:fade_b] = np.linspace(1, 0, fade_b - fade_a)
    ramp[fade_b:] = 0
    buf *= ramp[:, None]
    end_chord = warm_pad([C3, E3, G3, C3 * 2], dur - tail + 0.2, 0.16)
    end_chord *= np.exp(-np.arange(len(end_chord)) / SR / 1.2).astype(np.float32)
    add(buf, end_chord, tail, 0.5)
    add(buf, bass(65.41, 1.6, 0.32), tail, 0.5)
    add(buf, chime(0.16), tail + 0.05, 0.5)

    # SFX
    for t in ev["taps"]:
        add(buf, tap_click(), t, 0.5)
    for t in ev["swipes"]:
        add(buf, whoosh(0.5, 0.10), t - 0.05, 0.5)
    for t in ev["ding"]:
        add(buf, chime(), t, 0.5)

    # gentle bus processing + fades
    buf = np.tanh(buf * 1.1) / np.tanh(1.1)
    fi = int(0.5 * SR)
    buf[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(0.8 * SR)
    end = int(dur * SR)
    buf[end - fo:end] *= np.linspace(1, 0, fo)[:, None]
    buf = buf[:end]
    buf *= 0.89 / max(1e-6, np.max(np.abs(buf)))
    return buf


def main():
    name, out = sys.argv[1], sys.argv[2]
    here = os.path.dirname(os.path.abspath(__file__))
    ev = json.loads(subprocess.run([sys.executable, os.path.join(here, "tuto.py"), name, "--events"],
                                   capture_output=True, text=True, check=True).stdout)
    buf = build(ev)
    data = (np.clip(buf, -1, 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print(f"wrote {out} ({len(buf) / SR:.2f}s)")


if __name__ == "__main__":
    main()
