# Comparison with other tools

Measured on December 28, 2026. Every tool got the same files on the same computer. The script that did it is in `benchmark/`, so you can check every number except those that need real music.

One warning first: this comparison was made for Sidetrack, not by an independent tester. That's why the other tools got their best settings, and why the results where they win are here too.

## The tools

| Tool | Version | How it was used |
|---|---|---|
| Sidetrack | this repository | with ffmpeg installed, unless it says otherwise |
| [beets](https://beets.readthedocs.io/en/stable/plugins/badfiles.html) | 2.15.0 | `beet bad`, which runs `flac` 1.5.0 and `mp3val` 0.1.8, and `beet duplicates` by artist and title |
| [Czkawka](https://github.com/qarmin/czkawka) | 12.0.2 | "Broken Files" and "Same Music", by content and by tags, normal settings |
| ffmpeg | 7.1.6 | decodes the file; any error message counts as damage |
| jdupes | 1.28.0 | finds files that are equal byte for byte |

Not measured: dupeGuru (window only), dupsonic and soundalike.

## Damaged songs: made-up files

20 made-up songs were saved in seven formats. Then every file was damaged in six ways. That makes 840 damaged files and 280 healthy ones. Sidetrack was developed with other songs, not with these.

**By kind of damage** (each row has 140 files)

| What was done to the file | Sidetrack | beets | Czkawka | ffmpeg |
|---|---|---|---|---|
| nothing | 0 | 0 | 0 | 0 |
| harmless bytes added after the end | 0 | 67 | 9 | 35 |
| cut off | 140 | 60 | 40 | 79 |
| many blank blocks | 140 | 60 | 62 | 140 |
| one blank block of 32 KB | 140 | 60 | 47 | 140 |
| 32 KB missing in the middle | 140 | 60 | 53 | 140 |
| ten single bytes changed | 101 | 21 | 31 | 102 |
| completely blank | 140 | 140 | 120 | 140 |
| **Damaged files found** (of 840) | **95.4%** | 47.7% | 42.0% | 88.2% |
| **Healthy files reported** (of 280) | **0%** | 23.9% | 3.2% | 12.5% |

In the first two rows, 0 is right. In the others, 140 is right. A file that a tool couldn't open at all counts as found.

**By format** (damaged files found, of 120 each)

| Format | Sidetrack | beets | Czkawka | ffmpeg |
|---|---|---|---|---|
| FLAC | 120 | 120 | 20 | 120 |
| MP3, variable bitrate | 100 | 100 | 42 | 85 |
| MP3, 320 kbit/s, without a length note | 101 | 101 | 42 | 96 |
| M4A with AAC | 120 | 20 | 119 | 120 |
| M4A with Apple Lossless | 120 | 20 | 110 | 120 |
| Ogg Vorbis | 120 | 20 | 20 | 100 |
| Opus | 120 | 20 | 0 | 100 |

- Without ffmpeg, Sidetrack finds 90.6% instead of 95.4%. It then misses single changed bytes in M4A files.
- All tools miss single changed bytes in MP3s, because MP3 has no checksums.
- beets has no test for M4A, Ogg and Opus, but you can add your own test program for them. For FLAC and MP3 it finds as much as Sidetrack, but it also reports every file with harmless extra bytes.

## Damaged songs: real files

258 FLACs from a real library. A FLAC contains a checksum of its music, so there's no guessing here: a file is healthy when the decoded music matches that checksum.

| Reported as damaged | Sidetrack | beets | Czkawka | ffmpeg |
|---|---|---|---|---|
| 80 healthy files | 0 | 0 | 0 | 0 |
| 80 healthy files with extra bytes after the end | 0 | 80 | 0 | 78 |
| 18 healthy files that the `flac` program refuses | 0 | 18 | 0 | 8 |
| 80 damaged files | 80 * | 80 | 0 | 72 |

\* These 80 came from Sidetrack's own set-aside folder, so that number proves nothing about Sidetrack. It shows what the other tools say about the same files.

How much this matters depends on your library. In a test with 57,900 real FLACs, 7.8% had harmless oddities and 0.24% were damaged. `flac -t`, which beets runs, called all of them broken: 4,656 files, of which 140 really were.

1,500 real MP3s, picked at random: Sidetrack reported 5. mp3val and ffmpeg found faults in all 5.

## Duplicates: real songs

The first group is 100 pairs of the same recording on different albums. Both files carry the same recording number (ISRC or MusicBrainz).

The second group is 135 pairs of different versions. Artist and title are the same, but one of the two is an instrumental (82 pairs), acoustic (25), a remix (12), live (8), a demo (7) or a cappella (1). Another 5 pairs were taken out because nothing was left when one recording was subtracted from the other. They are the same recording under two names.

Sidetrack normally compares only songs on the same album. For this test, each pair was treated as one album that has the song twice.

| | Same recording found (of 100) | Other version taken for a copy (of 135) |
|---|---|---|
| **Sidetrack** | **98** | **0** |
| Sidetrack, sound alone, without its rules for titles | 98 | 3 |
| Czkawka, by tags | 89 | 0 |
| beets, by artist and title | 78 | 0 |
| Czkawka, by content | 69 | 47 |
| jdupes | 0 | 0 |

Czkawka took 45 instrumentals and 2 remixes for copies. With a stricter setting (difference 1) it finds 46 of the 100. With a looser one (4) it finds 88, but makes even more mistakes.

By default, beets compares the MusicBrainz numbers of song and album. These pairs are from different albums, so it finds none of them that way. That's intended and not a fault.

**Tags look good in this test, and that's partly the test's fault:** the different versions were picked by the words in their titles, and a title is all that a tag-based tool looks at. The next test shows the other side.

## Duplicates: made-up versions with the same tags

20 made-up songs with a band and a singer, and eight other versions of each. All of them have the same artist and title, as with files from different sources.

| Called the same recording (of 20 each) | Sidetrack | Czkawka, content | Czkawka, tags | beets |
|---|---|---|---|---|
| **The same recording** | | | | |
| saved as MP3 | 20 | 20 | 20 | 20 |
| quieter, starts later | 20 | 20 | 20 | 20 |
| runs 0.4% faster (another tape or record player) | 20 | 0 | 20 | 20 |
| **Another version** | | | | |
| without the singer | 0 | 0 | 20 | 20 |
| another singer | 0 | 0 | 20 | 20 |
| words muted | 2 | 20 | 20 | 20 |
| words played backwards | 2 | 20 | 20 | 20 |
| words beeped over | 0 | 20 | 20 | 20 |

So of 60 censored songs, Sidetrack takes 4 for the original and the others take all 60.

## Speed

140 healthy songs in seven formats, on 4 processor cores, with everything already in memory.

| | First run | Second run |
|---|---|---|
| beets | 2.3 s | 1.3 s |
| Sidetrack | 5.2 s | 0.02 s |
| Czkawka | 7.4 s | 0.03 s |
| ffmpeg | 13.9 s | 13.9 s |

beets is the fastest, but it tests only the 60 FLACs and MP3s among them. Sidetrack and Czkawka remember what they have tested.

With a real library, the disk or the network is the bottleneck, because the first scan reads every file once. Expect at least the time it would take to copy the whole library. After that, a scan only looks at names, sizes and dates, and reads what is new or changed.

## Everyday use

| | Sidetrack | beets | Czkawka |
|---|---|---|---|
| What happens to a find | moves it, never deletes | lists, moves or deletes | lists, deletes or moves to the trash |
| Undo | one command | no | from the trash |
| Which copy stays | the better one (lossless, complete, from the fuller album) | the one with the most complete tags, or your own rule | newest, oldest, biggest or smallest |
| Stops when too much would go | yes, at 1% of the library | no | no |
| Finds copies on other albums | no, on purpose | yes | yes |
| Window with buttons | no | no | yes, it's called Krokiet |
| Runs on | Linux, macOS | Linux, macOS, Windows | Linux, macOS, Windows |
| Also does | nothing else | sorts the library, fixes tags | photos, videos, big files and more |

## Repeat it

You need a computer with an Intel or AMD processor, Docker, about 11 GB of disk space and a quarter of an hour.

```
docker build -t sidetrack-bench benchmark
mkdir data
alias bench='docker run --rm -v "$PWD:/repo:ro" -v "$PWD/data:/data" sidetrack-bench python3 -B /repo/benchmark/bench.py'

bench make /data            # makes the songs
bench damage /data          # first two tables
bench pairs /data/pairs     # made-up versions
bench speed /data
```

You can also test your own music. Copy it into the `data` folder:

- `bench real /data/mine` needs one subfolder per kind in `data/mine`, such as `healthy` and `damaged`. FLAC only.
- `bench pairs /data/mypairs` needs `data/mypairs/<kind>/<number>/` with two songs in each.
