"""Are two recordings the same performance? The sound decides, whatever the tags say."""
import re, shutil
import numpy as np
from damage import run

SAME = .86
RATE, WINDOW, HOP = 8000, 1024, 256
FPS = RATE / HOP
BANDS = np.unique(np.searchsorted(np.fft.rfftfreq(WINDOW, 1 / RATE), np.geomspace(90, 3800, 37)))      # where in the spectrum each tone band starts


def pcm(full, seconds=600):
    """the first ten minutes as plain numbers, in mono and at 8000 per second"""
    if full.lower().endswith('.mp3'):       # sox gives up on some healthy MP3s
        cmd = ['mpg123', '-q', '-m', '-s', '-e', 's16', '-r', str(RATE), full]
    else:
        cmd = ['sox', '-V1', '-D', full, '-t', 'raw', '-r', str(RATE), '-c', '1', '-e', 'signed', '-b', '16', '-']
    d = run(cmd).stdout
    if not d and shutil.which('ffmpeg'):    # M4A and other formats that sox does not know
        d = run(['ffmpeg', '-nostdin', '-v', 'error', '-i', full, '-map', '0:a:0', '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-']).stdout
    return np.frombuffer(d[:len(d) // 2 * 2], np.int16)[:seconds and seconds * RATE].astype(np.float32)


def picture(x):
    """Loudness of 36 tone bands over time, minus its 2-second average: another transfer, volume or tone looks the same"""
    p = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, WINDOW)[::HOP] * np.hanning(WINDOW).astype(np.float32))) ** 2
    # summed without "@": that starts threads of its own, and Python 3.9 can hang when another thread starts a program meanwhile
    s = np.log(np.add.reduceat(p[:, :BANDS[-1]], BANDS[:-1], 1) + 1e-4 * p.mean() * WINDOW / 2 + 1)
    k = int(2 * FPS) | 1
    c = np.cumsum(np.pad(s, ((k // 2 + 1, k // 2), (0, 0)), 'edge'), 0)
    return s, s - (c[k:] - c[:-k]) / k


def slide(a, b):
    """correlation sums of a against b at every shift of b"""
    n = 1 << (len(a) + len(b)).bit_length()
    return np.fft.irfft((np.fft.rfft(b, n, axis=0) * np.conj(np.fft.rfft(a, n, axis=0))).sum(1), n)


def likeness(x, y):
    """(score, muted). Score: how alike two recordings are in their least alike tenth, 0 to 1. Each 4-second piece is lined up
    by itself, so a tape or record that runs a little fast does not matter. Of 100 pairs of the same recording 98 scored .86 or
    more, of 135 pairs of different versions 3 did (docs/comparison.md); other songs score about .1. None: too short, silent
    or unreadable.
    Muted: 1 if y falls silent somewhere and x does not, as the clean version of a song does; -1 the other way round.
    With another passage in the middle, silences on both sides, or a word that is covered or played backwards, they are
    two versions: score 0. (Of words spoiled on purpose this finds nine in ten; 913 plain pairs gave no false alarm.)"""
    if min(len(x), len(y)) < 3 * RATE:
        return None, 0
    (la, a), (lb, b) = picture(x), picture(y)
    reach, slack, size = int(5 * FPS), int(1.5 * FPS), int(min(4, len(x) / RATE / 3) * FPS)
    cc = slide(a, b)
    k = int(np.r_[cc[:reach], cc[-reach:]].argmax())
    shift = k if k < reach else k - 2 * reach               # b starts this many frames later than a
    ends = ((slack + max(-shift, 0), slack), (0, 0))
    b, lb = np.pad(b[max(shift, 0):], ends), np.pad(lb[max(shift, 0):], ends, constant_values=np.nan)
    ma, mb = (v.mean(1) - np.nanmedian(v.mean(1)) for v in (la, lb))
    score, power, louder, frames = [], [], [], []
    for i in range(0, min(len(a), len(b) - 2 * slack) - size + 1, size):
        p, q = a[i:i + size], b[i:i + size + 2 * slack]
        e = np.r_[0, np.cumsum((q ** 2).sum(1))]
        fit = slide(p, q)[:2 * slack + 1] / np.sqrt((p ** 2).sum() * (e[size:] - e[:-size])[:2 * slack + 1] + 1e-6)
        at = i + int(fit.argmax())
        score.append(fit.max())
        power.append((p ** 2).sum())
        louder.append(la[i:i + size] - lb[at:at + size])
        q = b[at:at + size]
        frames.append(((p * q).sum(1), (p ** 2).sum(1), (q ** 2).sum(1), np.fmax(ma[i:i + size], mb[at:at + size])))
    if len(score) < 2 or not max(power):
        return None, 0
    d = np.concatenate(louder)
    d = np.nan_to_num((d - np.nanmedian(d, 0)).mean(1)) * 10 / np.log(10)       # dB
    pq, pp, qq, level = np.concatenate(frames, 1)
    near = lambda v: np.convolve(v, np.ones(12), 'same')                        # .4 s
    same = near(pq) / np.sqrt(near(pp) * near(qq) + 1e-6)
    runs = lambda on: sum(map(len, re.findall('x{6,}', ''.join(np.where(on, 'x', '.')[2 * size:-2 * size]))))   # .2 s and longer, without intro and fade-out
    silent = runs(d > 4), runs(d < -4)
    score, loud = np.array(score), np.array(power) >= .1 * np.median(power)
    if min(silent) * 4 >= max(silent) > 0 or np.percentile(score[loud], 50) > .9 and min(score[2:-2][loud[2:-2]], default=1) < .5:
        return 0., 0
    if silent[0] == silent[1] and np.percentile(same, 5) > .93 and runs((same < .8) & (level > -1.4)):      # one master, but a word differs
        return 0., 0
    return float(np.percentile(score[loud], 10)), int(np.sign(silent[0] - silent[1]))
