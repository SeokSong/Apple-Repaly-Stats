#!/usr/bin/env python3
"""Explore your Apple Music Replay history (macOS, standard library only).

  python3 apple_replay.py export            read Replay playlists from Music -> replays.json
  python3 apple_replay.py gather            find missing years and save them as you add them
  python3 apple_replay.py report            full report (exports first if needed)
  python3 apple_replay.py song "title"      year-by-year ranks for matching songs
  python3 apple_replay.py artist "name"     an artist's songs across all years
  python3 apple_replay.py csv               one row per song per year -> replays.csv

The script never changes your library, and nothing leaves your computer.
"""
import argparse
import csv
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

PROG = "apple_replay.py"
ALL_TIME = "All Time"
REPLAY_URL = "https://replay.music.apple.com"
TOP = 100  # Only a Replay's top 100 count toward ranks and points.

# Read-only: collects song details from every Replay playlist, in playlist order.
JXA = r"""
const music = Application("Music");
const out = [];
const get = (t, prop) => { try { return t[prop](); } catch (e) { return []; } };
for (const p of music.playlists()) {
  const name = p.name();
  if (!/replay|^\s*all[\s-]*time\s*$/i.test(name)) continue;
  const t = p.tracks;
  const names = t.name(), artists = t.artist(), albums = t.album();
  const genres = get(t, "genre"), years = get(t, "year"), secs = get(t, "duration");
  out.push({playlist: name, tracks: names.map((n, i) =>
    ({title: n || "", artist: artists[i] || "", album: albums[i] || "",
      genre: genres[i] || "", released: years[i] || 0, seconds: Math.round(secs[i] || 0)}))});
}
JSON.stringify(out);
"""

FEAT = re.compile(r"\s*[\(\[](?:feat|ft|featuring|with)\b\.?[^\)\]]*[\)\]]", re.I)
REMASTER = re.compile(
    r"\s*(?:[\(\[][^\)\]]*remaster(?:ed)?[^\)\]]*[\)\]]|-\s*[^-]*remaster(?:ed)?.*$)", re.I)
CREDIT_SPLIT = re.compile(r"\s*(?:,|&|\bfeat\b\.?|\bft\b\.?|\bx\b)\s*", re.I)


# ---------------------------------------------------------------- text helpers

def norm(s):
    """Case-, width- and whitespace-insensitive form of a string, for matching."""
    s = unicodedata.normalize("NFKC", s).casefold().replace("\u2019", "'")
    return " ".join(s.split())


def song_key(t):
    """Same song across releases; remixes and live versions stay separate."""
    title = REMASTER.sub("", FEAT.sub("", t["title"])) or t["title"]
    return norm(title), norm(t["artist"])


def label(s):
    return f"{s['title']} - {s['artist']}"


def history(s):
    return ", ".join(f"{y} #{r}" for y, r in sorted(s["ranks"].items()))


def pct(x):
    return f"{100 * x:.0f}%"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def section(title, rows):
    print(f"\n{title}\n" + "-" * len(title))
    print("\n".join(rows) if rows else "(none)")


# ---------------------------------------------------------------- reading and saving

def read_library(quiet=False):
    """Return {year or "All Time": tracks} for the Replay playlists in Music."""
    if sys.platform != "darwin":
        sys.exit("This needs a Mac with the Music app.")
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", JXA],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("Couldn't read Music: " + r.stderr.strip() +
                 "\nCheck System Settings > Privacy & Security > Automation.")
    years = {}
    for p in json.loads(r.stdout):
        m = re.search(r"\b(20\d\d)\b", p["playlist"])
        all_time = not m and re.search(r"all[\s-]*time", p["playlist"], re.I)
        if not (m or all_time) or not p["tracks"]:
            if not quiet:
                print(f"Skipped: {p['playlist']} (no year in name, or empty)")
            continue
        y = m.group(1) if m else ALL_TIME
        if y in years:
            if not quiet:
                print(f"Two playlists for {y}; keeping the longer one.")
            if len(p["tracks"]) <= len(years[y]):
                continue
        years[y] = p["tracks"]
    return years


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(path, found):
    """Merge into the saved file, so a year stays saved if its playlist goes away."""
    data = {**load(path), **found}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    return data


def export(path):
    data = save(path, read_library())
    if not data:
        path.unlink()
        sys.exit(f"No Replay playlists found. Run: python3 {PROG} gather")
    for y in sorted(data):
        print(f"{y}: {len(data[y])} songs")
    print(f"Saved {path}")


def gather(path, since, wait=5):
    """Open Apple's Replay page, then save each missing year as it is added."""
    data = save(path, read_library(quiet=True))
    wanted = [str(y) for y in range(since, date.today().year + 1)]
    missing = [y for y in wanted if y not in data]
    print("Already saved: " + (", ".join(sorted(data)) or "none"))
    if not missing:
        print("No years are missing.")
        return
    print("Missing:       " + ", ".join(missing))
    print(f"""
Opening {REPLAY_URL}
  1. Sign in with the Apple Account you use for Apple Music.
  2. Find the Replay playlists for past years (usually near the bottom).
  3. Open each missing one and click Add.

Leave this running. Each year is saved here as it reaches your library.
Years before you subscribed won't exist. Press Ctrl-C when you're done.
""")
    subprocess.run(["open", REPLAY_URL])
    counts = {}
    try:
        while missing:
            time.sleep(wait)
            found = read_library(quiet=True)
            for y in list(missing):
                n = len(found.get(y, []))
                # Songs can arrive in batches: save once the count holds steady.
                if n and counts.get(y) == n:
                    save(path, {y: found[y]})
                    missing.remove(y)
                    print(f"  Saved {y} ({n} songs). "
                          + (f"Still missing: {', '.join(missing)}" if missing
                             else "That's all of them."))
                counts[y] = n
    except KeyboardInterrupt:
        print()
    data = save(path, read_library(quiet=True))
    print(f"Saved in {path}: " + ", ".join(sorted(data)))
    print(f"Next: python3 {PROG} report")


def to_csv(data, path):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["year", "rank", "title", "artist", "album", "genre", "released", "seconds"])
        for y in sorted(data):
            for i, t in enumerate(data[y], 1):
                w.writerow([y, i, t["title"], t["artist"], t["album"], t.get("genre", ""),
                            t.get("released") or "", t.get("seconds") or ""])
    print(f"Saved {path}")


# ---------------------------------------------------------------- analysis helpers

def longest_run(years):
    """Longest run of consecutive calendar years, as (length, start, end)."""
    best = (0, 0, 0)
    start = prev = None
    for y in sorted(years):
        if prev is None or y != prev + 1:
            start = y
        prev = y
        if y - start + 1 >= best[0]:  # ties go to the most recent run
            best = (y - start + 1, start, y)
    return best


def build(data):
    """One entry per song: its rank in each year, best rank, points and longest streak."""
    songs = {}
    for y in sorted(data, key=int):
        for rank, t in enumerate(data[y][:TOP], 1):
            s = songs.setdefault(song_key(t), {"ranks": {}})
            s["title"], s["artist"] = t["title"], t["artist"]
            s["ranks"].setdefault(int(y), rank)
    for s in songs.values():
        s["best"] = min(s["ranks"].values())
        s["points"] = sum(TOP + 1 - r for r in s["ranks"].values())
        s["run"] = longest_run(s["ranks"])
    return list(songs.values())


def all_time_ranks(every):
    """{song key: position} in the All Time playlist."""
    rank = {}
    for i, t in enumerate(every, 1):
        rank.setdefault(song_key(t), i)
    return rank


def artist_names(data):
    """Map each credit to a main artist: "A & B" counts as A if A also appears alone."""
    credits = {t["artist"] for tracks in data.values() for t in tracks}
    alone = {norm(c): c for c in sorted(credits)}
    out = {}
    for c in credits:
        first = CREDIT_SPLIT.split(c, maxsplit=1)[0]
        out[c] = alone.get(norm(first), alone[norm(c)])
    return out


def main_artists(tracks, names):
    """A playlist's top songs, each credited to its main artist."""
    return [dict(t, artist=names[t["artist"]]) for t in tracks[:TOP]]


def mix(tracks, field):
    """Share of a year's listening per value; higher-ranked songs weigh more."""
    totals = defaultdict(float)
    for rank, t in enumerate(tracks[:TOP], 1):
        if t.get(field):
            totals[t[field]] += TOP + 1 - rank
    whole = sum(totals.values())
    return {k: v / whole for k, v in totals.items()} if whole else {}


def overlap(a, b):
    """0 = nothing in common, 1 = identical mix."""
    return sum(min(v, b.get(k, 0)) for k, v in a.items())


def shift(a, b):
    """How much each value's share changed from mix a to mix b."""
    return {k: b.get(k, 0) - a.get(k, 0) for k in {**a, **b}}


def top_keys(d, n):
    return sorted(d, key=lambda k: (-d[k], k))[:n]


def bottom_keys(d, n):
    return sorted(d, key=lambda k: (d[k], k))[:n]


def mean(xs):
    return sum(xs) / len(xs)


def median(xs):
    xs = sorted(xs)
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


# ---------------------------------------------------------------- reports

def report(data, n):
    """Song and artist highlights across all saved yearly Replays."""
    songs = build(data)
    years = sorted(map(int, data))
    latest = years[-1]
    print(f"{len(years)} Replays ({years[0]}-{latest}), {len(songs)} different songs")
    gaps = [y for y in range(years[0], latest) if y not in years]
    if gaps:
        print("Missing years (these break streaks): " + ", ".join(map(str, gaps)))

    section("Your #1 each year", [f"{y}: {label(data[str(y)][0])}" for y in years])

    top = sorted(songs, key=lambda s: (-s["points"], s["best"]))
    section(f"Highest rated across all years (#1 = {TOP} points, #{TOP} = 1)", [
        f"{s['points']:>4}  {label(s)}  [{history(s)}]" for s in top[:n]])

    runs = sorted((s for s in songs if s["run"][0] > 1),
                  key=lambda s: (-s["run"][0], -s["points"]))
    section("Most years in a row", [
        f"{label(s)} was in your top {TOP} for {s['run'][0]} years in a row "
        f"({s['run'][1]}-{s['run'][2]})" + (", still going" if s["run"][2] == latest else "")
        for s in runs[:n]])

    back = []
    for s in songs:
        ys = sorted(s["ranks"])
        for a, b in zip(ys, ys[1:]):
            # Only count years we have a playlist for as years away.
            away = sum(a < y < b for y in years)
            if away:
                back.append((away, a, b, s))
    back.sort(key=lambda x: (-x[0], -x[3]["points"]))
    section("Comebacks", [
        f"{label(s)}: back in {b} after {plural(away, 'year')} away (last in {a})"
        for away, a, b, s in back[:n]])

    if len(years) > 1 and years[-2] == latest - 1:
        prev = latest - 1
        both = [s for s in songs if prev in s["ranks"] and latest in s["ranks"]]
        both.sort(key=lambda s: s["ranks"][latest] - s["ranks"][prev])
        section(f"Biggest climbers, {prev} to {latest}", [
            f"{label(s)}: #{s['ranks'][prev]} to #{s['ranks'][latest]}"
            for s in both[:n] if s["ranks"][latest] < s["ranks"][prev]])

    names = artist_names(data)
    artists = defaultdict(lambda: [0, 0, set()])
    for s in songs:
        a = artists[names[s["artist"]]]
        a[0] += s["points"]
        a[1] += 1
        a[2] |= set(s["ranks"])
    section("Top artists (total points of their songs)", [
        f"{p:>5}  {a}  ({c} songs, {len(ys)} of {len(years)} years)"
        for a, (p, c, ys) in sorted(artists.items(), key=lambda x: -x[1][0])[:n]])

    print("\n\n===== HOW YOUR TASTE CHANGED =====")
    taste(data, n)


def taste(data, n):
    """How taste changed: eras, turning points, genres, discovery, nostalgia."""
    names = artist_names(data)
    years = sorted(map(int, data))
    latest = years[-1]
    tracks = {y: main_artists(data[str(y)], names) for y in years}
    art = {y: mix(tracks[y], "artist") for y in years}
    gen = {y: mix(tracks[y], "genre") for y in years}
    songs = build(data)
    pairs = list(zip(years, years[1:]))

    def alike(a, b):
        parts = [overlap(art[a], art[b])]
        if gen[a] and gen[b]:
            parts.append(overlap(gen[a], gen[b]))
        return mean(parts)

    if len(years) > 1:
        rows = []
        for a, b in pairs:
            row = f"{a} to {b}: {pct(overlap(art[a], art[b]))} of artists in common"
            if gen[a] and gen[b]:
                row += f", {pct(overlap(gen[a], gen[b]))} of genres"
            rows.append(row)
        section("How much your taste carried over (lower = bigger change)", rows)

    if len(years) > 2:
        a, b = min(pairs, key=lambda p: alike(*p))
        up = shift(art[a], art[b])
        came = [k for k in top_keys(up, 4) if up[k] > 0]
        went = [k for k in bottom_keys(up, 4) if up[k] < 0]
        rows = [f"Your taste changed most between {a} and {b}.",
                "Moved in:  " + (", ".join(came) or "nobody"),
                "Moved out: " + (", ".join(went) or "nobody")]
        if gen[a] and gen[b]:
            gup = shift(gen[a], gen[b])
            hi, lo = max(gup, key=gup.get), min(gup, key=gup.get)
            if gup[hi] > 0 > gup[lo]:
                rows.append(f"Genres:    {hi} {pct(gen[a].get(hi, 0))} to {pct(gen[b].get(hi, 0))}, "
                            f"{lo} {pct(gen[a].get(lo, 0))} to {pct(gen[b].get(lo, 0))}")
        section("The turning point", rows)

        # A new era starts wherever a year is clearly less like the last than usual.
        scores = [alike(*p) for p in pairs]
        avg = mean(scores)
        cut = avg - 0.5 * mean([(x - avg) ** 2 for x in scores]) ** 0.5
        eras = [[years[0]]]
        for (_, y), x in zip(pairs, scores):
            if x < cut:
                eras.append([y])
            else:
                eras[-1].append(y)
        rows = []
        for e in eras:
            a_sum, g_sum = defaultdict(float), defaultdict(float)
            for y in e:
                for k, v in art[y].items():
                    a_sum[k] += v
                for k, v in gen[y].items():
                    g_sum[k] += v
            span = str(e[0]) if len(e) == 1 else f"{e[0]}-{e[-1]}"
            genre = f"{top_keys(g_sum, 1)[0]} era: " if g_sum else ""
            rows.append(f"{span:<9}  {genre}{', '.join(top_keys(a_sum, 3))}")
        section("Your eras", rows)

        twin = max(years[:-1], key=lambda y: alike(y, latest))
        section("Déjà vu", [f"{latest} sounds most like {twin} ({pct(alike(twin, latest))} alike)."])

    if any(gen.values()):
        section("Genre mix by year", [
            f"{y}: " + ", ".join(f"{g} {pct(gen[y][g])}" for g in top_keys(gen[y], 4))
            for y in years if gen[y]])
        gy = [y for y in years if gen[y]]
        if len(gy) >= 4:
            h = len(gy) // 2
            early, late = gy[:h], gy[-h:]

            def share(g, ys):
                return mean([gen[y].get(g, 0) for y in ys])

            def move(g):
                return f"{g} {pct(share(g, early))} to {pct(share(g, late))}"

            d = {g: share(g, late) - share(g, early) for g in {g for y in gy for g in gen[y]}}
            up = [g for g in top_keys(d, 3) if d[g] >= .01]
            down = [g for g in bottom_keys(d, 3) if d[g] <= -.01]
            section(f"Slow drift, {early[0]}-{early[-1]} vs {late[0]}-{late[-1]}", [
                "Growing: " + (", ".join(map(move, up)) or "nothing"),
                "Fading:  " + (", ".join(map(move, down)) or "nothing")])

    if len(years) > 1:
        seen, rows, fresh = set(art[years[0]]), [], {}
        for y in years[1:]:
            new = {k: v for k, v in art[y].items() if k not in seen}
            fresh[y] = sum(new.values())
            seen |= set(art[y])
            rows.append(f"{y}: {pct(fresh[y])} from {plural(len(new), 'new artist')}"
                        + (f" (biggest: {top_keys(new, 1)[0]})" if new else ""))
        if len(fresh) > 1:
            hi, lo = max(fresh, key=fresh.get), min(fresh, key=fresh.get)
            if fresh[hi] > fresh[lo]:
                rows.append(f"Most adventurous: {hi}. Most comfortable: {lo}.")
        section("Discovery (share of listening from artists new to your Replays)", rows)

    rows = []
    for y in years:
        k = top_keys(art[y], 1)[0]
        count = sum(t["artist"] == k for t in tracks[y])
        rows.append((art[y][k], f"{y}: {k}, {plural(count, 'song')}, {pct(art[y][k])} of the year"))
    section("Your artist of each year", [r for _, r in rows]
            + (["Biggest obsession: " + max(rows)[1]] if len(rows) > 1 else []))

    albums = defaultdict(int)
    for y in years:
        for t in tracks[y]:
            if t["album"]:
                albums[y, t["album"], t["artist"]] += 1
    big = sorted((k for k in albums if albums[k] >= 3), key=lambda k: (-albums[k], k))
    section("Albums you wore out", [
        f"{al} - {ar}: {albums[y, al, ar]} songs in {y}" for y, al, ar in big[:n]])

    if len(years) > 2:
        loyal = [k for k in art[latest] if all(k in art[y] for y in years)]
        loyal.sort(key=lambda k: -sum(art[y][k] for y in years))
        section("Ride or die (artists in every Replay)", loyal[:n])
        gone = []
        for k in {k for y in years for k in art[y]}:
            peak = max(years, key=lambda y: art[y].get(k, 0))
            last = max(y for y in years if k in art[y])
            if last < latest and k in top_keys(art[peak], 5):
                gone.append((art[peak][k], f"{k}: top 5 in {peak}, last seen in {last}"))
        section("Artists you left behind", [r for _, r in sorted(gone, reverse=True)[:n]])

    flings = sorted((s for s in songs if len(s["ranks"]) == 1 and s["best"] <= 10
                     and latest not in s["ranks"]), key=lambda s: (s["best"], min(s["ranks"])))
    section("Flings (top 10 once, never charted again)", [
        f"{label(s)}: #{s['best']} in {min(s['ranks'])}" for s in flings[:n]])

    slow = []
    for s in songs:
        r = [s["ranks"][y] for y in sorted(s["ranks"])]
        if len(r) >= 3 and all(x > y for x, y in zip(r, r[1:])):
            slow.append((r[0] - r[-1], s))
    slow.sort(key=lambda x: -x[0])
    section("Slow burners (climbed every time they charted, 3+ years)", [
        f"{label(s)}  [{history(s)}]" for _, s in slow[:n]])

    near = sorted((s for s in songs if s["best"] > 1 and len(s["ranks"]) > 1),
                  key=lambda s: -s["points"])
    section("Always the bridesmaid (strongest songs never at #1)", [
        f"{label(s)}: best #{s['best']}, {len(s['ranks'])} years" for s in near[:5]])

    dated = {y: [t for t in tracks[y] if 1900 <= t.get("released", 0) <= y] for y in years}
    if any(dated.values()):
        section("Old soul or trend chaser? (release dates)", [
            f"{y}: typical song from {int(median([t['released'] for t in dated[y]]))}, "
            f"{pct(mean([y - t['released'] <= 1 for t in dated[y]]))} brand new, "
            f"{pct(mean([y - t['released'] >= 10 for t in dated[y]]))} 10+ years old"
            for y in years if dated[y]])
        decades = defaultdict(int)
        for y in years:
            for t in dated[y]:
                decades[t["released"] // 10 * 10] += 1
        total = sum(decades.values())
        section("Your decades", [f"{d}s: {pct(c / total)}" for d, c in sorted(decades.items())])
        first_seen = {}
        for y in years:
            for t in dated[y]:
                first_seen.setdefault(song_key(t), (y - t["released"], y, t))
        old = sorted((x for x in first_seen.values() if x[0] >= 10), key=lambda x: (-x[0], x[1]))
        section("Late to the party (oldest songs when they first charted)", [
            f"{label(t)}: from {t['released']}, charted in {y}" for _, y, t in old[:5]])

    timed = {y: [t["seconds"] for t in tracks[y] if t.get("seconds")] for y in years}
    if any(timed.values()):
        rows = []
        for y in years:
            if timed[y]:
                m = round(median(timed[y]))
                rows.append(f"{y}: {m // 60}:{m % 60:02d}")
        section("Attention span (typical song length)", rows)

    bare = [str(y) for y in years if not gen[y]]
    if bare:
        print("\nNo genre or release details for: " + ", ".join(bare)
              + ". Add those playlists back to your library and run export to fill them in.")


def all_time(data, every, n):
    """Compare Apple's All Time playlist with the yearly Replays."""
    songs = {song_key(s): s for s in build(data)}
    years = sorted(map(int, data))
    latest = years[-1]
    names = artist_names({**data, ALL_TIME: every})
    rank = all_time_ranks(every)
    tracks = {song_key(t): t for t in reversed(every)}

    print("\n\n===== YOUR ALL TIME PLAYLIST =====")
    section("All-time favorites, with their yearly ranks", [
        f"#{rank[k]:<3} {label(tracks[k])}  "
        f"[{history(songs[k]) if k in songs else 'never in a saved yearly Replay'}]"
        for k in list(rank)[:n]])

    quiet = [k for k in rank if k not in songs]
    section("Quiet favorites (all-time songs in none of your saved yearly Replays)",
            [f"#{rank[k]:<3} {label(tracks[k])}" for k in quiet[:n]]
            + ([f"{len(quiet)} of {len(rank)} in total"] if quiet else []))

    burned = sorted((s for k, s in songs.items() if k not in rank and s["best"] <= 10
                     and min(s["ranks"]) < latest), key=lambda s: (s["best"], -s["points"]))
    section("Burned out (yearly top 10, but not an all-time favorite)", [
        f"{label(s)}  [{history(s)}]" for s in burned[:n]])

    fast = sorted((k for k in rank if k in songs and set(songs[k]["ranks"]) == {latest}),
                  key=rank.get)
    section(f"Instant classics (first charted in {latest}, already all-time)", [
        f"#{rank[k]:<3} {label(tracks[k])} (#{songs[k]['best']} in {latest})" for k in fast[:n]])

    kept = {}
    for y in years:
        keys = {song_key(t) for t in data[str(y)][:TOP]}
        kept[y] = len(keys & rank.keys()) / len(keys)
    best, worst = max(kept, key=kept.get), min(kept, key=kept.get)
    section("Staying power (share of each year's songs that became all-time favorites)",
            [f"{y}: {pct(v)}" for y, v in kept.items()]
            + ([f"Most lasting: {best}. Most forgotten: {worst}."] if kept[best] > kept[worst] else []))

    art = mix(main_artists(every, names), "artist")
    gen = mix(main_artists(every, names), "genre")
    yearly = {y: main_artists(data[str(y)], names) for y in years}

    def alike(y):
        parts = [overlap(art, mix(yearly[y], "artist"))]
        g = mix(yearly[y], "genre")
        if gen and g:
            parts.append(overlap(gen, g))
        return mean(parts)

    if len(years) > 1:
        scores = {y: alike(y) for y in years}
        hi, lo = max(scores, key=scores.get), min(scores, key=scores.get)
        section("The most 'you' year", [
            f"{hi} was the closest to your all-time taste ({pct(scores[hi])} alike).",
            f"{lo} was the furthest from it ({pct(scores[lo])} alike)."])

    now = mix(yearly[latest], "artist")
    section(f"All-time artists, and where they stand in {latest}", [
        f"{a}: {pct(art[a])} all-time, "
        + (f"{pct(now[a])} in {latest}" if a in now else f"gone in {latest}")
        for a in top_keys(art, n)])
    now = mix(yearly[latest], "genre")
    if gen and now:
        section(f"All-time genres vs {latest}", [
            f"{g}: {pct(gen.get(g, 0))} all-time, {pct(now.get(g, 0))} in {latest}"
            for g in top_keys({g: max(gen.get(g, 0), now.get(g, 0)) for g in {*gen, *now}}, 5)])


def find(data, field, text, every=()):
    """Print every song whose title or artist contains text, with its yearly ranks."""
    rank = all_time_ranks(every)
    songs = build(data)
    charted = {song_key(s) for s in songs}
    hits = [s for s in songs if norm(text) in norm(s[field])]
    extra = {song_key(t): t for t in reversed(every)
             if song_key(t) not in charted and norm(text) in norm(t[field])}
    if not hits and not extra:
        print(f"No match for {text!r}.")
    for s in sorted(hits, key=lambda s: -s["points"]):
        k = song_key(s)
        print(f"{label(s)}\n   {history(s)}\n   best #{s['best']}, "
              f"longest streak {plural(s['run'][0], 'year')}, {s['points']} points"
              + (f", #{rank[k]} all-time" if k in rank else ""))
    for k in sorted(extra, key=rank.get):
        print(f"{label(extra[k])}\n   #{rank[k]} all-time, not in a saved yearly Replay")


# ---------------------------------------------------------------- command line

def main():
    p = argparse.ArgumentParser(prog=PROG, description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["export", "gather", "report", "song", "artist", "csv"])
    p.add_argument("text", nargs="?", help="search text for song or artist")
    p.add_argument("-n", type=int, default=10, help="rows per section (default 10)")
    p.add_argument("--data", type=Path, default=Path("replays.json"),
                   help="where your Replays are saved (default replays.json)")
    p.add_argument("--since", type=int, default=2015,
                   help="first year gather looks for (default 2015, Apple Music's launch)")
    a = p.parse_args()
    if a.command in ("song", "artist") and not a.text:
        p.error(f"{a.command} needs search text")

    if a.command == "gather":
        gather(a.data, a.since)
        return
    if a.command == "export" or not a.data.exists():
        export(a.data)
        if a.command == "export":
            return
    elif a.command == "report" and sys.platform == "darwin":
        print("Refreshing from Music...")
        export(a.data)
        print()

    data = load(a.data)
    if a.command == "csv":
        to_csv(data, a.data.with_suffix(".csv"))
        return
    every = data.pop(ALL_TIME, [])
    if a.command in ("song", "artist"):
        find(data, "title" if a.command == "song" else "artist", a.text, every)
    elif not data:
        sys.exit(f"Only the All Time playlist was found. Add yearly ones with: "
                 f"python3 {PROG} gather")
    else:
        report(data, a.n)
        if every:
            all_time(data, every, a.n)
        else:
            print("\nNo All Time playlist found. Add it to your library to include it.")


if __name__ == "__main__":
    main()
