#!/usr/bin/env python3
"""Runs sidetrack.py and the usual alternatives on the same files and counts who is right.

  bench.py make DIR [SONGS]     generated songs: DIR/music in seven formats, healthy and damaged in known ways; DIR/pairs, versions of a song
  bench.py damage DIR           which tool finds the damaged ones, and which healthy ones it wrongly reports
  bench.py real DIR             the same for your own FLACs, sorted into one folder per kind: DIR/healthy, DIR/damaged and so on
  bench.py speed DIR            seconds for the healthy songs of DIR/music, first run and second run
  bench.py pairs DIR            DIR/<what>/<number>/a.* and b.*: which tool says that the two are the same recording
"""
import collections, functools, hashlib, json, os, random, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
THREADS = int(os.environ.get('THREADS', 8))
RATE = 44100
FORMATS = {
    'flac': ['flac', '-sf', '-o'],
    'vbr.mp3': ['lame', '--quiet', '-V', '0'],
    'cbr.mp3': ['lame', '--quiet', '-b', '320', '-t'],           # -t: no length header, as in many old files
    'aac.m4a': ['ffmpeg', '-v', 'error', '-y', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart'],
    'alac.m4a': ['ffmpeg', '-v', 'error', '-y', '-c:a', 'alac', '-movflags', '+faststart'],
    'ogg': ['oggenc', '-Q', '-q', '6', '-o'],
    'opus': ['opusenc', '--quiet', '--bitrate', '160'],
}
HEALTHY = ('as made', 'harmless bytes at the end')
DAMAGED = ('cut off', 'many blocks blank', 'one 32 KB block blank', '32 KB missing', 'ten bytes changed', 'all blank')


def song(seed, secs, voice=None, apart=False):
    """something like music: chords, bass, drums and a lead voice, in stereo; apart: the band and the voice by themselves"""
    r = np.random.default_rng(seed)
    v = np.random.default_rng(voice) if voice else r
    beat, out = int(RATE * r.uniform(.4, .6)), []
    t = np.arange(beat) / RATE
    key = r.integers(0, 12)
    for n in range(int(secs * RATE / beat)):
        notes = key + r.choice([0, 2, 4, 5, 7, 9, 11, 12, 14, 16], 3, False)
        x = sum(np.sin(2 * np.pi * 130.8 * 2 ** (k / 12) * h * t + r.uniform(0, 6)) / h ** 1.5 for k in notes for h in (1, 2, 3, 4)) * np.exp(-2 * t)
        bass = 2 * np.sin(2 * np.pi * 65.4 * 2 ** (notes[0] / 12) * t) * np.exp(-1.5 * t)
        drum = r.normal(0, 1.5 if n % 2 else .7, beat) * np.exp(-t * (30 if n % 2 else 60))
        f = 261.6 * 2 ** ((key + v.choice([0, 2, 4, 7, 9, 12])) / 12)
        lead = sum(np.sin(2 * np.pi * f * h * t + 4 * np.sin(2 * np.pi * 5 * t)) / h for h in (1, 2, 3, 5)) * np.hanning(beat) * 1.5
        out.append(np.stack([x + bass + drum, .7 * x + bass + .8 * drum, lead, lead], 1))
    x = np.concatenate(out)
    x *= 26000 / np.abs(x[:, :2] + x[:, 2:]).max()
    band = x[:, :2] + r.normal(0, 4, (len(x), 2))
    return (band, x[:, 2:]) if apart else (band + x[:, 2:]).astype('<i2')


def encode(x, to, tags):
    kind = next(k for k in FORMATS if to.endswith(k))
    with tempfile.TemporaryDirectory() as d:
        wav = d + '/x.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', '-', wav], input=x.tobytes(), check=True)
        cmd = FORMATS[kind]
        if cmd[0] == 'ffmpeg':
            cmd = cmd[:3] + ['-i', wav] + [f for k, v in tags.items() for f in ('-metadata', f'{k}={v}')] + cmd[3:] + [to]
        elif cmd[0] == 'lame':
            cmd = cmd + ['--ta', tags['artist'], '--tl', tags['album'], '--tt', tags['title'], '--tn', str(tags['track']), wav, to]
        elif cmd[0] == 'opusenc':
            cmd = cmd + ['--artist', tags['artist'], '--album', tags['album'], '--title', tags['title'], '--comment', f"tracknumber={tags['track']}", wav, to]
        else:
            named = dict(tags, tracknumber=tags['track'])
            opt = '-T%s=%s' if cmd[0] == 'flac' else '-c%s=%s'
            cmd = cmd + [to] + [opt % (k, v) for k, v in named.items() if k != 'track'] + [wav]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def spoil(d, how, r):
    """the bytes of a file, damaged in one way (the tags and tables at its start stay whole)"""
    n, block, first = len(d), 32768, 260000
    at = lambda: r.randrange(first, n - 3 * block)
    if how == 'harmless bytes at the end':
        return d + r.choice([b'TAG' + bytes(125), bytes(r.randrange(2000, 90000)), r.randbytes(r.randrange(2000, 90000))])
    if how == 'cut off':
        return d[:max(first, int(n * r.uniform(.3, .95)))]
    if how == 'many blocks blank':
        d = bytearray(d)
        for _ in range(max(3, n // 1000000)):
            i = at()
            d[i:i + 2 * block] = bytes(2 * block)
        return bytes(d)
    if how == 'one 32 KB block blank':
        i = at()
        return d[:i] + bytes(block) + d[i + block:]
    if how == '32 KB missing':
        i = at()
        return d[:i] + d[i + block:]
    if how == 'ten bytes changed':
        d = bytearray(d)
        for _ in range(10):
            d[at()] ^= r.randrange(1, 256)
        return bytes(d)
    return bytes(n) if how == 'all blank' else d


SAME = ('MP3 of it', 'quieter, starts later', 'runs 0.4% faster')
OTHER = ('other singer', 'no singer', 'words muted', 'words backwards', 'words beeped over')


def versions(i, first):
    """a song and what else there may be of it"""
    band, voice = song(first + i, 150, apart=True)
    whole, words = band + voice, voice.copy()
    r = np.random.default_rng(i)
    spots = [(at, at + int(RATE * r.uniform(.35, .6))) for at in (int(RATE * t) for t in r.uniform(20, 130, 5))]
    out = {'original': whole, 'MP3 of it': whole, 'quieter, starts later': whole[RATE * 3 // 4:] * .6, 'no singer': band,
           'other singer': band + song(first + i, 150, voice=first + i + 5000, apart=True)[1]}
    n = np.arange(0, len(whole) - 1, 1.004)
    out['runs 0.4% faster'] = np.stack([np.interp(n, np.arange(len(whole)), whole[:, c]) for c in (0, 1)], 1)
    for how in OTHER[2:]:
        words = voice.copy()
        for a, b in spots:
            beep = 6000 * np.sin(2 * np.pi * 1000 * np.arange(b - a) / RATE)[:, None]
            words[a:b] = 0 if how == 'words muted' else words[a:b][::-1].copy() if how == 'words backwards' else beep
        out[how] = band + words
    return {k: np.clip(v, -32768, 32767).astype('<i2') for k, v in out.items()}


def make(top, songs=20, first=3000, only=''):
    songs, first = int(songs), int(first)

    def pair(i):
        v, tags = versions(i, first), dict(artist=f'Artist {i}', album='Album', title='Song', track=1)
        for how in SAME + OTHER:
            d = f'{top}/pairs/{how}/{i:02}'
            os.makedirs(d, exist_ok=True)
            if how == SAME[0]:
                encode(v['original'], d + '/a.flac', tags)
            else:
                shutil.copyfile(f'{top}/pairs/{SAME[0]}/{i:02}/a.flac', d + '/a.flac')
            encode(v[how], d + ('/b.vbr.mp3' if how == 'MP3 of it' else '/b.flac'), tags)

    def one(i):
        x = song(first + i, 120 + 7 * (i % 12))
        for f in FORMATS:
            d = f'{top}/music/Artist {i:02}/{f}'
            os.makedirs(d, exist_ok=True)
            encode(x, f'{d}/0.{f}', dict(artist=f'Artist {i:02}', album=f, title='Song', track=1))
            whole = open(f'{d}/0.{f}', 'rb').read()
            os.remove(f'{d}/0.{f}')
            for k, how in enumerate(HEALTHY + DAMAGED, 1):
                with open(f'{d}/{k:02} {how}.{f}', 'wb') as out:
                    out.write(spoil(whole, how, random.Random(f'{i} {f} {how}')))
    with ThreadPoolExecutor(THREADS) as pool:
        for part, work in ('music', one), ('pairs', pair):
            if only in ('', part):
                list(pool.map(work, range(songs)))
    n = sum(len(fs) for _, _, fs in os.walk(top + '/music'))
    print(n, 'files,', '%.1f GB' % (sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(top + '/music') for f in fs) / 1e9))


# ---- the tools: each returns the set of files it reports as damaged. home is where it may keep notes from one run to the next

def files(d):
    return [os.path.join(top, f) for top, _, fs in os.walk(d) for f in fs]


def ours(d, home):
    import sidetrack as m
    m.MUSIC, m.STILL, m.WORKERS = d, -60, THREADS
    m.DB, m.suspects = home + '/library.db', lambda c: []           # duplicates are another test
    m.scan()
    rows = m.connect().execute('select path, state, note from track').fetchall()
    unsure = [r['path'] for r in rows if r['state'] == 'unsure']
    print('   Sidetrack left', len(unsure), 'files undecided', collections.Counter(p.rsplit('.', 1)[1] for p in unsure))
    return {d + r['path'] for r in rows if r['state'] == 'damaged'}


def beets(d, home):
    with open(home + '/config.yaml', 'w') as f:
        f.write(f'directory: {home}\nlibrary: {home}/b.db\nplugins: badfiles\nui: {{color: no}}\nimport: {{copy: no, write: no, autotag: no, duplicate_action: keep}}\n')
    env = dict(os.environ, BEETSDIR=home)
    say = lambda *cmd: (lambda p: p.stdout + p.stderr)(subprocess.run(['beet', *cmd], capture_output=True, text=True, errors='replace', env=env))
    text = '' if os.path.exists(home + '/b.db') else say('-v', 'import', '-qA', d)             # it only has to learn the files once
    text += say('bad')
    known = subprocess.run(['beet', 'ls', '-p'], capture_output=True, text=True, errors='replace', env=env).stdout.splitlines()
    bad = {f for f in files(d) if re.search(re.escape(f) + r': checker (exited|found [1-9])', text)}
    return bad | (set(files(d)) - set(known))                       # what it can't even read counts as found


def czkawka(d, home):
    out = tempfile.mkdtemp() + '/x.json'
    subprocess.run(['czkawka_cli', 'broken', '-T', str(THREADS), '-d', d, '-N', '-M', '-C', out], capture_output=True, env=dict(os.environ, CZKAWKA_CACHE_PATH=home, CZKAWKA_CONFIG_PATH=home))
    return {e['path'] for e in json.load(open(out))} if os.path.exists(out) else set()


def ffmpeg(d, home):
    def bad(f):
        p = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', f, '-map', '0:a', '-f', 'null', '-'], capture_output=True)
        return p.returncode or p.stderr.strip()
    with ThreadPoolExecutor(THREADS) as pool:
        return {f for f, b in zip(files(d), pool.map(bad, files(d))) if b}


TOOLS = {'Sidetrack': ours, 'beets badfiles': beets, 'Czkawka': czkawka, 'ffmpeg': ffmpeg}


def damage(top, only=None):
    d, res = top + '/music', {}
    for name, tool in TOOLS.items():
        if only and only not in name:
            continue
        t = time.time()
        res[name] = tool(d, tempfile.mkdtemp())
        print(name, '%.0f s' % (time.time() - t), flush=True)
    every = files(d)
    of = lambda f: (re.sub(r'^\d+ |\.(' + '|'.join(map(re.escape, FORMATS)) + ')$', '', os.path.basename(f)), os.path.basename(os.path.dirname(f)))
    for name, bad in res.items():
        print('\n' + name)
        print('%-28s' % '', *('%9s' % f for f in FORMATS), '%9s' % 'all')
        for how in HEALTHY + DAMAGED:
            v = [[f for f in every if of(f) == (how, k)] for k in FORMATS]
            print('%-28s' % how, *('%9s' % f'{sum(f in bad for f in x)}/{len(x)}' for x in v + [sum(v, [])]))
        for what, kinds in (('healthy files reported', HEALTHY), ('damaged files found', DAMAGED)):
            v = [f for f in every if of(f)[0] in kinds]
            print('%-28s %d of %d = %.1f%%' % (what, sum(f in bad for f in v), len(v), 100 * sum(f in bad for f in v) / len(v)))


def speed(top):
    d = top + '/speed'
    for f in files(top + '/music'):
        if '/01 ' in f:
            to = d + f[len(top + '/music'):]
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.copyfile(f, to)
    os.sync()
    for f in files(d):                                              # all of it is in memory now: this is about the tools, not the disk
        open(f, 'rb').read()
    print(len(files(d)), 'songs,', THREADS, 'threads', flush=True)
    for name, tool in TOOLS.items():
        home, took = tempfile.mkdtemp(), []
        for _ in 1, 2:
            t = time.time()
            tool(d, home)
            took.append(time.time() - t)
        print('%-16s first run %.1f s, second run %.2f s' % (name, *took), flush=True)
    shutil.rmtree(d)


def intact(f):
    """FLAC files carry a checksum of the music itself. ffmpeg decodes, so none of the tools above judges itself"""
    from tags import flac_head
    i = flac_head(f)[1]
    form = {16: 's16le', 24: 's24le'}[i['bits']]
    d = subprocess.run(['ffmpeg', '-nostdin', '-v', 'quiet', '-i', f, '-map', '0:a:0', '-f', form, '-c:a', 'pcm_' + form, '-'], capture_output=True).stdout
    return hashlib.md5(d[:i['samples'] * i['channels'] * i['bits'] // 8]).hexdigest() == i['md5']      # ffmpeg takes bytes after the end for music


def real(top, only=None):
    every = files(top)
    kind = lambda f: f[len(top) + 1:].split('/')[0]
    kinds = sorted(set(map(kind, every)))
    if not only or only == 'labels':
        with ThreadPoolExecutor(THREADS) as pool:
            good = dict(zip(every, pool.map(intact, every)))
        print('music intact by its own checksum:', {k: f'{sum(good[f] for f in every if kind(f) == k)} of {sum(kind(f) == k for f in every)}' for k in kinds}, flush=True)
    for name, tool in TOOLS.items():
        if not only or only in name:
            t = time.time()
            bad = tool(top, tempfile.mkdtemp())
            print('%-16s reported as damaged:' % name, {k: f'{sum(f in bad for f in every if kind(f) == k)} of {sum(kind(f) == k for f in every)}' for k in kinds}, '%.0f s' % (time.time() - t), flush=True)


# ---- duplicates: each tool returns the pairs (folders) that it calls the same recording

@functools.lru_cache
def scored(d):
    """(folder, likeness, muted) of every pair"""
    from likeness import likeness, pcm

    def look(p):
        a, b = sorted(files(p))
        s = likeness(pcm(a), pcm(b))
        return p, s[0] or 0, s[1]
    with ThreadPoolExecutor(THREADS) as pool:
        return list(pool.map(look, sorted({os.path.dirname(f) for f in files(d)})))


def our_ears(d):
    from likeness import SAME
    return {p for p, s, _ in scored(d) if s >= SAME}


def our_rules(d):
    """each pair as if it were one album with the same track twice: would sidetrack.py move one of them?"""
    import sidetrack as m
    from tags import read_tags
    m.DB = tempfile.mkdtemp() + '/library.db'
    c = m.connect()
    for p, s, muted in scored(d):
        pair = sorted(files(p))
        for f in pair:
            t = dict(read_tags(f), artist='one', album=p, disc='1', no='1')
            c.execute('insert into track values(%s)' % ','.join('?' * 13), (f, 1, 1, *t.values(), 'ok', ''))
        c.execute('insert into pair values(?, ?, ?, ?)', (*pair, s, muted))
    gone = m.plan(c)
    lost = collections.Counter(os.path.dirname(f).split('/')[-2] for f in gone if '/words ' in f and '/a.' in f)
    print('   Sidetrack would move the uncensored song:', dict(lost) or 'never')
    return {os.path.dirname(f) for f in gone}


def grouped(groups):
    """pairs whose two files are in one group"""
    return {d for g in groups for d, n in collections.Counter(os.path.dirname(f) for f in g).items() if n > 1}


def czkawka_music(*options):
    def go(d):
        out = tempfile.mkdtemp() + '/x.json'
        subprocess.run(['czkawka_cli', 'music', '-T', str(THREADS), '-d', d, '-H', '-N', '-M', '-C', out, *options], capture_output=True)
        return grouped([e['path'] for e in g] for g in json.load(open(out))) if os.path.exists(out) else set()
    return go


def beets_duplicates(*options):
    def go(d):
        home = tempfile.mkdtemp()
        with open(home + '/config.yaml', 'w') as f:
            f.write(f'directory: {home}\nlibrary: {home}/b.db\nplugins: duplicates\nui: {{color: no}}\nimport: {{copy: no, write: no, autotag: no, duplicate_action: keep}}\n')
        env = dict(os.environ, BEETSDIR=home)
        subprocess.run(['beet', 'import', '-qA', d], capture_output=True, env=env)
        groups = collections.defaultdict(list)
        for line in subprocess.run(['beet', 'duplicates', '-F', '-f', '$path', *options], capture_output=True, text=True, errors='replace', env=env).stdout.splitlines():
            groups[os.path.dirname(line)].append(line)              # beets prints no groups: both files listed counts as found
        return grouped(groups.values())
    return go


def jdupes(d):
    out = subprocess.run(['jdupes', '-rq', d], capture_output=True, text=True, errors='replace').stdout
    return grouped(g.split('\n') for g in out.strip().split('\n\n'))


PAIRS = {'Sidetrack, sound alone': our_ears, 'Sidetrack': our_rules, 'jdupes': jdupes, 'Czkawka content': czkawka_music('-s', 'CONTENT'), 'Czkawka tags': czkawka_music('-s', 'TAGS'),
         'beets default': beets_duplicates(), 'beets artist+title': beets_duplicates('-k', 'artist', '-k', 'title')}


def pairs(top, only=None):
    every, res = sorted({os.path.dirname(f) for f in files(top)}), {}
    for name, tool in PAIRS.items():
        if not only or only in name:
            t = time.time()
            res[name] = tool(top)
            print(name, '%.0f s' % (time.time() - t), flush=True)
    kinds = sorted({p.split('/')[-2] for p in every})
    print('\n%-26s' % 'called the same', *('%22s' % k for k in kinds))
    for name, same in res.items():
        print('%-26s' % name, *('%22s' % f'{sum(p in same for p in every if p.split("/")[-2] == k)}/{sum(p.split("/")[-2] == k for p in every)}' for k in kinds))


if __name__ == '__main__':
    commands = dict(make=make, damage=damage, real=real, speed=speed, pairs=pairs)
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
