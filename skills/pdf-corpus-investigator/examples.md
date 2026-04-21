# Worked example — multi-pass discovery in action

A real scenario this skill was designed for. Names changed; the shape is
accurate.

## The corpus

A single 408-page scanned PDF delivered as a document production. 202 MB,
no text layer. The user wants to know *what's in it* before sitting down
to read it cover to cover.

## Pass 1 — bootstrap and index

```bash
bootstrap.sh ~/projects/dump-2026-04-21 path/to/production.pdf
rasterize.sh ~/projects/dump-2026-04-21
ocr.sh       ~/projects/dump-2026-04-21
python3 build_index.py ~/projects/dump-2026-04-21
```

Time: about 12 minutes end-to-end on a laptop. Output:

```
indexed 408 pages, 143 blocks, 37 pattern hits
type distribution: {'document-text': 261, 'image-or-blank': 40,
                    'email': 64, 'image-heavy': 23, 'legal-filing': 10,
                    'text-message-screenshot': 4, 'financial-statement': 5,
                    'calendar-screenshot': 1}
```

`index/documents.md` groups those 408 pages into 143 consecutive-same-type
blocks. Useful as a rough skeleton; misleading as a conclusion.

## Pass 2 — structural markers (this is where the value is)

Reading the first few blocks of `documents.md`, two things stood out:

- Several early pages had OCR text starting with "Exhibit [letter]." —
  suggesting the author had lettered their exhibits.
- The block map had stretches like `legal-filing → image-or-blank →
  image-heavy → legal-filing` that looked like exhibit-title-page patterns.

So run the exhibit-marker grep:

```bash
find_pattern.sh ~/projects/dump-2026-04-21 '^\s*Exhibit\s+[A-Z]\b' 0
```

First-pass hit count: 12 exhibits, lettered A–U with gaps. Several titles
were truncated mid-line (OCR hit the first line of the title but the second
line wrapped onto the next OCR line and wasn't matched by the exhibit regex).

The user was initially satisfied. But there was a gap: exhibits **C, D, E,
G, J, L, N, O, Q, S** had no matches. Some of those might genuinely not exist
— but that's an odd sequence to skip.

### Closing the gap

A more forgiving grep caught the rest:

```bash
find_pattern.sh ~/projects/dump-2026-04-21 '(?i)exhibit\s+[a-z]{1,2}\b' 0
```

That found all missing letters *and* surfaced sub-exhibits (`F.a`, `F.b`,
`G.a`, `G.b`, `H.a`, `H.b`, `O.a`, `O.b`, `S.a`, `S.b`) that the stricter
regex had skipped.

It also found one exhibit — **V** — that wasn't even on the user's radar.
V turned out to be the most time-sensitive content in the production
(it referenced a medical emergency four days before the production
delivery date). Had the workflow stopped at pass 1, that would have been
missed.

### Why pass 1 missed V

V was on page 55. Page 55's first line was `Exhibit V. Father not
meaningfully participating in Josie's emergency on April 4-5, 2026`.
That line was captured cleanly by OCR and *was* in `text/p-055.txt`.

What went wrong is subtler: the *classifier* put page 55 in a large
`email` block because the page's dominant content was a block of email
headers (the exhibit continues with email evidence). The block-level view
in `documents.md` reported "pages 55–58 — email, from Mari Bae" and the
user's eye slid over it as "more of the same" without looking at the
page-55-specific first line.

The lesson: **pattern grep operates per-page; block summaries operate
per-run. They find different things, and you need both.**

## Pass 3 — reconcile and persist

Once the full exhibit map was known, two things got written:

1. A hand-curated `index/exhibits.md` with every letter, its page,
   and supporting page ranges for the evidence that followed it.
2. An addition to `PATTERN_DETECTORS` in `build_index.py`:

   ```python
   "exhibit": re.compile(r"^\s*Exhibit\s+([A-Z])(?:\.([a-z]))?\.\s*(.+?)\s*$", re.M),
   ```

   Now every rebuild of the index auto-populates `patterns.jsonl`
   with the exhibit list. The manual work from pass 2 is captured
   and doesn't need to be redone.

## Pass 4 — standalone summary

With the exhibit map verified, `SUMMARY.md` got the real deliverable:
a companion doc to the original PDF that someone can read with only the
production in hand. No dependency on the workspace:

- Composition table (page ranges → contents).
- Per-exhibit list with verified titles and supporting page ranges.
- Key people, identifiers, and notable dates extracted from the corpus.
- Caveats naming specifically which kinds of content OCR struggled with.

## Takeaways

- **Budget for pass 2.** The heuristic classifier gets 85% of the way;
  the pattern grep does the last 15%. Don't skip it.
- **Pattern markers reveal hidden structure.** The author of the production
  *already* organized their evidence. Your job is to recover their
  organization, not impose your own.
- **Iterate cheaply.** The total rerun cost for passes 2–4 is seconds,
  because OCR and rasterization are cached. Edit regex, rerun index,
  grep again. Find the gap, look at the image, close the gap.
- **Persist what you learn.** Add new detectors to `PATTERN_DETECTORS`
  so the next production from the same source comes pre-indexed.
