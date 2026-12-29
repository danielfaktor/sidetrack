# Downloading damaged songs again (optional)

[Sockseek](https://github.com/fiso64/sockseek) is a self-hosted client for the Soulseek network. `refetch.py` is for people who download their music with it: it gets a healthy copy of every song that `sidetrack.py` has set aside as damaged. If you don't use Sockseek, ignore this page. The main tool works without it, and the two projects are independent of each other.

What you may download depends on the law where you live.

## What it does

1. It looks for damaged songs that the library has no healthy copy of.
2. It asks Sockseek for the same album again, but not from the person who sent the damaged file.
3. The download goes to a separate folder (`.refetch`, next to the music folder), not into the library.
4. On its next run it tests what has arrived and moves **only the missing songs** into the library, with their old name and tags. The rest of the download is deleted.

Healthy songs in your library are not touched.

If the new download is damaged too, the album is asked for again from someone else, up to 5 times. If nobody else has it, the tool tries again after 3 days.

## How it knows that it is the right song

If at least 10 seconds of the damaged copy still play, the sound decides. Other people often use a different title or track number, and sometimes the same title is another recording. Only when too little is left to compare, the title and the length have to match.

## Setting it up

Fill in the `[sockseek]` part of `settings.ini`:

| Setting | What goes there |
|---|---|
| `url` | the address of Sockseek's web interface |
| `key_file` | a file that holds an API key and nothing else |
| `database` | the path of `sockseek.db` (it is only read) |
| `music` | the music folder as Sockseek sees it, for example inside its container. Sockseek must also be able to write to the folder above it, because that's where `.refetch` goes |

Then:

```
./refetch.py list     # what is missing, changes nothing
./refetch.py          # put back what has arrived, ask for the rest
```

Run it once a day, some time after the nightly scan. This line goes below the other one in your crontab:

```
15 7 * * * cd ~/sidetrack && flock -w 7200 sidetrack.lock ./refetch.py >> nightly.log 2>&1
```

## Don't use Sockseek's own "wrong download" for this

It searches for the whole album again and writes over the healthy songs as well.

## Tested with

Sockseek 4.0.0 beta 11. It uses two things that are not documented and may change: the `rerun-draft` address of the API and two tables of the database (`jobs` and `transfers`). Both are still in the code of Sockseek 4.1.0.
