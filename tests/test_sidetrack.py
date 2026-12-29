"""A small made-up library with every case the rules know: what moves, what stays, and does undo work?"""
import os, subprocess, sys, tempfile, unittest, warnings
from unittest import mock
import songs
from songs import tune
import damage
import sidetrack as m


class Library(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter('ignore', ResourceWarning)             # the commands leave closing the database to the end of the program
        self.top = tempfile.TemporaryDirectory()
        self.addCleanup(self.top.cleanup)
        m.MUSIC, m.HOLD, m.DB, m.STILL = self.top.name + '/music', self.top.name + '/set-aside', self.top.name + '/t.db', -60

    def save(self, path, x, album, title, no, disc='1', artist='Band', cut=False):
        songs.flac(m.MUSIC + path, x, cut, artist=artist, album=album, title=title, tracknumber=no, discnumber=disc)

    def test_what_moves_and_what_stays(self):
        for i in range(1, 5):
            self.save(f'/Band/One/0{i}. Song {i}.flac', tune(i), 'One', f'Song {i}', i)
        self.save('/Band/One/01. Song 1 (2).flac', tune(1, gain=.5, dull=True, speed=1.003), 'One', 'Song 1 (feat. X)', 1)     # another transfer
        self.save('/Band/One/02. Song 2 (2).flac', tune(2, voice=9), 'One', 'Song 2', 2)                    # another singer: stays
        self.save('/Band/One/09. Song 3.flac', tune(3), 'One', 'Song 3', 9)                                 # the album lists it twice: stays
        self.save('/Band/One/04. Song 4 (mono).flac', tune(4, gain=.9), 'One', 'Song 4 (mono)', 4)          # marked version: stays
        self.save('/Band/One/04. Song 4 (Radio Edit).flac', tune(4, gain=.8), 'One', 'Song 4 (Radio Edit)', 4)     # a mere label
        self.save('/Band/One/01. Song 3.flac', tune(3, gain=.8), 'One', 'Song 3', 1, disc='2')              # a disc that repeats
        self.save('/Band/ONE!/03 - Song 3.flac', tune(3, gain=.7), 'ONE!', 'Song 3', 3)                     # a stray second folder
        self.save('/Band/One/05. Song 5.flac', tune(10, 120, mute=True), 'One', 'Song 5', 5)                # the clean version goes
        self.save('/Band/One/05. Song 5 (2).flac', tune(10, 120), 'One', 'Song 5', 5)
        x = tune(11, 120)
        self.save('/Band/One/06. Song 6.flac', x, 'One', 'Song 6', 6)
        x[500000:520000] = x[500000:520000][::-1].copy()                                                    # a word played backwards: both stay
        self.save('/Band/One/06. Song 6 (2).flac', x * .8, 'One', 'Song 6', 6)
        self.save('/Band/Hits/01. Song 1.flac', tune(1), 'Hits', 'Song 1', 1)                               # on another release: stays
        self.save('/Band/Hits/03. Cut.flac', tune(6), 'Hits', 'Cut', 3, cut=True)
        self.save('/Solo/EP/01. Gone.flac', tune(8), 'EP', 'Gone', 1, artist='Solo', cut=True)
        open(m.MUSIC + '/Solo/EP/02. Rare.ape', 'w').close()                                                # unknown type: hands off
        open(m.MUSIC + '/Band/ONE!/cover.jpg', 'w').close()
        want = {'/Band/One/01. Song 1 (2).flac': '/Band/One/01. Song 1.flac', '/Band/One/01. Song 3.flac': '/Band/One/03. Song 3.flac',
                '/Band/One/04. Song 4 (Radio Edit).flac': '/Band/One/04. Song 4.flac', '/Band/One/05. Song 5.flac': '/Band/One/05. Song 5 (2).flac',
                '/Band/ONE!/03 - Song 3.flac': '/Band/One/03. Song 3.flac', '/Band/Hits/03. Cut.flac': '', '/Solo/EP/01. Gone.flac': ''}

        m.scan()
        plan = m.plan(m.connect())
        self.assertEqual({p: stays for p, (_, stays, _) in plan.items()}, want)
        self.assertEqual({p for p, (kind, _, _) in plan.items() if kind == 'damaged'}, {p for p, stays in want.items() if not stays})

        m.move()
        self.assertFalse([p for p in want if os.path.exists(m.MUSIC + p)])
        self.assertFalse(os.path.exists(m.MUSIC + '/Band/ONE!'))                                            # its cover went along
        self.assertTrue(os.path.exists(m.HOLD + '/duplicates/Band/ONE!/cover.jpg') and os.path.exists(m.MUSIC + '/Solo/EP/02. Rare.ape'))
        self.assertEqual(len(m.moved()), len(want) + 1)

        m.undo('Song 1 (2)')
        m.scan()
        self.assertEqual(m.plan(m.connect()), {})                                                           # put back means: leave it alone
        self.assertTrue(os.path.exists(m.MUSIC + '/Band/One/01. Song 1 (2).flac'))

    def test_album_folder_wins_over_the_unsorted_one(self):
        for top in ('/Band/One', '/New/One'):
            for i in range(1, 4):
                self.save(f'{top}/0{i}. Song {i}.flac', tune(i), 'One', f'Song {i}', i)
        m.scan()
        for unsorted, goes in (('/', '/Band'), ('/New', '/New')):                                           # not set: the shorter path stays
            with mock.patch.object(m, 'UNSORTED', unsorted):
                self.assertEqual({p[:p.index('/One')] for p in m.plan(m.connect())}, {goes})

    def test_odd_files_do_not_stop_the_night(self):
        self.save('/Band/Two/1.flac', tune(1), 'Two', 'Song 1', 1)
        if sys.platform == 'darwin':                                                                        # a Mac does not take such names
            os.remove(m.MUSIC + '/Band/Two/1.flac')
        else:
            os.rename(m.MUSIC + '/Band/Two/1.flac', os.fsencode(m.MUSIC) + b'/Band/Two/caf\xe9.flac')        # not UTF-8
        self.save('/Band/Two/2.flac', tune(2), 'Two', 'Song 2', 2)
        self.save('/Band/Two/3.flac', tune(3), 'Two', 'Song 3', 3)
        self.save('/#recycle/Band/Two/2.flac', tune(2), 'Two', 'Song 2', 2)                                 # the trash of a NAS
        os.symlink(m.MUSIC + '/Band/Two/2.flac', m.MUSIC + '/Band/Two/2 (link).flac')
        os.symlink('/nowhere', m.MUSIC + '/Band/Two/4.flac')
        test = damage.test
        with mock.patch('damage.test', side_effect=lambda f: 1 / 0 if f.endswith('/3.flac') else test(f)):
            m.scan()
        self.assertEqual(dict(m.connect().execute('select path, state from track').fetchall()), {'/Band/Two/2.flac': 'ok', '/Band/Two/3.flac': 'new'})

    def test_ffmpeg_installed_later(self):
        os.makedirs(m.MUSIC)
        with open(m.MUSIC + '/song.wav', 'w') as f:
            f.write('sound')
        state = lambda: m.connect().execute('select state, note from track').fetchone()[:]
        which = m.shutil.which
        with mock.patch('shutil.which', lambda x: None if x == 'ffmpeg' else which(x)):
            m.scan()
            self.assertEqual(state(), ('unsure', 'needs ffmpeg'))
        with mock.patch('shutil.which', lambda x: '/bin/' + x), mock.patch('damage.test', return_value=('ok', '')):
            m.scan()
        self.assertEqual(state(), ('ok', ''))

    def test_stops_when_too_much_would_move_or_the_folder_is_gone(self):
        for i in range(25):
            self.save(f'/Band/Bad/{i}.flac', tune(i, 10), 'Bad', f'Song {i}', i, cut=True)
        m.scan()
        with self.assertRaises(SystemExit):
            m.move()
        self.assertEqual(len(os.listdir(m.MUSIC + '/Band/Bad')), 25)
        os.rename(m.MUSIC, m.MUSIC + ' away')
        os.mkdir(m.MUSIC)
        with self.assertRaises(SystemExit):
            m.scan()
        m.scan(force='force')
        self.assertEqual(m.connect().execute('select count(*) from track').fetchone()[0], 0)

    def test_a_typo_shows_the_help_and_moves_nothing(self):
        for words in ('', 'move now', 'move --help', 'move force x', 'scan soon', 'report x', 'undo', 'delete'):
            p = subprocess.run([sys.executable, m.HERE + '/sidetrack.py', *words.split()], capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout, p.stderr.strip()), (1, '', m.__doc__.strip()), words)


if __name__ == '__main__':
    unittest.main()
