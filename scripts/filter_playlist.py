"""Clean an M3U playlist: drop movies/series (VOD) and adult (XXX) channels.

Usage:
    python filter_playlist.py [--in PATH] [--out PATH]

What gets removed
-----------------
Movies / series (VOD):
  * stream URL ends in a video-file extension (.mkv, .mp4, .avi, ...)
  * or URL path contains /movie/ or /series/ (Xtream-Codes style)
  * or the entry's group-title looks like a VOD category (Movies, Filma, Series, VOD...)

Adult channels — any of:
  * group-title matches an adult pattern (XXX, Adult, 18+, For Adults...)
  * channel name matches a known adult keyword/brand (Brazzers, Hustler, Dorcel,
    Private TV, Playboy, Babestation, "XXX", "18+", porn/erotic...)
  * URL path contains /adult/ or /xxx/

Live channels with no group-title get one from the provider's
"===== Section =====" separator entries (first section = "Albania");
the separator entries themselves are dropped.
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_IN = HERE.parent / "work" / "playlist_raw.m3u"
DEFAULT_OUT = HERE.parent / "kanale.m3u"
DEFAULT_FIRST_GROUP = "Albania"

VOD_EXT_RE = re.compile(r"\.(mkv|mp4|avi|mov|wmv|flv|m4v|mpg|mpeg|webm|divx|3gp)(\?.*)?$", re.I)
VOD_PATH_RE = re.compile(r"/(movie|movies|series|vod)/", re.I)
VOD_GROUP_RE = re.compile(r"\b(movies?|filma?|filme|series|seriale|serien|vod|kino|cinema on demand)\b", re.I)

# Adult detection. Word boundaries keep "Sex and the City" style false positives
# out of channel names while still catching real adult channels.
ADULT_GROUP_RE = re.compile(r"(xxx|\badult|\b18\s*\+|\+\s*18\b|for adults|erotic|erotik|porn|\bsexy?\b)", re.I)
ADULT_NAME_RE = re.compile(
    r"("
    r"xxx|\b18\s*\+|\+\s*18\b|\bporn|\bp0rn|\berotic|\berotik|\berotica|\bsexy?\b|\bsex\s?tv|\bnsfw\b|"
    r"\bhustler|\bplayboy|\bbrazzers|\bdorcel|\bpenthouse|\bredlight|\bred\s+light\b|\bvivid\b|"
    r"\bprivate\s+(tv|spice|gold|hd)\b|\bspice\s?(tv|live|hd)?\b|\bbabestation|\bbabes?\s?tv|"
    r"\bbangbros|\breality\s+kings|\bevil\s+angel|\bnaughty|\bmilf|\bmofos|\bteen\s?(tv|xxx)|"
    r"\bpassion\s+xxx|\bkino\s?xxx|\bextasy|\bexxxotica|\bfrench\s?lover|\bo-?la-?la\b|\bdusk!?\s*tv|"
    r"\bhot\s?(xxx|tv\s?adult|club)|\bsatisfaction\s?(tv|club)|\bvenus\s?tv|\bleo\s?tv|\bpink'?o\b|"
    r"\bblue\s?hustler|\bxy\s?(plus|mix|max)?\s?tv|\bjasmin|\bfap\b|\bhardcore\b|\bfetish\b|\bbdsm\b"
    r")",
    re.I,
)
ADULT_NAME_ALLOW_RE = re.compile(r"adult\s?swim", re.I)
ADULT_PATH_RE = re.compile(r"/(adult|xxx|18plus)/", re.I)

SEPARATOR_RE = re.compile(r"^\s*=+\s*(.*?)\s*=+\s*$")
GROUP_RE = re.compile(r'group-title="([^"]*)"', re.I)


def split_extinf(line: str) -> tuple[str, str]:
    """Return (attributes part, display name) of an #EXTINF line."""
    # Name is after the first comma that is not inside a quoted attribute.
    in_quote = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_quote = not in_quote
        elif ch == "," and not in_quote:
            return line[:i], line[i + 1:].strip()
    return line, ""


def parse_entries(lines: list[str]):
    """Yield (extinf_line, extra_tag_lines, url) for every entry."""
    extinf, extras = None, []
    for raw in lines:
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        if line.startswith("#EXTINF"):
            extinf, extras = line, []
        elif line.startswith("#"):
            if extinf is not None:
                extras.append(line)  # e.g. #EXTVLCOPT / #EXTGRP between EXTINF and URL
        elif extinf is not None:
            yield extinf, extras, line.strip()
            extinf, extras = None, []


def is_vod(group: str, url: str) -> bool:
    return bool(VOD_EXT_RE.search(url) or VOD_PATH_RE.search(url) or (group and VOD_GROUP_RE.search(group)))


def is_adult(name: str, group: str, url: str) -> bool:
    if ADULT_NAME_ALLOW_RE.search(name):
        return False
    return bool(
        (group and ADULT_GROUP_RE.search(group))
        or ADULT_NAME_RE.search(name)
        or ADULT_PATH_RE.search(url)
    )


def clean(text: str, first_group: str = DEFAULT_FIRST_GROUP):
    lines = text.splitlines()
    out = ["#EXTM3U"]
    stats = {"total": 0, "vod": 0, "adult": 0, "separators": 0, "kept": 0}
    adult_removed: list[str] = []
    current_group = first_group

    for extinf, extras, url in parse_entries(lines):
        stats["total"] += 1
        attrs, name = split_extinf(extinf)
        m = GROUP_RE.search(attrs)
        group = m.group(1).strip() if m else ""

        if is_vod(group, url):
            stats["vod"] += 1
            continue

        sep = SEPARATOR_RE.match(name)
        if sep:
            current_group = sep.group(1) or current_group
            stats["separators"] += 1
            continue

        effective_group = group or current_group
        if is_adult(name, effective_group, url):
            stats["adult"] += 1
            adult_removed.append(name)
            continue

        if not m:
            attrs = f'{attrs} group-title="{current_group}"'
        out.append(f"{attrs},{name}")
        out.extend(extras)
        out.append(url)
        stats["kept"] += 1

    return "\n".join(out) + "\n", stats, adult_removed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inp", type=Path, default=DEFAULT_IN)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--first-group", default=DEFAULT_FIRST_GROUP,
                    help="group-title for channels before the first ===== separator")
    args = ap.parse_args()

    text = args.inp.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    result, stats, adult = clean(text, args.first_group)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result, encoding="utf-8", newline="\n")

    print(f"[filter] entries in:        {stats['total']:,}")
    print(f"[filter] movies/series out: {stats['vod']:,}")
    print(f"[filter] adult out:         {stats['adult']:,}" + (f"  ({', '.join(adult)})" if adult else ""))
    print(f"[filter] separators out:    {stats['separators']:,}")
    print(f"[filter] channels kept:     {stats['kept']:,} -> {args.out}")
    if stats["kept"] == 0:
        raise SystemExit("[filter] no channels left - refusing to continue")


if __name__ == "__main__":
    sys.exit(main())
