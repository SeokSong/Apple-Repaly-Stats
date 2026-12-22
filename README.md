# Apple Replay Stats

Dig into your Apple Music Replay history from the command line. Find your #1 song of every year, songs that stayed in your top 100 for years in a row, comebacks, the artists you left behind, how your taste in genres shifted, and how your yearly Replays compare with your All Time playlist.

It's a single Python script that uses only the standard library. It reads your Replay playlists from the Music app on your Mac, **never changes your library**, and **nothing leaves your computer**.

## Requirements

- macOS with the Music app, signed in to Apple Music
- Python 3.8 or newer (`python3 --version`)
- Your Replay playlists added to your library (the `gather` command helps with this)

The first time you run it, macOS asks whether your terminal may control Music. Allow it. If you clicked "Don't Allow", turn it back on in **System Settings > Privacy & Security > Automation**.

## Quick start

```sh
git clone https://github.com/SeokSong/Apple-Repaly-Stats.git
cd Apple-Repaly-Stats

python3 apple_replay.py gather   # add any missing Replay years to your library
python3 apple_replay.py report   # the full report
```

## Commands

| Command | What it does |
| --- | --- |
| `export` | Reads every Replay playlist in Music and saves it to `replays.json`. |
| `gather` | Lists which years are missing, opens [replay.music.apple.com](https://replay.music.apple.com), and saves each year as you add it to your library. Press Ctrl-C when you're done. |
| `report` | Prints the full report. On a Mac it refreshes from Music first. |
| `song "title"` | Year-by-year ranks for every song whose title matches. |
| `artist "name"` | Every song by a matching artist, with its ranks. |
| `csv` | Writes one row per song per year to `replays.csv`, ready for a spreadsheet. |

Options:

- `-n 20` sets how many rows each report section shows (default 10).
- `--data path/to/file.json` sets where your data is saved (default `replays.json` in the current folder).
- `--since 2018` sets the first year `gather` looks for (default 2015, when Apple Music launched).

Examples:

```sh
python3 apple_replay.py report -n 25
python3 apple_replay.py song "bohemian"
python3 apple_replay.py artist "taylor swift"
```

## What's in the report

**Across your Replays:** your #1 each year, the highest-rated songs overall, the longest runs of consecutive years, comebacks, the biggest climbers from last year to this year, and your top artists.

**How your taste changed:** how much carried over from year to year, the year your taste changed most, your eras, which past year this year sounds most like, your genre mix and how it drifted, how much of each year came from artists that were new to you, your artist of each year, albums you played to death, artists in every Replay, artists you left behind, one-year flings, slow burners, songs that came close but never hit #1, how old your songs were when you played them, your decades, and typical song length.

**Your All Time playlist (if it's in your library):** your all-time favorites and their yearly ranks, favorites that never made a yearly Replay, yearly hits that faded, new songs that went straight to all-time, which years' songs lasted, the year that's most "you", and how your all-time artists and genres compare with this year.

## How the scoring works

- Only the top 100 songs of each Replay count. A #1 song earns 100 points, and a #100 song earns 1.
- The same song on different releases (a single and its album, or a remaster) is counted as one song. Remixes and live versions are counted separately.
- When two artists share a credit ("A & B", "A feat. B", "A x B"), the song goes to A, as long as A also appears on their own somewhere in your Replays.
- Genre and artist shares are weighted by rank, so songs near the top count more.
- A year missing from your saved data breaks streaks. `report` tells you which years are missing.

## Your data

`replays.json` holds your listening history, so it's in `.gitignore` and stays out of the repository. Years are merged as they're saved, so a year you already saved stays saved if you later remove its playlist from your library.
