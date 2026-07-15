"""Download and convert the public-domain oral-history transcripts to plain .txt.

Provenance and licenses are recorded in docs/TRANSCRIPTS.md. The text lands in
data/transcripts/ (gitignored — data at rest, never committed). Downloading
public data is a one-time inbound fetch; no transcript text is ever sent
anywhere (ABSOLUTE RULE).

Usage: .venv/bin/python scripts/prepare_transcripts.py
"""
from __future__ import annotations

import html
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "transcripts")
USER_AGENT = "Mozilla/5.0 (local research; one-time public-domain download)"
END_MARKER = "END OF INTERVIEW"
# A transcript line like "Vasquez:", "INTERVIEWER:", "Mrs. Luff:".
SPEAKER_LINE_RE = re.compile(r"^[A-Z][A-Za-z .\"'()-]{1,40}:\s", re.M)

NPS_DOCS = [
    ("nps_vasquez", "https://www.nps.gov/articles/000/oral-history-interview-with-dennis-vasquez.htm"),
    ("nps_daniel", "https://www.nps.gov/articles/000/clifton-truman-daniel-oral-history-interview.htm"),
    ("nps_luff", "https://www.nps.gov/articles/000/mary-sue-luff-oral-history-interview.htm"),
    ("nps_hanna", "https://www.nps.gov/articles/000/harry-hanna.htm"),
]
LOC_DOC = ("loc_wpalh002162", "https://www.loc.gov/item/wpalh002162/?fo=json")


def _get(url: str, retries: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))  # transient CDN error (e.g. 525); back off
        except (http.client.HTTPException, OSError):
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))  # dropped/incomplete read; back off
    raise RuntimeError("unreachable")


def _html_to_text(page: str) -> str:
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<br\s*/?>", "\n", page, flags=re.I)
    page = re.sub(r"</(p|div|h[1-6]|li)>", "\n", page, flags=re.I)
    page = re.sub(r"<[^>]+>", "", page)
    page = html.unescape(page)
    page = re.sub(r"[ \t]+", " ", page)
    return re.sub(r"\n\s*\n+", "\n\n", page)


def _slice_interview(text: str, name: str) -> str:
    """Keep the interview body: first speaker-labeled line -> END OF INTERVIEW."""
    end = text.find(END_MARKER)
    if end < 0:
        raise ValueError(f"{name}: end marker {END_MARKER!r} not found")
    start_match = SPEAKER_LINE_RE.search(text[:end])
    if start_match is None:
        raise ValueError(f"{name}: no speaker-labeled line found before end marker")
    return text[start_match.start() : end + len(END_MARKER)].strip() + "\n"


def _prepare_nps(name: str, url: str) -> str:
    return _slice_interview(_html_to_text(_get(url).decode("utf-8")), name)


def _prepare_loc(name: str, item_json_url: str) -> str:
    item = json.loads(_get(item_json_url))
    altos = [
        f["url"]
        for page in item["resources"][0]["files"]
        for f in page
        if f.get("mimetype") == "application/xml" and "alto" in f.get("url", "")
    ]
    if not altos:
        raise ValueError(f"{name}: no ALTO files in item")
    pages = []
    for i, alto_url in enumerate(altos):
        xml = _get(alto_url).decode("utf-8")
        lines = []
        for textline in re.findall(r"<TextLine[^>]*>(.*?)</TextLine>", xml, flags=re.S):
            words = re.findall(r'<String[^>]*?CONTENT="([^"]*)"', textline)
            if words:
                lines.append(html.unescape(" ".join(words)))
        pages.append("\n".join(lines))
        print(f"  {name}: page {i + 1}/{len(altos)}", end="\r", flush=True)
    print()
    return "\n\n".join(pages).strip() + "\n"


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, url in NPS_DOCS:
        out = os.path.join(OUT_DIR, f"{name}.txt")
        text = _prepare_nps(name, url)
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{name}: {len(text)} chars -> {out}")

    name, url = LOC_DOC
    out = os.path.join(OUT_DIR, f"{name}.txt")
    text = _prepare_loc(name, url)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{name}: {len(text)} chars -> {out}  (OCR text — see TRANSCRIPTS.md caveat)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
