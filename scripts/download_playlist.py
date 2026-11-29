"""Download the IPTV M3U playlist.

The playlist URL contains the provider login, so it is NOT stored in this
public repo: it is read from the PLAYLIST_URL environment variable (a GitHub
Actions secret in CI).

Usage:
    PLAYLIST_URL=... python download_playlist.py [--out PATH]
"""
import argparse
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URL = os.environ.get("PLAYLIST_URL", "")
HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parent / "work" / "playlist_raw.m3u"


def download(url: str, out: Path, retries: int = 4, timeout: int = 120) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            print(f"[download] attempt {attempt}/{retries}")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            text = data.decode("utf-8", errors="replace").lstrip("﻿")
            if not text.lstrip().startswith("#EXTM3U"):
                raise ValueError(f"response is not an M3U playlist (starts with {text[:60]!r})")
            out.write_text(text, encoding="utf-8", newline="\n")
            entries = text.count("#EXTINF")
            print(f"[download] saved {len(data):,} bytes, {entries:,} entries -> {out}")
            return out
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
            last_err = e
            print(f"[download] failed: {e}")
            if attempt < retries:
                time.sleep(5 * attempt)
    raise SystemExit(f"[download] giving up after {retries} attempts: {last_err}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    if not args.url:
        raise SystemExit("[download] PLAYLIST_URL is not set")
    download(args.url, args.out)


if __name__ == "__main__":
    sys.exit(main())
