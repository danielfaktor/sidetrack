"""Files made by hand, whole and damaged: what does damage.py say?"""
import os, struct, tempfile, unittest
from unittest import mock
import numpy as np
import songs
import damage

FRAME = b'\xff\xfb\x90\x64' + bytes(413)                            # .026 s of MP3 at 128 kbit/s


def info(frames):
    """the first frame of most MP3s: how many frames follow"""
    return FRAME[:36] + b'Xing\0\0\0\1' + struct.pack('>I', frames) + bytes(417 - 48)


def pages(n, serial=7):
    """an Opus file with n pages of a second"""
    out = []
    for i in range(n):
        body = b'OpusHead' + bytes(11) if i == 0 else bytes([i % 251 + 1]) * 5000
        sizes = [255] * (len(body) // 255) + [len(body) % 255]
        p = b'OggS\0' + bytes([2 if i == 0 else 4 if i == n - 1 else 0]) + struct.pack('<qIII', i * 48000, serial, i, 0) + bytes([len(sizes)]) + bytes(sizes) + body
        out.append(p[:22] + struct.pack('<I', damage.checksum(p)) + p[26:])
    return out


def m4a(sound):
    box = lambda name, body: struct.pack('>I4s', 8 + len(body), name) + body
    return box(b'ftyp', b'M4A ' + bytes(12)) + box(b'moov', box(b'mvhd', bytes(12) + struct.pack('>II', 1000, 200000))) + box(b'mdat', sound)


class Damage(unittest.TestCase):
    def says(self, name, data, ffmpeg=None):
        with tempfile.TemporaryDirectory() as d, mock.patch('shutil.which', return_value=ffmpeg):
            with open(f'{d}/{name}', 'wb') as f:
                f.write(data)
            return damage.test(f'{d}/{name}')

    def test_mp3_with_a_length_note(self):
        d = info(2000) + FRAME * 2000
        self.assertEqual(self.says('whole.mp3', d), ('ok', ''))
        self.assertEqual(self.says('tags.mp3', b'ID3\4\0\0\0\0\1\0' + bytes(128) + d + b'TAG' + bytes(125))[0], 'ok')
        self.assertEqual(self.says('extra.mp3', d + os.urandom(50000))[0], 'ok')
        self.assertEqual(self.says('cut.mp3', d[:len(d) // 2]), ('damaged', 'faulty from 0:26 of 0:52'))
        self.assertEqual(self.says('blank.mp3', d[:417 * 500] + bytes(32768) + d[417 * 500 + 32768:]), ('damaged', 'faulty from 0:13 of 0:52'))
        self.assertEqual(self.says('missing.mp3', d[:417 * 500] + d[417 * 500 + 32768:])[0], 'damaged')
        self.assertEqual(self.says('only a second.mp3', d[:-417 * 10])[0], 'ok')                    # .26 s at the very end

    def test_mp3_without_a_length_note(self):
        d = FRAME * 2000
        self.assertEqual(self.says('whole.mp3', d), ('ok', ''))
        self.assertEqual(self.says('padded.mp3', d + bytes(5000))[0], 'ok')
        self.assertEqual(self.says('picture.mp3', d + b'APETAGEX' + bytes(90000))[0], 'ok')
        self.assertEqual(self.says('tag inside.mp3', d + b'TAG' + bytes(125) + d)[0], 'ok')          # two files joined
        self.assertEqual(self.says('hole.mp3', d[:417 * 100] + bytes(10 ** 6)), ('damaged', 'faulty from 0:02'))
        self.assertEqual(self.says('blank.mp3', d[:417 * 500] + bytes(32768) + d[417 * 500 + 32768:])[0], 'damaged')
        self.assertEqual(self.says('missing.mp3', d[:417 * 500 + 99] + d[417 * 500 + 33000:])[0], 'damaged')
        for loud, state in (True, 'damaged'), (False, 'ok'):                                        # ends inside a frame: is there still music?
            with mock.patch('damage.loud', return_value=loud):
                self.assertEqual(self.says('cut.mp3', d[:-300])[0], state)

    def test_wrong_or_no_sound(self):
        self.assertEqual(self.says('empty.flac', b''), ('damaged', 'empty file'))
        self.assertEqual(self.says('tags only.mp3', b'ID3\4' + bytes(1322)), ('damaged', 'does not play'))
        self.assertEqual(self.says('really m4a.flac', b'\0\0\0\x20ftypM4A ' + bytes(5000)), ('unsure', 'another format inside'))
        self.assertEqual(self.says('blank.opus', bytes(50000))[0], 'damaged')
        self.assertEqual(self.says('rare.wma', b'x' * 500), ('unsure', 'needs ffmpeg'))

    def test_ogg(self):
        made_by_opusenc = bytes.fromhex(OPUS_PAGE)
        self.assertEqual(damage.checksum(made_by_opusenc[:22] + bytes(4) + made_by_opusenc[26:]), int.from_bytes(made_by_opusenc[22:26], 'little'))
        p = pages(60)
        d = b''.join(p)
        self.assertEqual(self.says('whole.opus', d), ('ok', ''))
        self.assertEqual(self.says('extra.opus', d + bytes(5000))[0], 'ok')
        self.assertEqual(self.says('cut.opus', d[:len(d) // 2]), ('damaged', 'faulty from 0:29'))
        self.assertEqual(self.says('one byte.opus', d[:200000] + b'?' + d[200001:])[0], 'damaged')
        self.assertEqual(self.says('page missing.ogg', b''.join(p[:20] + p[21:])), ('damaged', 'faulty from 0:19'))

    def test_m4a(self):
        sound = os.urandom(400000)
        self.assertEqual(self.says('whole.m4a', m4a(sound))[0], 'ok')
        self.assertEqual(self.says('extra.m4a', m4a(sound) + bytes(500))[0], 'ok')
        self.assertEqual(self.says('looks like a box.m4a', m4a(sound) + b'\x7fAAAjunk' + bytes(500))[0], 'ok')
        self.assertEqual(self.says('cut.m4a', m4a(sound)[:-200000]), ('damaged', 'faulty from 1:40 of 3:20'))
        self.assertEqual(self.says('missing.m4a', m4a(sound)[:100000] + m4a(sound)[132768:])[0], 'damaged')
        self.assertEqual(self.says('blank.m4a', m4a(sound[:100000] + bytes(32768) + sound[132768:]))[0], 'damaged')

    def test_flac(self):
        with tempfile.TemporaryDirectory() as d:
            songs.flac(d + '/x.flac', songs.tune(5))
            whole = open(d + '/x.flac', 'rb').read()
        self.assertEqual(self.says('whole.flac', whole), ('ok', ''))
        self.assertEqual(self.says('extra.flac', whole + bytes(range(256)) * 40), ('ok', 'extra bytes after the end'))
        first = whole.index(b'\xff\xf8')
        self.assertEqual(self.says('stray bytes before the music.flac', whole[:first] + b'junk' * 300 + whole[first:]), ('ok', 'whole, but the flac program does not take it'))
        self.assertEqual(damage.sound_until(whole), 12 * 44100 // 4096 * 4096)                      # all blocks but the last
        one = whole[:len(whole) // 2] + bytes([whole[len(whole) // 2] ^ 1]) + whole[len(whole) // 2 + 1:]
        self.assertTrue(4 * 44100 < damage.sound_until(one) < 8 * 44100)
        self.assertEqual(self.says('one bit.flac', one)[0], 'damaged')
        self.assertEqual(self.says('cut.flac', whole[:len(whole) // 2])[0], 'damaged')
        self.assertEqual(self.says('blank.flac', whole[:len(whole) // 3] + bytes(3000) + whole[len(whole) // 3 + 3000:])[0], 'damaged')


OPUS_PAGE = '4f6767530002000000000000000031b019510000000066543e5101134f707573486561640102380144ac0000000000'

if __name__ == '__main__':
    unittest.main()
