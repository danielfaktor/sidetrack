"""Made-up songs for the tests, so that no real music is needed"""
import os, subprocess, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def tune(seed, notes=60, voice=None, gain=1.0, dull=False, speed=1.0, mute=False, chord=3):
    """notes of .2 s: chords from one seed, a voice on top from the same or another one"""
    r = np.random.default_rng(seed)
    v, out = np.random.default_rng(voice) if voice else r, []
    for _ in range(notes):
        t = np.arange(int(8820 / speed)) / 44100 * speed
        x = sum(np.sin(2 * np.pi * 110 * 2 ** (k / 12) * t) for k in r.integers(0, 30, chord))
        out.append((x + 2 * np.sin(2 * np.pi * 440 * 2 ** (v.integers(0, 24) / 12) * t)) * np.exp(-3 * t))
    x = np.concatenate(out) * gain * 3000
    if mute:
        x[500000:520000] = 0
    return (np.convolve(x, np.ones(9) / 9, 'same') if dull else x) + np.random.default_rng(1).normal(0, 3, len(x))


def flac(full, x, cut=False, **tags):
    os.makedirs(os.path.dirname(full), exist_ok=True)
    subprocess.run(['flac', '-sf', '--force-raw-format', '--endian=little', '--sign=signed', '--channels=1', '--bps=16', '--sample-rate=44100',
                    *(f'-T{k}={v}' for k, v in tags.items()), '-o', full, '-'], input=x.astype('<i2').tobytes(), check=True)
    if cut:
        os.truncate(full, os.path.getsize(full) // 2)
