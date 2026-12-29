#!/usr/bin/env python3
"""Gets damaged tracks again through Sockseek. Optional: sidetrack.py works without it. Run it once a day, after the scan.

  refetch.py          put back what has come, ask for what is missing
  refetch.py list     only show what is missing

An album with a damaged track that the library has no healthy copy of is downloaded once more: the same request as the first
time, without the sources it had, into a folder of its own beside the library (.refetch). The next run tests what has come and
puts only the missing tracks into the library, under their old name and tags, or with the rest of their album if those can't
be read any more. What is left in that folder is deleted.
Sockseek's own "wrong download" is no good for this: it writes over the healthy tracks of the album.
"""
import collections, json, os, re, shutil, sqlite3, sys, time, urllib.error, urllib.request
import mutagen
import damage
import sidetrack as m
from likeness import RATE, SAME, likeness, pcm
from tags import norm, read_tags

SOCKSEEK = m.settings('sockseek')           # url, key_file, database, music (the music folder as Sockseek sees it)
NEW = m.folder(m.MUSIC) + '/.refetch'
NOTES = m.HERE + '/refetch.json'
TRIES, PAUSE, MOST = 5, 3 * 86400, 100      # tries per album, wait after a search that found nothing, albums per run
TAGS = ('artist', 'albumartist', 'album', 'title', 'tracknumber', 'discnumber', 'date')


def api(path, body=None):
    with open(SOCKSEEK['key_file']) as f:
        key = f.read().strip()
    r = urllib.request.Request(SOCKSEEK['url'] + '/api/' + path, body and json.dumps(body).encode(), {'X-API-Key': key, 'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=60))


def reading(db):
    return sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=120)


def missing(got):
    """a row of tags for every damaged track without a healthy copy on the same album"""
    have, rows = set(reading(m.DB).execute("select artist, album, title from track where state != 'damaged'")), {}
    for _, kind, path, why, at in sorted(m.moved(), key=lambda x: len(x[2])):        # the plain name before the same one with "(2)"
        if kind != 'damaged' or why.startswith('left over') or not os.path.isfile(m.HOLD + at) or os.path.exists(m.MUSIC + got.get(path, path)):
            continue
        t = read_tags(m.HOLD + at)
        song = (t['artist'], t['album'], t['title']) if t['title'] else path
        if song not in have:
            rows.setdefault(song, dict(t, path=path, why=why, held=m.HOLD + at, copies=[]))['copies'].append(path)
    return list(rows.values())


def albums(rows):
    """job that brought the tracks -> [its name, the tracks, the sources they had]"""
    c, out = reading(SOCKSEEK['database']), {}
    rows = [dict(r, users=set(), job=None) for r in rows]
    by = {SOCKSEEK['music'] + p: r for r in rows for p in r['copies']}
    for path, *ids, user in c.execute("select local_path, group_ref, job_id, username from transfers where direction = 'Download' order by completed_at_utc"):
        if path in by:
            by[path]['users'].add(user)
            jobs = [c.execute("select id, item_name from jobs where id = ? and kind in ('Album', 'Song')", (i.upper(),)).fetchone() for i in ids if i]
            by[path]['job'] = next(filter(None, jobs), by[path]['job'])
    for r in rows:
        job, name = r['job'] or ('', 'not from Sockseek')
        a = out.setdefault(job.lower(), [name, [], set()])
        a[1].append(r)
        a[2] |= r['users'] - {None}
    return out


def ask(job, users):
    """runs the job again without these sources, into its own folder"""
    d = api(f'jobs/{job}/rerun-draft')
    s = d.get('downloadSettings') or {}
    search = s.get('search') or {}
    cond = search.get('necessaryCond') or {}
    banned = cond.get('bannedUsers') or {}
    cond['bannedUsers'] = {'append': sorted({*(banned.get('replace') or []), *(banned.get('append') or []), *users})}
    s.update(search={**search, 'necessaryCond': cond}, output={'parentDir': f"{m.folder(SOCKSEEK['music'])}/.refetch/{job}", 'writeIndex': False},
             skip={'skipExisting': False, 'skipMusicDirs': {'replace': []}})       # no look at the library: that is a scan of all its files
    return api('jobs', {'job': d['job'], 'options': {'profileNames': d.get('profileNames') or [], 'downloadSettings': s}})['jobId'].lower()


def replacement(old, new):
    """The sound new file with the same song. The damaged copy is good up to its fault: with 10 seconds of that the sound decides,
    since other sources may have another title or number, or another recording under the same title. Else title and length."""
    s = re.match(r'faulty from (\d+):(\d+)|plays (\d+)', old['why'])
    left = 0 if not s else int(s[3]) if s[3] else int(s[1]) * 60 + int(s[2])
    x = pcm(old['held'])[:left * RATE] if left >= 10 else ''
    for n in sorted(new, key=lambda n: (n['title'] != old['title'], abs(n['secs'] - old['secs']))):
        apart = abs(n['secs'] - old['secs'])
        if len(x) >= 10 * RATE:
            alike, muted = likeness(x, pcm(n['full'])[:(left + 3) * RATE]) if apart <= 10 else (0, 0)
            same = (alike or 0) >= SAME and muted < 1                   # not the clean version of it
        elif old['title']:
            same = n['title'] == old['title'] and (apart <= 3 or not old['secs'])
        else:                                                           # no tags left either: the file name tells
            same = n['title'] and norm(os.path.splitext(os.path.basename(old['path']))[0]).endswith(n['title'])
        if same and damage.test(n['full'])[0] == 'ok':
            return n


def put_back(job, rows, got):
    """the missing tracks among the new files, if they are sound, go into the library"""
    top = f'{NEW}/{job}'
    new = [dict(read_tags(d + '/' + f), full=d + '/' + f) for d, _, files in os.walk(top) if '/.' not in d[len(top):]
           for f in files if f.lower().endswith(m.AUDIO)]
    for old in rows:
        n = replacement(old, new)
        if not n:
            continue
        to, like, tags = n['full'][len(top):], None, TAGS
        if old['title']:                    # the old name and tags keep the album together
            to, like = os.path.splitext(old['path'])[0] + os.path.splitext(to)[1], old['held']
        elif n['album']:
            rest = [p for p, in reading(m.DB).execute('select path from track where artist = ? and album = ?', (n['artist'], n['album']))]
            for d, _ in collections.Counter(map(m.folder, rest)).most_common(1):
                to, like, tags = d + '/' + os.path.basename(to), m.MUSIC + next(p for p in rest if m.folder(p) == d), ('albumartist', 'album', 'date')
        try:
            if like:
                a, b = mutagen.File(like, easy=True), mutagen.File(n['full'], easy=True)
                b.update({t: a[t] for t in tags if t in a})
                b.save()
        except (OSError, TypeError, mutagen.MutagenError) as e:
            print('tags not copied:', to, e)
        if os.path.lexists(m.MUSIC + to):
            continue
        os.makedirs(m.folder(m.MUSIC + to), exist_ok=True)
        os.rename(n['full'], m.MUSIC + to)
        new.remove(n)
        got.update({p: to for p in old['copies']})
        print('put back:', to, flush=True)


def notebook():
    """asked: job -> [[new job, time], ...]; got: old path -> new path"""
    if not os.path.exists(NOTES):
        return {'asked': {}, 'got': {}}
    with open(NOTES) as f:
        return json.load(f)


def main():
    notes, c, n = notebook(), reading(SOCKSEEK['database']), collections.Counter()

    def save():
        with open(NOTES + '.new', 'w') as f:
            json.dump(notes, f, indent=1)
        os.replace(NOTES + '.new', NOTES)

    wanted = albums(missing(notes['got']))
    for job, (name, rows, users) in wanted.items():
        if not job:
            n['tracks that Sockseek does not know'] += len(rows)
            continue
        tries = notes['asked'].get(job, [])
        if tries:
            last, at = tries[-1]
            outcome = (c.execute('select terminal_outcome from jobs where id = ?', (last.upper(),)).fetchone() or ['gone'])[0]
            if outcome == 'None':
                n['albums on the way'] += 1
                continue
            put_back(job, rows, notes['got'])
            save()
            shutil.rmtree(f'{NEW}/{job}', ignore_errors=True)
            n['tracks put back'] += sum(r['path'] in notes['got'] for r in rows)
            if all(r['path'] in notes['got'] for r in rows):
                continue
            if len(tries) >= TRIES or outcome not in ('Succeeded', 'PartialSuccess') and time.time() - at < PAUSE:
                n['albums given up' if len(tries) >= TRIES else 'albums to look for later'] += 1
                continue
            for j, _ in tries:
                users |= {u for u, in c.execute('select distinct username from transfers where group_ref = ? and username is not null', (j,))}
        if n['albums asked for'] >= MOST:
            continue
        try:
            notes['asked'][job] = tries + [[ask(job, users), time.time()]]
        except urllib.error.HTTPError as e:
            print('refused:', name, e.code, e.read()[:200])
            continue
        save()
        n['albums asked for'] += 1
    for job in set(notes['asked']) - set(wanted):                       # complete in the meantime: the last download is not needed
        shutil.rmtree(f'{NEW}/{job}', ignore_errors=True)
    print(time.strftime('%F %T') + ': refetch:', ', '.join(f'{v} {k}' for k, v in n.items()) or 'nothing missing')


def show():
    for job, (name, rows, users) in albums(missing(notebook()['got'])).items():
        print(f'{name}: {len(rows)} tracks, {len(users)} sources so far, job {job}')
        for r in rows:
            print('   ', r['path'])


if __name__ == '__main__':
    commands = {'': main, 'list': show}
    if len(sys.argv) > 2 or ''.join(sys.argv[1:]) not in commands:
        sys.exit(__doc__)
    if not m.MUSIC or not SOCKSEEK:
        sys.exit('Fill in the folders and the [sockseek] part of settings.ini first.')
    commands[''.join(sys.argv[1:])]()
