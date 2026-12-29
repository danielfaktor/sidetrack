"""Is an audio file whole? One test per format.

test(path) returns one of
    ('ok', note)        the song is all there
    ('damaged', note)   part of it is missing or broken; the note says from where: 'faulty from 1:23 of 3:45'
    ('unsure', note)    can't tell, so it stays where it is

Extra bytes after the end of the song are common and harmless, so they never count as damage.
"""
import array, os, re, shutil, struct, subprocess, sys, zlib
from tags import flac_head

END = .5                # this many seconds missing at the very end are not worth a new copy


def test(full):
    kind = full.lower().rsplit('.', 1)[1]
    if not os.path.getsize(full):
        return 'damaged', 'empty file'
    return {'flac': flac, 'mp3': mp3, 'ogg': ogg, 'opus': ogg, 'm4a': m4a}.get(kind, other)(full)


def faulty(at, of=None):
    clock = lambda s: '%d:%02d' % divmod(int(s), 60)
    return 'damaged', 'faulty from ' + clock(at) + (' of ' + clock(of) if of else '')


def run(cmd, **more):
    """a program that was killed (memory, shutdown) says nothing about the file"""
    p = subprocess.run(cmd, capture_output=True, **more)
    if p.returncode < 0:
        raise OSError('%s was killed' % cmd[0])
    return p


def read(full):
    with open(full, 'rb') as f:
        d = f.read()
    if len(d) != os.path.getsize(full):
        raise OSError('short read')
    return d


def not_what_it_says(full, kind):
    """no sound found: perhaps another format under a wrong name"""
    with open(full, 'rb') as f:
        h = f.read(12)
    other = h[4:8] == b'ftyp' or h[:4] in (b'OggS', b'RIFF') or (h[:4] == b'fLaC' if kind == 'mp3' else h[:3] == b'ID3' or h[:1] == b'\xff' and h[1:2] > b'\xe0')
    return ('unsure', 'another format inside') if other else ('damaged', 'does not play')


# ---- FLAC: every block has a number and a checksum

def table(poly, bits):
    """checksum of every number of 8 or 16 bits"""
    out = [0]
    for k in range(bits):
        c = 1 << k
        for _ in range(bits):
            c = c << 1 ^ (poly if c >> bits - 1 else 0)
        out += [c ^ x for x in out]
    return out


CRC8, CRC16 = table(0x107, 8), table(0x18005, 16)


def crc16(d):
    """two bytes at a time; a zero in front changes nothing"""
    words, c = array.array('H', bytes(len(d) & 1) + d), 0
    if sys.byteorder == 'little':
        words.byteswap()
    for x in words:
        c = CRC16[c ^ x]
    return c


def block(d, i):
    """(number, samples) of the FLAC block that starts at i, None if there is none"""
    h = d[i:i + 16].ljust(16, b'\0')
    size, n = h[2] >> 4, h[4]
    more = 7 - (n ^ 255).bit_length() if n > 127 else 0             # the number is written like a letter in UTF-8
    if not size or h[3] & 1 or 127 < n < 192 or any(x >> 6 != 2 for x in h[5:5 + more]):
        return None
    n &= 127 if n < 128 else (1 << 6 - more) - 1
    for x in h[5:5 + more]:
        n = n << 6 | x & 63
    at = 5 + more
    if size in (6, 7):
        samples, at = 1 + int.from_bytes(h[at:at + size - 5], 'big'), at + size - 5
    else:
        samples = 192 if size == 1 else 576 << size - 2 if size < 6 else 256 << size - 8
    at += {12: 1, 13: 2, 14: 2}.get(h[2] & 15, 0)
    c = 0
    for x in h[:at]:
        c = CRC8[c ^ x]
    return (n, samples) if c == h[at] else None


def sound_until(d):
    """the sample up to which all blocks follow each other with the right checksum. The last block is not looked at: it has no fixed end"""
    good, due, at, step = 0, 0, None, 0
    for m in re.finditer(rb'\xff[\xf8\xf9]', d):
        i = m.start()
        b = block(d, i)
        if b and at is None:
            step = b[1]
        if not b or (b[0] if d[i + 1] & 1 else b[0] * step) != due:                     # it counts samples or blocks
            continue
        if not crc16(d[at or i:i]):
            good, due, at = due, due + b[1], i
    return good


def flac(full):
    if run(['flac', '-ts', full]).returncode == 0:
        return 'ok', ''
    try:
        i = flac_head(full)[1]
    except (ValueError, IndexError, struct.error):
        return not_what_it_says(full, 'flac')
    if not i or not i['samples']:
        return 'unsure', 'length unknown'
    # flac stops at the first fault, so all it has written until then is sound: is the whole song in there?
    with subprocess.Popen(['flac', '-dcs', '--force-raw-format', '--endian=little', '--sign=signed', full], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        got = sum(len(d) for d in iter(lambda: p.stdout.read(1 << 20), b'')) // (i['channels'] * ((i['bits'] + 7) // 8))
    if p.returncode < 0:
        raise OSError('flac was killed')
    if i['samples'] - got <= END * i['rate']:
        return 'ok', 'extra bytes after the end' if got >= i['samples'] else 'the last moment is missing'
    # It also gives up at stray bytes before the music and at values that are too loud, and other players don't mind either.
    # So the blocks have the last word, read from the disk again and not from memory.
    if hasattr(os, 'posix_fadvise'):
        with open(full, 'rb') as f:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    good = sound_until(read(full))
    return ('ok', 'whole, but the flac program does not take it') if i['samples'] - good <= END * i['rate'] else faulty(good / i['rate'], i['samples'] / i['rate'])


# ---- MP3: no checksums, but a chain of frames in which each one says where the next one starts

KBPS = {3: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320), 2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
HZ = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
START = re.compile(rb'\xff[\xe2\xe3\xf2\xf3\xfa\xfb]')
NOT_SOUND = b'ID3', b'TAG', b'APETAGEX', b'LYRICSBEGIN'


def frame(d, i):
    """(kind, bytes, seconds) of the MP3 frame that starts at i, None if there is none"""
    if i + 4 > len(d) or d[i] != 255 or d[i + 1] & 0xe6 != 0xe2:
        return None
    version, rate, hz = d[i + 1] >> 3 & 3, d[i + 2] >> 4, d[i + 2] >> 2 & 3
    if version == 1 or rate in (0, 15) or hz == 3 or d[i + 3] & 3 == 2:
        return None
    new, hz = version == 3, HZ[version][hz]
    return (version, hz), (144000 if new else 72000) * KBPS[3 if new else 2][rate] // hz + (d[i + 2] >> 1 & 1), (1152 if new else 576) / hz


def sync(d, i, kind=None):
    """the next place from i on where three frames of one kind follow each other"""
    for m in START.finditer(d, i):
        at, k = m.start(), kind
        for _ in range(3):
            f = frame(d, at)
            if not f or k and f[0] != k:
                break
            k, at = f[0], at + f[1]
        else:
            return m.start()


def mp3(full):
    d = read(full)
    tag = 10 + (d[6] << 21 | d[7] << 14 | d[8] << 7 | d[9]) if d[:3] == b'ID3' and len(d) > 10 else 0
    at = sync(d, tag)
    if at is None:
        at = sync(d, 0)
    if at is None:
        return not_what_it_says(full, 'mp3')
    kind, size, secs = frame(d, at)
    x = re.search(rb'(?:Xing|Info)...[\x01\x03\x05\x07\x09\x0b\x0d\x0f](....)|VBRI.{10}(....)', d[at:at + min(size, 80)], re.S)
    due = 1 + int.from_bytes(x[1] or x[2], 'big') if x else 0       # that note is a frame of its own and does not count itself
    n, fault, last = 0, None, at
    while True:
        f = frame(d, at)
        if f and f[0] == kind:
            n, last, at = n + 1, at, at + f[1]
            continue
        to = sync(d, last + 4, kind) if at < len(d) else None       # it may be in the last frame, if that was cut short
        if to is None:
            break
        if fault is None and not (to > at and d[at:at + 11].startswith(NOT_SOUND)):
            fault = n
        at = to
    if due > 1:
        if (due - n) * secs > (END if fault is None else .1):
            return faulty((n if fault is None else fault) * secs, due * secs)
    elif fault is not None:
        return faulty(fault * secs)
    elif at > len(d) and loud(d[max(0, last - 40 * size):]) or not d[at:].strip(b'\0') and len(d) - at > 38 * size:
        return faulty(n * secs)                                     # ends inside a frame while the music plays, or with a second or more of nothing
    return 'ok', ''


def loud(d):
    """is there music in the last tenth of a second?"""
    s = memoryview(run(['mpg123', '-q', '-s', '-m', '-e', 's16', '-r', '8000', '-'], input=d).stdout).cast('h')[-800:]
    return sum(x * x for x in s) > len(s) * 100 ** 2                # about -50 dB


# ---- Ogg Vorbis and Opus: a chain of pages, each with a number and a checksum; the last one is marked

TURNED = bytes(int(f'{i:08b}'[::-1], 2) for i in range(256))


def checksum(page):
    """Ogg's CRC is the one of zlib with all bits the other way round"""
    return int(f'{zlib.crc32(page.translate(TURNED), 0xffffffff) ^ 0xffffffff:032b}'[::-1], 2)


def ogg(full):
    d = read(full)
    at, over, played, rate, pages = 0, 0, 0, 48000, {}              # Opus always counts in 48000ths
    while d[at:at + 4] == b'OggS' and at + 27 <= len(d):
        start = at + 27 + d[at + 26]
        page = d[at:start + sum(d[at + 27:start])]
        number, stream = int.from_bytes(page[18:22], 'little'), page[14:18]
        if checksum(page[:22] + bytes(4) + page[26:]) != int.from_bytes(page[22:26], 'little') or number != pages.get(stream, number - 1) + 1:
            break
        if d[start:start + 7] == b'\x01vorbis':
            rate = int.from_bytes(d[start + 12:start + 16], 'little')
        if page[6:14] != b'\xff' * 8:                               # no song position on this page
            played = int.from_bytes(page[6:14], 'little')
        pages[stream], over, at = number, page[5] & 4, at + len(page)
    if not pages:
        return not_what_it_says(full, 'ogg')
    if at == len(d):
        return 'ok', ''
    return ('ok', 'extra bytes after the end') if over else faulty(played / rate)


# ---- M4A (AAC, Apple Lossless): boxes that say how long they are. Finds missing and blank parts; for single wrong bytes it needs ffmpeg

def m4a(full):
    d = read(full)
    at, boxes = 0, []
    while at + 8 <= len(d):
        size, name = struct.unpack_from('>I4s', d, at)
        if size == 1:
            size = int.from_bytes(d[at + 8:at + 16], 'big')
        size = size or len(d) - at
        if size < 8 or not re.fullmatch(rb'[ -~\xa9]{4}', name):    # harmless bytes at the end, or something is missing before
            break
        boxes.append((name, at, size))
        at += size
    if not boxes:
        return not_what_it_says(full, 'm4a')
    i = re.search(rb'mvhd\0.{11}(....)(....)', d, re.S)              # ticks per second, length in ticks
    whole = int.from_bytes(i[2], 'big') / max(int.from_bytes(i[1], 'big'), 1) if i else 0
    for name, start, size in boxes:
        hole = d.find(bytes(8192), start, start + size) if name == b'mdat' else -1        # packed sound never has 8 KB of nothing
        if hole >= 0 or start + size > len(d) and name in (b'mdat', b'moov', b'moof'):
            return faulty(whole * ((hole if hole >= 0 else len(d)) - start) / size, whole)
    if not {b'moov', b'mdat'} <= {name for name, _, _ in boxes}:
        return faulty(0, whole)
    return other(full) if shutil.which('ffmpeg') else ('ok', 'single wrong bytes not tested')


def other(full):
    if not shutil.which('ffmpeg'):
        return 'unsure', 'needs ffmpeg'
    p = run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', full, '-map', '0:a', '-f', 'null', '-'])
    error = p.stderr.decode('utf8', 'replace').strip().split('\n')[0]
    return ('damaged', 'does not decode: ' + re.sub(r'\s+', ' ', error)[:80]) if p.returncode or error else ('ok', '')
