"""Damaged tracks and a download that has come in: only sound, missing tracks may enter the library"""
import os, sqlite3, tempfile, unittest, warnings
from unittest import mock
import mutagen
import songs
from songs import tune
import damage, refetch
import sidetrack as m


class PutBack(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter('ignore', ResourceWarning)

    def test_put_back(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        top = d.name
        m.MUSIC, m.HOLD, m.DB, refetch.NEW = top + '/music', top + '/set-aside', top + '/t.db', top + '/.refetch'
        song = lambda path, seed, secs, cut=False, **tags: songs.flac(top + path, tune(seed, secs * 5), cut, **tags)
        bad, new, x = '/set-aside/damaged/A/X/', '/.refetch/j/A/X (Deluxe)/', dict(artist='A', album='X')
        song(bad + '01. One.flac', 1, 30, True, title='One', tracknumber=1, **x)
        song(bad + '02. Two.flac', 2, 30, True, title='Two', tracknumber=2, **x)
        song(bad + '03. Three.flac', 3, 8, True, title='Three', tracknumber=3, **x)
        song(bad + '04. Four.flac', 4, 30, True, title='Four', tracknumber=4, **x)
        song(bad + '05. Five.flac', 5, 30, True, title='Five', tracknumber=5, **x)
        song('/music/A/X/06. Six.flac', 6, 30, title='Six', tracknumber=6, **x)
        song('/music/B/y!/06. Six.flac', 6, 30, artist='B', album='y!', title='Six', tracknumber=6)
        os.makedirs(m.HOLD + '/damaged/Unsorted/Y')
        open(m.HOLD + '/damaged/Unsorted/Y/07 - B - Seven.flac', 'w').close()
        song(new + '9 Uno.flac', 1, 35, title='Uno', tracknumber=9)                     # the same recording under another title
        song(new + '2 Two.flac', 22, 30, title='Two', tracknumber=2)                    # another one under the same title
        song(new + '3 Three.flac', 33, 8, title='Three', tracknumber=3)                 # too little left to compare: title and length
        song(new + '5 Five.flac', 5, 30, True, title='Five', tracknumber=5)             # damaged as well
        song(new + '6 Six.flac', 6, 30, title='Six', tracknumber=6)                     # not missing
        song('/.refetch/j/B/Y/07. Seven.flac', 7, 30, artist='B', album='Y', title='Seven', tracknumber=7)      # goes where its album is
        paths = [f'/A/X/0{i}. {t}.flac' for i, t in enumerate(('One', 'Two', 'Three', 'Four', 'Five'), 1)] + ['/Unsorted/Y/07 - B - Seven.flac']
        with open(m.HOLD + '/moved.tsv', 'w') as f:
            for p in ['/A/X/01. One (2).flac'] + paths:
                at = '/damaged' + p.replace(' (2)', '')
                print('2026-01-01 00:00:00', 'damaged', p, damage.test(m.HOLD + at)[1], at, sep='\t', file=f)
        c = m.connect()
        c.execute("insert into track(path, artist, album, title, state) values('/A/X CD/04. Four.flac', 'a', 'x', 'four', 'ok'), ('/B/y!/06. Six.flac', 'b', 'y', 'six', 'ok')")
        c.commit()

        six, got, rows = os.stat(m.MUSIC + '/A/X/06. Six.flac'), {}, refetch.missing({})
        self.assertEqual(sorted(r['path'] for r in rows), sorted(set(paths) - {paths[3]}))              # Four has a healthy copy
        self.assertEqual(max(len(r['copies']) for r in rows), 2)
        refetch.put_back('j', rows, got)
        self.assertEqual(got, {paths[0]: paths[0], '/A/X/01. One (2).flac': paths[0], paths[2]: paths[2], paths[5]: '/B/y!/07. Seven.flac'})
        one = mutagen.File(m.MUSIC + paths[0])
        self.assertEqual((one['album'], one['title'], one['tracknumber']), (['X'], ['One'], ['1']))
        self.assertEqual(damage.test(m.MUSIC + paths[0]), ('ok', ''))
        self.assertEqual(mutagen.File(m.MUSIC + '/B/y!/07. Seven.flac')['album'], ['y!'])
        self.assertEqual(os.stat(m.MUSIC + '/A/X/06. Six.flac'), six)                                   # healthy neighbours are not touched
        self.assertEqual(len(os.listdir(m.MUSIC + '/A/X')), 3)
        self.assertEqual([r['path'] for r in refetch.missing(got)], [paths[1], paths[4]])

    def test_a_few_mornings(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        top, tags = d.name, dict(artist='A', album='X', title='One', tracknumber=1)
        m.MUSIC, m.HOLD, m.DB, refetch.NEW, refetch.NOTES = top + '/music', top + '/set-aside', top + '/t.db', top + '/.refetch', top + '/notes.json'
        refetch.SOCKSEEK = dict(database=top + '/s.db', music='/data/music')
        os.makedirs(m.MUSIC)
        songs.flac(m.HOLD + '/damaged/A/X/1.flac', tune(1, 150), True, **tags)
        with open(m.HOLD + '/moved.tsv', 'w') as f:
            print('2026-01-01 00:00:00', 'damaged', '/A/X/1.flac', damage.test(m.HOLD + '/damaged/A/X/1.flac')[1], '/damaged/A/X/1.flac', sep='\t', file=f)
        m.connect()
        s = sqlite3.connect(top + '/s.db', isolation_level=None)
        s.execute('create table transfers(local_path, group_ref, job_id, username, direction, completed_at_utc)')
        s.execute('create table jobs(id, kind, item_name, terminal_outcome)')
        s.execute("insert into jobs values('J1', 'Album', 'A - X', 'Succeeded')")
        s.execute("insert into transfers values('/data/music/A/X/1.flac', 'j1', null, 'someone', 'Download', '2026')")
        asked = []

        def api(path, body=None):
            if not body:
                return {'job': {'album': 'X'}, 'downloadSettings': {}}
            asked.append(body['options']['downloadSettings'])
            s.execute("insert into jobs values(?, 'Album', 'A - X', 'None')", (f'N{len(asked)}',))
            return {'jobId': f'n{len(asked)}'}

        with mock.patch('refetch.api', api):
            refetch.main()                                                                              # asks, but not the one who sent the damaged file
            self.assertEqual(asked[0]['search']['necessaryCond']['bannedUsers'], {'append': ['someone']})
            self.assertEqual(asked[0]['output']['parentDir'], '/data/.refetch/j1')
            refetch.main()                                                                              # on its way: waits
            self.assertEqual(len(asked), 1)
            s.execute("update jobs set terminal_outcome = 'Succeeded' where id = 'N1'")
            s.execute("insert into transfers values('/data/.refetch/j1/1.flac', 'n1', null, 'another', 'Download', '2026')")
            songs.flac(refetch.NEW + '/j1/1.flac', tune(1, 150), True, **tags)
            refetch.main()                                                                              # damaged again: asks once more, neither of the two
            self.assertEqual(asked[1]['search']['necessaryCond']['bannedUsers'], {'append': ['another', 'someone']})
            self.assertFalse(os.path.exists(m.MUSIC + '/A') or os.path.exists(refetch.NEW + '/j1'))
            s.execute("update jobs set terminal_outcome = 'Succeeded' where id = 'N2'")
            songs.flac(refetch.NEW + '/j1/1.flac', tune(1, 150), **tags)
            os.makedirs(refetch.NEW + '/not ours')
            refetch.main()
            self.assertEqual(damage.test(m.MUSIC + '/A/X/1.flac'), ('ok', ''))
            os.makedirs(refetch.NEW + '/j1')                                                            # comes late, nothing is missing any more
            refetch.main()
        self.assertEqual((len(asked), os.listdir(refetch.NEW)), (2, ['not ours']))


if __name__ == '__main__':
    unittest.main()
