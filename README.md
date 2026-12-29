<p align="center">
<img src="docs/img/banner.svg" width="100%" alt="Sidetrack, drawn as a hi-fi receiver. A needle runs over eight songs on the dial and finds a damaged song with a hole in it and a copy of another song. Four buttons: scan, report, move, undo.">
</p>

**Sidetrack** finds damaged and duplicate songs in your music library and puts them to the side. It never deletes anything, and you can undo every move.

| Damaged songs | Duplicates |
|---|---|
| The file is cut off, has holes or doesn't play. FLAC, MP3, Ogg, Opus and M4A are tested. | The same recording is on one album twice, even if the format, volume, title and file name differ. |

It listens to the music, so it can tell a song from its instrumental, live or censored version. It's a free Python program that you run in a terminal. Everything happens on your own computer: no account, no upload.

## How it compares

All tools got the same files on the same computer in December 2026.

<p align="center">
<img src="docs/img/comparison.svg" width="100%" alt="Six bar charts that compare Sidetrack with beets, Czkawka and ffmpeg. The same numbers are in the table below.">
</p>

<details>
<summary>The same numbers as a table</summary>

| | Sidetrack | beets | Czkawka | ffmpeg |
|---|---|---|---|---|
| **Damaged songs** | | | | |
| Damaged files found (of 840, seven formats) | **95%** | 48% | 42% | 88% |
| Healthy files reported by mistake (of 280) | **0%** | 24% | 3% | 13% |
| **Duplicates** | | | | |
| Same recording found (of 100 real pairs) | **98** | 78 | 69 by sound, 89 by tags | can't |
| Other version taken for a copy (of 135 real pairs) | **0** | 0 | 47 by sound, 0 by tags | can't |
| Censored version taken for the original (of 60) | **4** | 60 | 60 | can't |
| **Everyday use** | | | | |
| Testing 140 songs | 5.2 s | 2.3 s * | 7.4 s | 13.9 s |
| The next run skips what is already tested | yes | no | yes | no |
| Undo | yes | no | trash folder | nothing is moved |
| Window with buttons | no | no | yes | no |

\* beets only tests the FLACs and MP3s, which are 60 of the 140.

</details>

What this means in practice: `flac -t` is the usual test for FLAC files, and beets runs it too. In a test with 57,900 real FLAC files, it called 4,656 of them broken. Only 140 really were. Nearly all the others just have a few extra bytes after the last note, which you can't hear.

Use something else if you want to

- click instead of type, use Windows, or clean up photos and other files too: [Czkawka](https://github.com/qarmin/czkawka)
- sort your library and fix its tags: [beets](https://beets.io)
- check a handful of files once: `flac -t song.flac`

## Quick start

Never used a terminal? That's fine. You can copy every command from this page, and nothing in your library changes before step 6.

### 1. Install what it needs

You need a computer with Linux that can see your music folder. (On a Mac, use the box below step 2.) Open the app called Terminal, copy the line for your system, paste it with Ctrl+Shift+V and press Enter. It asks for your password and shows nothing while you type it. That's normal.

Debian, Ubuntu, Linux Mint:

```
sudo apt install git flac sox mpg123 python3-mutagen python3-numpy
```

Fedora:

```
sudo dnf install git flac sox mpg123 python3-mutagen python3-numpy
```

Arch:

```
sudo pacman -S git nano flac sox mpg123 python-mutagen python-numpy
```

`ffmpeg` is optional (the package is called `ffmpeg-free` on Fedora). With it, M4A files are tested more thoroughly, and WAV, AAC and WMA are tested at all. If you install it later, the next scan tests those files again.

### 2. Download Sidetrack

```
git clone https://github.com/danielfaktor/sidetrack.git
cd sidetrack
```

The first line downloads it into a new folder called `sidetrack`. The second line goes into that folder. All commands below only work from there, so type `cd sidetrack` again whenever you open a new terminal.

<details>
<summary>Steps 1 and 2 on a Mac</summary>

Install [Homebrew](https://brew.sh) first. Then type these lines, one after the other:

```
brew install git flac sox mpg123
git clone https://github.com/danielfaktor/sidetrack.git
cd sidetrack
python3 -m venv .venv
source .venv/bin/activate
pip install mutagen numpy
```

Whenever you open a new terminal, type `cd sidetrack` and `source .venv/bin/activate` again. The schedule in "Every night" is for Linux only.

</details>

### 3. Tell it where your music is

```
cp settings.example.ini settings.ini
nano settings.ini
```

The first line makes your own settings file. The second line opens it in a small editor. Check these two lines:

```
music = ~/Music
set_aside = ~/Music-set-aside
```

- `music` is the folder with your songs. `~` means your home folder. A folder on another drive looks more like `/media/anna/MyDrive/Music`. In most terminals you can drag the folder from your file manager into the window, and that types its path.
- `set_aside` is where damaged and duplicate songs go. Sidetrack creates this folder. It must be on the same drive as the music, but not inside the music folder. For the drive above, that would be `/media/anna/MyDrive/Music-set-aside`.

Press Ctrl+O and Enter to save, then Ctrl+X to leave.

### 4. Scan

```
./sidetrack.py scan
```

This only reads your music. The first scan takes a while, because every song is read once: expect at least the time it would take to copy the whole folder. You can stop it with Ctrl+C, and the next scan continues where it ended. To try it for half an hour first, type `./sidetrack.py scan 0.5`.

At the end it prints one line. If `still to test` isn't 0, scan again.

```
2026-12-28 22:07:12: 7 files, 7 new or changed, 1 pairs compared; tested 7, damaged 2, undecided 0, still to test 0
```

### 5. Look at the report

```
./sidetrack.py report
```

It lists what would move, and why:

```
damaged	/Blue Kettle/Small Hours/03 Tram.flac	faulty from 1:39 of 3:19
damaged	/Tin Owl/Low Tide/03 Attic.flac	faulty from 1:35 of 3:12
duplicates	/Tin Owl/Low Tide/02 Ferry (1).flac	likeness 1.00	stays: /Tin Owl/Low Tide/02 Ferry.flac
would move: damaged 2, duplicates 1
```

`stays` is the copy that you keep. To read a long list in your text editor, save it with `./sidetrack.py report > report.txt`.

### 6. Move the files

If you're happy with the list:

```
./sidetrack.py move
```

If that's more than 20 files and more than 1% of your library, it stops and asks you to read the report first. After that, `./sidetrack.py move force` does it.

### 7. Changed your mind?

```
./sidetrack.py undo "Low Tide"
```

This puts back every moved file with "Low Tide" in its path and leaves those files alone from then on. `./sidetrack.py undo /` puts back everything.

> [!IMPORTANT]
> The set-aside folder is never emptied. When you're sure that you don't need the files in it, delete them yourself.

To update Sidetrack, type `git pull` in its folder. To remove it, delete that folder. Neither touches your music.

## If something goes wrong

| You see | What to do |
|---|---|
| `./sidetrack.py: No such file or directory` | You're in another folder. Type `cd ~/sidetrack` first. |
| `./sidetrack.py: Permission denied` | Type `python3 sidetrack.py` instead of `./sidetrack.py`. |
| `not installed: ...` or `No module named ...` | Repeat step 1. |
| `The music folder in settings.ini does not exist` | Check the path in step 3. Capital letters count. |
| `0 files` after a scan | There are no songs in that folder, or they are too new. Files are skipped until they've been left alone for 10 minutes. |
| `... files would move, over 1% of the library` | Read the report. If it's right, type `./sidetrack.py move force`. |
| `only ... of ... files are visible` | The drive with your music isn't connected, or you have just changed many songs (new tags, for example). Then wait 10 minutes and scan again. If you deleted the songs yourself, type `./sidetrack.py scan force`. |
| `The set-aside folder must be on the same drive` | Choose a `set_aside` folder on the drive with your music. |
| `not moved: ... Permission denied` | Your user isn't allowed to change these files. |

Still stuck? [Open an issue](https://github.com/danielfaktor/sidetrack/issues), or let an AI assistant such as ChatGPT, Claude or Gemini guide you. Paste this and fill in the last three lines:

```
Help me use Sidetrack, one step at a time. I'm new to the terminal. Read these two pages first:
https://raw.githubusercontent.com/danielfaktor/sidetrack/main/README.md
https://raw.githubusercontent.com/danielfaktor/sidetrack/main/AGENTS.md
My system:
My music is in this folder:
The last command I typed, and what it printed:
```

## Every night

After the first full scan, a run is short, because only new and changed files are tested. Your computer can do it by itself at 11 PM, if it's on at that time. Type `crontab -e`, choose nano if it asks, add these two lines at the end and save them as in step 3:

```
# scan for up to 8 hours, then move what was found
0 23 * * * cd ~/sidetrack && flock -n sidetrack.lock nice -n 19 ionice -c 3 sh -c "./sidetrack.py scan 8 && ./sidetrack.py move" >> nightly.log 2>&1
```

`nightly.log` in the `sidetrack` folder gets two lines per night: how many files were tested and how many were moved. If `crontab` isn't found, install the package `cronie` and start it: `sudo systemctl enable --now cronie` on Arch, `crond` instead of `cronie` on Fedora.

## Works with Sockseek

[Sockseek](https://github.com/fiso64/sockseek) is a self-hosted client for the Soulseek network. If you download your music with it, the optional script `refetch.py` can replace damaged songs: it asks Sockseek for the same album from another source, tests what arrives and puts only the missing songs back into your library. [How to set it up](docs/sockseek.md).

Sidetrack works without Sockseek, and the two projects are independent of each other.

## What it leaves alone

- the same song on two different albums, such as an album and a greatest-hits collection
- live, acoustic, instrumental, remix, mono, stereo, clean and explicit versions
- songs that an album lists twice on purpose
- files it can't judge, mostly because `ffmpeg` isn't installed (they are listed as "undecided" in the report)
- links, hidden folders and trash folders

It also stops by itself when more than 1% of your library would move, or when many songs are suddenly gone because a drive isn't connected.

## What it can't do

- It has no window, only commands. The receiver at the top is just a picture.
- It needs tags for finding duplicates. Songs without artist and album are only tested for damage.
- A few wrong bytes inside an MP3 stay unnoticed. MP3 has no checksums, so no tool finds them reliably.
- It was tuned mostly on FLAC files, so look at the first report before you move anything.

## Reference

Sidetrack needs Linux or macOS, Python 3.9 or newer, the programs `flac`, `sox` and `mpg123`, and the Python packages `mutagen` and `numpy`. `ffmpeg` is optional. It doesn't run on Windows. WSL, the Linux inside Windows, should work, but nobody has tested that yet.

It tests FLAC, MP3, Ogg Vorbis, Opus and M4A, and with `ffmpeg` also WAV, AAC and WMA.

**Commands**

| Command | What it does | Changes your library? |
|---|---|---|
| `./sidetrack.py scan` | tests every new and changed song | no |
| `./sidetrack.py scan 2` | the same, but stops after 2 hours | no |
| `./sidetrack.py scan force` | the same, even if more than 10% of the known songs are gone. Also with hours: `scan 2 force` | no |
| `./sidetrack.py report` | lists what would move, and why | no |
| `./sidetrack.py move` | moves the files in the report to the set-aside folder | yes |
| `./sidetrack.py move force` | the same, even if it's more than 1% of the library | yes |
| `./sidetrack.py undo TEXT` | puts back every moved file with TEXT in its path | yes |

Anything else shows the help and changes nothing. The exit code is 0 if the command worked and 1 if it stopped, with the reason on the screen.

`report` prints one line per file with tabs in between: `damaged`, `duplicates` or `undecided, stays`, then the path inside the music folder, the reason, and for duplicates the copy that stays.

**Settings** in `settings.ini`, below `[folders]`

| Setting | Meaning | If you leave it out |
|---|---|---|
| `music` | the folder with your songs | needed |
| `set_aside` | the folder for moved songs, on the same drive | needed |
| `unsorted` | a folder inside `music` for songs that aren't sorted yet. If a song is there and in an album folder too, the one in the album folder is preferred | no such folder |
| `workers` | how many songs are tested at the same time | 3 |

**Files** that it writes

| File | What's in it |
|---|---|
| `library.db` in the `sidetrack` folder | what is known about every song (SQLite), so that each one is tested only once |
| `damaged/` and `duplicates/` in the set-aside folder | the moved files, under their old path |
| `moved.tsv` in the set-aside folder | one line per move with tabs in between: time, `damaged` or `duplicates`, old path, reason, new path |

## Read more

- [How it decides](docs/how-it-decides.md) has all the rules.
- [Comparison with other tools](docs/comparison.md) has every number, how it was measured and how to repeat it.
- [Getting damaged songs again](docs/sockseek.md) explains the script for Sockseek.
- [AGENTS.md](AGENTS.md) is for AI assistants, and for people who want to change the code.

<details>
<summary>What the files are for</summary>

| File | What it does |
|---|---|
| `sidetrack.py` | the tool |
| `damage.py` | is a file whole? One test per format |
| `likeness.py` | are two recordings the same? |
| `tags.py` | reads tags and compares names |
| `refetch.py` | optional: downloads damaged songs again with Sockseek |
| `tests/` | run them with `python3 -m unittest discover -s tests` |
| `benchmark/` | the comparison above |

</details>

## License

[MIT](LICENSE). The programs and libraries that Sidetrack uses are installed separately and have licenses of their own.
