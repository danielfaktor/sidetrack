#!/usr/bin/env python3
"""Finds damaged and duplicate songs in a music library and moves them aside. Nothing is ever deleted.

  sidetrack.py scan [HOURS] [force]   test the sound of new and changed files, stop after HOURS
                                      force: even if over 10% of the known files are gone
  sidetrack.py report                 list what would move, and why
  sidetrack.py move [force]           move it to the set-aside folder, one line each in its moved.tsv
                                      force: even if it is over 1% of the library
  sidetrack.py undo TEXT              put back moved files whose path contains TEXT, and leave them alone from then on

The folders are in settings.ini. Help: README.md. How it decides: docs/how-it-decides.md
"""
import collections, configparser, os, re, shutil, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor
import damage
from likeness import SAME, likeness, pcm
from tags import read_tags, title_key

HERE = os.path.dirname(os.path.abspath(__file__))


def settings(part):
    c = configparser.ConfigParser(interpolation=None)               # a % in a folder name is just a %
    c.read(HERE + '/settings.ini')
    return c[part] if part in c else {}


def place(name):
    """a folder from settings.ini, with ~ for the home folder"""
    p = settings('folders').get(name, '').strip('\'" ')        # some terminals put quotes around a path
    return p and os.path.abspath(os.path.expanduser(p))


MUSIC, HOLD = place('music'), place('set_aside')
UNSORTED = '/' + settings('folders').get('unsorted', '').strip('/')     # not set: '/', which is every folder, so none loses
WORKERS = int(settings('folders').get('workers', 3))
DB = HERE + '/library.db'
STILL = 600             # seconds that a file must be left alone before it is looked at: downloads may still be writing
AUDIO = ('.flac', '.mp3', '.m4a', '.ogg', '.opus', '.wav', '.aac', '.wma')
VERSIONS = ('instrumental', 'live', 'acoustic', 'mix', 'edit', 'version', 'demo', 'clean', 'explicit', 'mono', 'stereo',
            'karaoke', 'cappella', 'capella', 'radio', 'session', 'extended', 'unplugged', 'orchestral', 'dub', 'altern')
LEFTOVERS = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.log', '.cue', '.txt', '.nfo', '.m3u', '.m3u8', '.sfv', '.md5', '.lrc',
             '.pdf', '.url', '.accurip', '.ini', '.db', '.ds_store', '.htm', '.html', '.rtf', '.doc')
TRASH = ('lost+found', '#recycle', '@recycle', '$recycle.bin', '@eadir', '#snapshot', '@recently-snapshot', 'system volume information')
folder = os.path.dirname


# ---- the library table: what is known about every file, so that a file is read once

def connect():
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    c.executescript('''create table if not exists track(path text primary key, size int, mtime real, artist text, album text, title text,
        disc text, no text, secs real, quality int, md5 text, state text, note text);
        create table if not exists pair(a text, b text, score real, muted int, primary key(a, b));
        create table if not exists keep(path text primary key);''')
    return c


def walk():
    """path -> (size, mtime) of every audio file that nobody is writing to. Names that are no proper text are left out: no table or log could hold them"""
    def look(d):
        dirs, files = [], []
        try:
            entries = list(os.scandir(d))
        except (PermissionError, FileNotFoundError) as e:       # not ours to read, or gone this very moment
            print('skipped:', e, file=sys.stderr)
            return dirs, files
        for e in entries:
            if e.is_dir(follow_symlinks=False):
                if not e.name.startswith('.') and e.name.lower() not in TRASH:      # unfinished downloads and other programs' own folders
                    dirs.append(e.path)
            elif e.is_file(follow_symlinks=False) and e.name.lower().endswith(AUDIO) and not re.search('[\t\r\n\udc80-\udcff]', e.path):
                try:                                            # a link is no second copy, so links are left out
                    s = e.stat()
                except FileNotFoundError:
                    continue
                if max(s.st_mtime, s.st_ctime) < time.time() - STILL:
                    files.append((e.path[len(MUSIC):], (s.st_size, s.st_mtime)))
        return dirs, files
    found, todo = {}, [MUSIC]
    with ThreadPoolExecutor(8) as x:
        while todo:
            level, todo = todo, []
            for dirs, files in x.map(look, level):
                todo += dirs
                found.update(files)
    return found


def groups(c):
    """tracks of one album title by one artist, over all folders"""
    g = collections.defaultdict(list)
    for r in c.execute("select * from track where artist != '' and album != '' order by path"):
        g[r['artist'], r['album']].append(r)
    return [v for v in g.values() if len(v) > 1]


def slot(a, b):
    """same place on the album, as far as the tags say"""
    return a['no'] and a['no'] == b['no'] and (not a['disc'] or not b['disc'] or a['disc'] == b['disc'])


def named(r):
    """title and file name: some versions are marked in only one of them"""
    return r['title'] + ' ' + title_key(os.path.basename(r['path']))


def suspects(c):
    """pairs that the tags suggest and the sound has not judged yet"""
    done = {(a, b) for a, b in c.execute('select a, b from pair')}
    for g in groups(c):
        for i, b in enumerate(g):
            for a in g[:i]:
                near = slot(a, b) or a['title'] == b['title'] and (folder(a['path']) != folder(b['path']) or a['disc'] != b['disc'])
                if near and not (a['md5'] and a['md5'] == b['md5']) and abs(a['secs'] - b['secs']) <= 3 and (a['path'], b['path']) not in done:
                    yield a['path'], b['path']


def forget(c, paths):
    for t, k in (('track', 'path'), ('pair', 'a'), ('pair', 'b')):
        c.executemany(f'delete from {t} where {k} = ?', [(p,) for p in paths])
    c.commit()


def run(work, items, until=None, workers=None):
    """(item, result) as they come, until the time is up. One odd file must not stop the night: it gets no result."""
    def safe(x):
        try:
            return x, work(x)
        except Exception as e:
            print('not tested, next time again:', x, repr(e), file=sys.stderr)
    workers = workers or WORKERS
    pool, waiting = ThreadPoolExecutor(workers), collections.deque()
    try:
        for x in items:
            if until and time.time() > until:
                break
            waiting.append(pool.submit(safe, x))
            if len(waiting) > 8 * workers and (r := waiting.popleft().result()):
                yield r
        yield from filter(None, (w.result() for w in waiting))
    finally:
        pool.shutdown(cancel_futures=True)              # Ctrl-C does not wait for the rest


def store(c, sql, rows, what, of):
    """commits now and then: an interrupted run keeps its work, and the disk is spared a write per track"""
    watched = sys.stderr.isatty()
    for n, row in enumerate(rows, 1):
        c.execute(sql, row)
        if n % 50 == 0:
            c.commit()
        if watched and n % 10 == 0:
            print(f'\r{what}: {n} of {of} ', end='', file=sys.stderr, flush=True)
    c.commit()
    if watched:
        print('\r\033[K', end='', file=sys.stderr, flush=True)


def tally(kinds):
    return ', '.join(f'{k} {n}' for k, n in sorted(collections.Counter(kinds).items()))


def scan(hours=None, force=None):
    if missing := [x for x in ('flac', 'sox', 'mpg123') if not shutil.which(x)]:
        sys.exit('not installed: ' + ', '.join(missing) + '. See step 1 of the quick start in README.md')
    until, c, found = time.time() + float(hours) * 3600 if hours else None, connect(), walk()
    known = {r['path']: (r['size'], r['mtime']) for r in c.execute('select path, size, mtime from track')}
    if len(known) - len(found) > max(20, len(known) / 10) and not force:
        sys.exit('only %d of %d files are visible: nothing done. Is the drive with the music connected? If you have just changed many files, wait 10 minutes and scan again. If you deleted them yourself: "scan force".' % (len(found), len(known)))
    forget(c, [p for p in known if found.get(p) != known[p]])
    fresh = [p for p in found if known.get(p) != found[p]]
    if shutil.which('ffmpeg'):          # perhaps installed since the last scan: what needed it is tested again
        c.execute("update track set state = 'new' where note in ('needs ffmpeg', 'single wrong bytes not tested')")
    store(c, 'insert into track values(%s)' % ','.join('?' * 13), ((p, *found[p], *r.values(), 'new', '') for p, r in run(lambda p: read_tags(MUSIC + p), fresh, workers=max(8, 2 * WORKERS))), 'reading tags', len(fresh))
    pairs = list(suspects(c))
    store(c, 'insert or replace into pair values(?, ?, ?, ?)', ((*p, *s) for p, s in run(lambda p: likeness(pcm(MUSIC + p[0]), pcm(MUSIC + p[1])), pairs, until)), 'comparing pairs', len(pairs))
    twins = {p for row in c.execute('select a, b from pair where score >= .6') for p in row}
    twins |= {p for p, in c.execute('select path from track where md5 in (select md5 from track where md5 is not null group by artist, album, md5 having count(*) > 1)')}
    todo = sorted((r[0] for r in c.execute("select path from track where state = 'new'")), key=lambda p: (p not in twins, p))
    store(c, 'update track set state = ?, note = ? where path = ?', ((*r, p) for p, r in run(lambda p: damage.test(MUSIC + p), todo, until)), 'testing songs', len(todo))
    n = dict(c.execute('select state, count(*) from track group by state').fetchall())
    print('%s: %d files, %d new or changed, %d pairs compared; tested %d, damaged %d, undecided %d, still to test %d' % (
        time.strftime('%F %T'), len(found), len(fresh), len(pairs), sum(n.values()) - n.get('new', 0), n.get('damaged', 0), n.get('unsure', 0), n.get('new', 0)))


# ---- what goes and what stays

def plan(c):
    """path -> (kind, the copy that stays, why)"""
    spared = {r[0] for r in c.execute('select path from keep')}
    score = {(a, b): s or 0 for a, b, s, _ in c.execute('select * from pair')}
    lacks = {(a, b)[::-m] for a, b, _, m in c.execute('select * from pair where muted != 0')}      # (path, copy that has what is silent in it)
    out = {r['path']: ('damaged', '', r['note']) for r in c.execute("select path, note from track where state = 'damaged'") if r['path'] not in spared}

    def alike(a, b):
        return 1 if a['md5'] and a['md5'] == b['md5'] else min(.999, score.get((min(a['path'], b['path']), max(a['path'], b['path'])), 0))

    for g in groups(c):
        g = [r for r in g if r['state'] == 'ok' and r['path'] not in spared]
        repeat = set()                      # tracks of a disc that is wholly on another disc of the same folder: a second numbering
        discs = collections.defaultdict(list)
        for r in g:
            discs[folder(r['path']), r['disc']].append(r)
        for (d, n), v in sorted(discs.items(), key=lambda x: len(x[1])):
            others = [r for (e, m), w in discs.items() if e == d and m != n for r in w if r['path'] not in repeat]
            if all(any(alike(r, o) >= .97 for o in others) for r in v):
                repeat |= {r['path'] for r in v}
        full = collections.Counter(folder(r['path']) for r in g)
        shared = collections.Counter()      # (folder, other folder) -> how many of its tracks are certain copies
        for r in g:
            shared.update({(folder(r['path']), folder(o['path'])) for o in g if folder(o['path']) != folder(r['path']) and alike(o, r) >= SAME})
        kind = collections.Counter((folder(r['path']), r['quality']) for r in g)
        clean = {r['path'] for r in g if any((r['path'], o['path']) in lacks and alike(r, o) >= SAME for o in g)}

        def rank(r):
            d = folder(r['path'])
            return (r['quality'] > 600000, r['path'] not in clean, r['path'] not in repeat, full[d] * (1 if d.startswith(UNSORTED) else 1.25), kind[d, r['quality']],
                    r['quality'], not re.search(r' \(\d\)\.\w+$', r['path']), -len(r['path']))

        def copy(stays, r):
            s = alike(stays, r)
            if s < .6 or (stays['path'], r['path']) in lacks:           # .6 is the least that any rule below takes
                return False
            if folder(stays['path']) == folder(r['path']) and not slot(stays, r):
                return r['path'] in repeat and s >= .97
            marks = {w for w in VERSIONS if (w in named(stays)) != (w in named(r))}
            if s < 1 and marks:                                         # "radio edit" can be a mere label, these four never are
                return s >= .97 and not marks & {'mono', 'stereo', 'clean', 'explicit'}
            n = shared[folder(r['path']), folder(stays['path'])]        # the last odd track of a folder that is a copy goes along
            return s >= (.6 if n >= 3 and n >= .75 * full[folder(r['path'])] else SAME if stays['title'] == r['title'] else .9)

        stay = []
        for r in sorted(g, key=rank, reverse=True):
            k = next((s for s in stay if copy(s, r)), None)
            if k:
                out[r['path']] = ('duplicates', k['path'], 'same sound' if alike(k, r) == 1 else 'likeness %.2f' % alike(k, r))
            else:
                stay.append(r)
    return out


def report():
    c = connect()
    p = plan(c)
    for path, (kind, stays, why) in sorted(p.items(), key=lambda x: (x[1][0], x[0])):
        print(kind, path, why, *['stays: ' + stays] * bool(stays), sep='\t')
    for path, why in c.execute("select path, note from track where state = 'unsure' order by path"):
        print('undecided, stays', path, why, sep='\t')
    print('would move: ' + tally(k for k, _, _ in p.values()) if p else 'nothing would move')


def put(kind, path, why):
    """moves a file from the library to the set-aside folder"""
    to = f'{HOLD}/{kind}{path}'
    if os.path.lexists(to):
        to = f'{HOLD}/{kind}/again-{int(time.time())}{path}'
    os.makedirs(folder(to), exist_ok=True)
    with open(HOLD + '/moved.tsv', 'a') as f:       # written first, so that nothing can move without a trace
        print(time.strftime('%F %T'), kind, path, why, to[len(HOLD):], sep='\t', file=f)
    os.rename(MUSIC + path, to)


def move(force=None):
    c = connect()
    p, total = plan(c), c.execute('select count(*) from track').fetchone()[0]
    if len(p) > max(20, total / 100) and not force:
        sys.exit('%d files would move, over 1%% of the library: nothing moved. Look at "report". If the list is right: "move force".' % len(p))
    os.makedirs(HOLD, exist_ok=True)
    if os.stat(HOLD).st_dev != os.stat(MUSIC).st_dev:
        sys.exit('The set-aside folder must be on the same drive as the music: nothing moved.')
    done = collections.Counter()
    for path, (kind, stays, why) in p.items():
        try:
            s, r = os.stat(MUSIC + path), c.execute('select size, mtime from track where path = ?', (path,)).fetchone()
            if (s.st_size, s.st_mtime) != tuple(r) or stays and not os.path.getsize(MUSIC + stays):
                continue
            put(kind, path, 'copy of ' + stays if stays else why)
        except OSError as e:
            print('not moved:', path, e, file=sys.stderr)
            continue
        forget(c, [path])
        done[kind] += 1
    for d, kind in {(folder(q), k) for q, (k, _, _) in p.items()}:      # covers and logs go along when nothing else is left
        try:
            while d != '/' and os.path.isdir(MUSIC + d) and all(f.lower().endswith(LEFTOVERS) for _, _, fs in os.walk(MUSIC + d) for f in fs):
                for top, _, fs in os.walk(MUSIC + d):
                    for f in fs:
                        put(kind, os.path.join(top, f)[len(MUSIC):], 'left over in a folder without music')
                for top, _, _ in os.walk(MUSIC + d, topdown=False):
                    os.rmdir(top)
                d = folder(d)
        except OSError as e:                # a download has just landed in there
            print('folder stays:', d, e, file=sys.stderr)
    print(time.strftime('%F %T') + (': moved: ' + tally(done.elements()) if done else ': nothing moved'))


def moved():
    """the log of all moves: (time, kind, path in the library, why, path in the set-aside folder)"""
    if not os.path.exists(HOLD + '/moved.tsv'):
        return []
    with open(HOLD + '/moved.tsv') as f:
        return [line.rstrip('\n').split('\t') for line in f]


def undo(text):
    c, n = connect(), 0
    for _, _, path, _, at in moved():
        if text in path and os.path.isfile(HOLD + at):
            if os.path.lexists(MUSIC + path):
                print('its place is taken, left in', HOLD + at)
                continue
            os.makedirs(folder(MUSIC + path), exist_ok=True)
            os.rename(HOLD + at, MUSIC + path)
            c.execute('insert or ignore into keep values(?)', (path,))
            n += 1
    c.commit()
    print('put back', n)


if __name__ == '__main__':
    commands = {'scan': (scan, r'(\d*\.?\d+)?( ?force)?'), 'report': (report, ''), 'move': (move, '(force)?'), 'undo': (undo, '(.+)')}
    command, form = commands.get((sys.argv + [''])[1], (None, ''))
    args = command and re.fullmatch(form, ' '.join(sys.argv[2:]), re.S)
    if not args:                    # strict, because a typo after "move" must not count as "force"
        sys.exit(__doc__)
    if not MUSIC or not HOLD:
        sys.exit('Copy settings.example.ini to settings.ini and fill in your folders first.')
    if not os.path.isdir(MUSIC):
        sys.exit('The music folder in settings.ini does not exist: ' + MUSIC)
    if (HOLD + '/').startswith(MUSIC + '/') and '/.' not in HOLD[len(MUSIC):]:
        sys.exit('The set-aside folder is inside the music folder and would be scanned too. Choose another place in settings.ini.')
    try:
        command(*args.groups())
    except KeyboardInterrupt:
        sys.exit('\nStopped. The next run goes on from here.')
