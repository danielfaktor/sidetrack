# AGENTS.md

Sidetrack is a command-line tool in Python. It finds damaged and duplicate songs in a music library and moves them to a set-aside folder, from where `undo` brings them back. It works on people's real, often irreplaceable music, so in every doubt the file stays where it is.

- `README.md`: install steps, commands, settings, output formats, error messages. Read it before you guide someone.
- `docs/how-it-decides.md`: every rule and threshold. Read it before you explain or change a decision.
- `docs/comparison.md`: the benchmark and how to repeat it. Read it before you change a test or a threshold.
- `docs/sockseek.md`: only for `refetch.py`.

## Helping someone use it

Most people who ask are new to the terminal. Give one command, wait for its output, then give the next.

1. Set up with steps 1 to 3 of the quick start. Done when `./sidetrack.py report` prints `nothing would move`.
2. Scan. Done when the summary line says `still to test 0`, or the person wants to go on with what is tested so far.
3. Read the report together. Done when the person has seen every line, or a fair sample of a long list, and knows why those files would move.
4. Move, once the person has said yes to that report. `move force` skips the 1% safety stop, so it needs its own yes.
5. Show the way back: `./sidetrack.py undo TEXT`, with a word from one of the moved paths.

Change the library only through `move` and `undo`. They keep the log that makes every step reversible.

What people often misread:

- A scan of brand-new files finds `0 files`. They count once they've been left alone for 10 minutes.
- `only ... of ... files are visible` right after someone changed the tags of many songs is the same 10-minute rule. Wait and scan again. `scan force` would throw away the results of those songs.
- `undecided` is not damaged. It mostly means that ffmpeg isn't installed.
- A song on two different albums stays twice, on purpose.
- Files that were put back with `undo` are never moved again.

## Changing the code

- Run the tests with `python3 -m unittest discover -s tests`. They need `flac`, `sox` and `mpg123`, make their own songs in a temporary folder and take about half a minute.
- It runs on Linux and macOS, on Python 3.9 or newer, with the standard library, numpy and mutagen. Everything has to work without ffmpeg too. `.github/workflows/tests.yml` checks all of these systems.
- Songs are compared in several threads while others start programs, so avoid `@` and `np.dot` there: on Python 3.9 numpy's own threads then hang.
- Every file leaves the library through `put()` in `sidetrack.py`, which writes to `moved.tsv` before it moves the file. Keep that order.
- A test in `damage.py` returns `ok`, `damaged` or `unsure`. A program that was killed or a file that couldn't be read raises `OSError`, and the file is tested again next time.
- Results are kept in `library.db`. After a change in `damage.py`, old files keep their old result until you run `sqlite3 library.db "update track set state = 'new'"`. After a change in `likeness.py`, run `sqlite3 library.db "delete from pair"`. Then scan again.
- The thresholds (.60, .86, .90, .97) come from measured pairs of real recordings. A new value needs a new measurement with `benchmark/bench.py`.
- The numbers in `README.md`, `docs/comparison.md` and `docs/img/comparison.svg` belong together. Change them in one go, and keep each chart sorted with the best result on top.
- Comments say why, in one line. Text for users is plain English without jargon.
