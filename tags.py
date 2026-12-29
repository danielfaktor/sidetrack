"""Tags and names: reading them quickly, and making "The Band - Song (feat. X) [Remastered 2011]" comparable."""
import os, re, struct, unicodedata
import mutagen


def norm(s):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKD', s.replace('&', 'and')).lower()) or s.strip()


def artist_key(s):
    return norm(re.sub(r'(?i)^the\s+|\s+(feat|ft|featuring)\b.*', '', s))


def title_key(s):
    s = re.sub(r'(?i)[(\[]\s*(feat|ft|featuring|with)\b.*?[)\]]|\b(original mix|(original|album|lp) version)\b', '', s)
    return norm(re.sub(r'(?i)\b(\d{4}\s+)?(digital(ly)?\s+)?remaster(ed)?(\s+\d{4})?\b', '', s))


def flac_head(path):
    """Tags and stream facts in a few small reads (mutagen would pull every embedded picture over the network)."""
    tags, info, fd = {}, None, os.open(path, os.O_RDONLY)
    try:
        if hasattr(os, 'posix_fadvise'):
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_RANDOM)
        start = os.pread(fd, 16384, 0)
        get = lambda pos, n: start[pos:pos + n] if pos + n <= len(start) else os.pread(fd, n, pos)
        at = 10 + (start[6] << 21 | start[7] << 14 | start[8] << 7 | start[9]) if start[:3] == b'ID3' else 0
        if get(at, 4) != b'fLaC':
            raise ValueError('not a FLAC file')
        at, last = at + 4, False
        while not last:
            h = get(at, 4)
            last, kind, size = h[0] >> 7, h[0] & 127, int.from_bytes(h[1:], 'big')
            d, at = get(at + 4, size) if kind in (0, 4) else b'', at + 4 + size
            if kind == 0:
                x = int.from_bytes(d[10:18], 'big')
                info = dict(rate=x >> 44, channels=(x >> 41 & 7) + 1, bits=(x >> 36 & 31) + 1, samples=x & (1 << 36) - 1, md5=d[18:34].hex())
            elif kind == 4:
                z = 4 + struct.unpack_from('<I', d)[0]
                n, z = struct.unpack_from('<I', d, z)[0], z + 4
                for _ in range(n):
                    m = struct.unpack_from('<I', d, z)[0]
                    k, _, v = d[z + 4:z + 4 + m].decode('utf8', 'replace').partition('=')
                    tags.setdefault(k.lower(), v)
                    z += 4 + m
                break
    finally:
        os.close(fd)
    return tags, info


def read_tags(full):
    """what sidetrack.py keeps of a file in its table, except for its place and size"""
    t = {}
    row = dict(artist='', album='', title='', disc='', no='', secs=0, quality=0, md5=None)
    try:
        if full.lower().endswith('.flac'):
            t, i = flac_head(full)
            row.update(secs=i['samples'] / max(i['rate'], 1), quality=i['bits'] * i['rate'], md5=i['md5'] if int(i['md5'], 16) else None)
        else:
            m = mutagen.File(full, easy=True)
            t = {k: str(v[0]) for k, v in (m.tags or {}).items() if v}
            row.update(secs=m.info.length, quality=getattr(m.info, 'bitrate', 0) or 0)
    except OSError:
        raise
    except Exception:                       # broken header: the sound test says what is wrong
        pass
    number = lambda k: (re.match(r'0*(\d+)', t.get(k, '')) or ['', ''])[1]
    row.update(artist=artist_key(t.get('albumartist') or t.get('album artist') or t.get('artist') or ''), album=norm(t.get('album') or ''),
               title=title_key(t.get('title') or ''), disc=number('discnumber'), no=number('tracknumber'))
    return row
