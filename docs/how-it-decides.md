# How it decides

This page explains why a song is moved and why another one stays. You don't need it to use the tool.

## Is a file damaged?

The question is always the same: **is the whole song still there?** Extra bytes after the last note don't count. They are common, and you can't hear them.

Each format has its own way to prove that nothing is missing:

| Format | How it is tested |
|---|---|
| FLAC | Every block has a number and a checksum. The `flac` program decodes the file. If it complains, the tool looks whether the whole song came out anyway. If not, it goes through the blocks itself, because `flac` also refuses some files that other players play without a flaw. |
| MP3 | There are no checksums, but every piece of sound (26 ms) says where the next one starts. The tool follows that chain and looks for gaps, and compares the number of pieces with the length written in the file, if there is one. |
| Ogg, Opus | Every page has a checksum and a number, and the last page is marked. |
| M4A | The file is made of boxes that state their size. The tool looks for cut-off boxes and blank stretches. If ffmpeg is installed, the sound is decoded as well. |
| WAV, AAC, WMA | Only with ffmpeg. Without it they stay "undecided" and are left alone. |

A file is reported when more than half a second is missing at the end, or when there is a gap in the middle.

Before a FLAC counts as damaged, it is read a second time, from the disk and not from memory. That way a hiccup of the disk or the network is not blamed on the file.

## Are two songs the same?

**Step 1: which songs are compared.** Only songs by the same artist on an album with the same title, with the same track number or the same song title, and with at most 3 seconds difference in length. Upper and lower case, punctuation, "feat. X" and "Remastered 2011" are ignored. A song that is also on a greatest-hits album is never compared, so it always stays.

**Step 2: the sound decides.** The tool turns both recordings into a picture of 36 tone bands over time and lays one over the other, in pieces of 4 seconds. The score is how well the *worst tenth* of the song matches, from 0 to 1. Volume, file format and a slightly different speed don't matter. A different singer does.

| Score | What it usually is |
|---|---|
| 1 | the same file, or the same sound in another file |
| .86 and higher | the same recording |
| .4 to .85 | another version: other singer, instrumental, new recording |
| around .1 | another song |

**Step 3: how sure it must be.**

| Situation | Score needed |
|---|---|
| Same title | .86 |
| Different titles | .90 |
| Only one of the two is called live, remix, instrumental, demo, radio edit and so on | .97 |
| Only one of the two is called mono, stereo, clean or explicit | never moved unless the sound is bit for bit the same |
| At least three quarters of a folder (and at least 3 songs) are certain copies of another folder | .60 for the songs that are left over |

**Censored songs.** If one copy goes silent where the other one has a word, it is the clean version and that one goes. If only the voice is missing, or a word is covered by another sound or played backwards, the two count as different versions and both stay.

**Songs that an album lists twice** stay both. The exception is a whole disc that repeats another disc of the same folder.

## Which copy stays?

The first rule that makes a difference decides:

1. lossless (FLAC) before MP3 and the like
2. the complete song before the clean version
3. the copy that is not on a repeated disc
4. the copy in the folder that has more of the album (the `unsorted` folder from the settings needs 25% more to win)
5. the format that the rest of that folder has
6. higher quality
7. a name without "(2)" at the end, then the shorter name

## What keeps your music safe

- **Nothing is deleted.** Files are moved to the set-aside folder. Every move is written to `moved.tsv` before it happens.
- **`undo` puts songs back**, and they are never moved again.
- **A move of more than 1% of the library (and more than 20 files) is refused.** You have to look at the report and say `move force`.
- **If more than 10% of the known files (and more than 20) are suddenly gone, nothing happens.** The drive with the music is probably not connected. If you have just changed many files, wait 10 minutes and scan again. If you deleted them yourself, say `scan force`.
- **Links, hidden folders and trash folders are skipped.** A link is not a second copy, and nothing in the trash should count as the copy that stays.
- **A file is left alone for 10 minutes after its last change**, because a download may still be writing to it.
- **A file that changed since its test is not moved.** It is tested again first.
- **Unknown file types are never touched**, and a folder that still holds one stays where it is.
