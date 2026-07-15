# TRANSCRIPTS — Real oral-history corpus for the DECISION GATE measurement

Real interview transcripts the author did not write, used to measure the
false-positive (dismissal) rate on interview-domain text. Downloaded once
(data at rest) on **2026-07-14** via `scripts/prepare_transcripts.py`; the
plain-text files live in `data/transcripts/` (gitignored, never committed —
ABSOLUTE RULE). No gold labels — the measurement is the reviewer's own
KEEP/DISMISS verdicts, recorded by the instrument.

## Conversion method (fixed, reproducible)

- **NPS article pages**: HTML fetched from the URLs below; `<br>`/block ends →
  newlines, tags stripped, entities unescaped; the text is sliced from the
  first speaker-labeled line (regex `^[A-Z][A-Za-z .\"'()-]{1,40}:\s`) through
  the literal `END OF INTERVIEW` marker. Archival front-matter that falls
  inside that slice (e.g. a "Persons mentioned:" index) is part of the official
  transcript document and is deliberately kept.
- **LOC item**: per-page ALTO OCR XML from tile.loc.gov, word CONTENT joined
  per TextLine, pages separated by blank lines.

## Corpus

| File | Interview | Source URL | License / rights basis |
|------|-----------|------------|------------------------|
| `nps_vasquez.txt` | Dennis Vasquez (Brown v. Board of Education NHS oral history) | https://www.nps.gov/articles/000/oral-history-interview-with-dennis-vasquez.htm | NPS work, public domain (see below) |
| `nps_daniel.txt` | Clifton Truman Daniel (Harry S Truman NHS oral history) | https://www.nps.gov/articles/000/clifton-truman-daniel-oral-history-interview.htm | NPS work, public domain (see below) |
| `nps_luff.txt` | Mary Sue Luff (Harry S Truman NHS oral history, HSTR #1991-3) | https://www.nps.gov/articles/000/mary-sue-luff-oral-history-interview.htm | NPS work, public domain (see below) |
| `nps_hanna.txt` | Harry Hanna (Gateway NRA / Sandy Hook oral history) | https://www.nps.gov/articles/000/harry-hanna.htm | NPS work, public domain (see below) |
| `loc_wpalh002162.txt` | "I Wouldn't Exchange" — South Carolina Writers' Project life history, dated Jan 31 1939 (WPA Federal Writers' Project) | https://www.loc.gov/item/wpalh002162/ | LOC rights statement, public domain (see below) |

## License verification (verbatim, checked 2026-07-14)

**NPS** (https://www.nps.gov/aboutus/disclaimer.htm): *"Material created by
the National Park Service and presented on this website, unless otherwise
indicated, is generally considered in the public domain."* The four interviews
above are NPS-conducted oral histories published on nps.gov article pages with
no third-party rights indication on the page. The disclaimer cautions that
some content carries third-party rights; none is indicated for these pages.

**Library of Congress**, American Life Histories / Federal Writers' Project
(rights statement embedded in the item record for wpalh002162): *"The Library
of Congress is not aware of any copyright in the documents in this collection.
As far as is known, the documents were written by U.S. Government
employees…"* — U.S. Government works are not eligible for U.S. copyright.

## Caveats (read before interpreting FP numbers)

- **`loc_wpalh002162.txt` is OCR text**, not a born-digital transcript.
  Typewriter OCR artifacts (e.g. "7.1XCEANGE" for "EXCHANGE") can trip the
  shape-based ID regexes and inflate the FP count. Treat its dismissal rate
  as an upper bound and prefer the four born-digital NPS transcripts for the
  headline number; report both.
- The WPA life history is writer-transcribed 1939 field work (narrative and
  quoted speech), not a modern Q&A transcript — closer to the target domain
  than business PII corpora, but not identical to a contemporary oral history.
- All four NPS transcripts are professionally edited Q&A transcripts with
  speaker labels; this matches the product's target document type.
