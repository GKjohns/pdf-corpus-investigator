# Reference — design notes and tuning

Detail that would bloat `SKILL.md` but is worth having when you're actually
working through a corpus.

## OCR tuning

Tesseract's output quality is dominated by two things: the input image's
resolution and the `--psm` (page segmentation mode) setting.

### DPI

- **150 DPI** — OK for clean printed text, ~1KB PNG/page, fast. Good first pass
  on very large corpora to build the index and decide where to invest.
- **200 DPI** — default. Usually catches everything printed. ~900KB PNG/page.
- **300 DPI** — use on pages where the 200 DPI pass came back short. Tiny UI
  text in screenshots (iMessage, Slack, portal messages), small-print footnotes,
  and receipts often need it.

### PSM modes

Tesseract's PSM determines how it segments the page before recognition.

| PSM | Use                                                                       |
| --- | ------------------------------------------------------------------------- |
| 3   | Default — automatic page segmentation with OSD. Good for mixed docs.      |
| 4   | Assume a single column of text. Clean letters, articles.                  |
| 6   | Assume a uniform block of text. **Our default** — robust across types.    |
| 7   | Treat the image as a single text line. Use on screenshot fragments.       |
| 11  | Sparse text — find as much text as possible in no particular order.       |

If a page's OCR comes back oddly chopped, try `tesseract <img> <out> --psm 3`
or `--psm 4` and diff the output.

### Non-English text

`brew install tesseract-lang` (macOS) or `apt install tesseract-ocr-<lang>`
installs additional language data. Then:

```bash
tesseract page.png out -l eng+kor     # English + Korean
```

The default OCR script uses `-l eng`. Override for a corpus with mixed
languages by editing `scripts/ocr.sh` at the invocation line.

## Classifier design

`build_index.py`'s classifier is intentionally coarse. It scores each page on
a handful of dimensions (legal-hint count, financial-hint count, email-hint
count, etc.) and picks the winning bucket. You should expect a ~10–20% error
rate, which is why the **second-pass pattern discovery is non-negotiable**.

Tweak it to the corpus you're looking at. Things worth changing:

- **Add corpus-specific hints.** If you're indexing board packets, add
  `"motion moved", "second the motion", "adjourn"` to a `GOVERNANCE_HINTS`
  list and emit a `governance-minutes` type.
- **Tighten thresholds.** The defaults are permissive. If too many pages are
  being labeled `document-text`, bump up `chars < X` thresholds.
- **Add a pattern detector.** `PATTERN_DETECTORS` is where new structural
  markers go. They're counted in `patterns.jsonl` every time the index builds.

The classifier is designed to be **copy-into-the-workspace and customize**.
Rather than editing the skill version, copy `scripts/build_index.py` into
the workspace root and edit there — you'll get corpus-specific detectors
without forking the skill itself.

## Multi-pass discovery — the core skill

Single-pass classification misses structural details because it runs on
page-local evidence. The second pass runs on the *whole corpus at once* and
answers a different question: "what repeating structure is actually in here?"

The pattern is always the same:

1. Read `index/documents.md` to orient.
2. Skim 5–10 pages across the type distribution (one or two per bucket).
3. Identify 2–3 structural markers the corpus author used
   (exhibit letters, section numbers, Bates stamps, tab numbers, document
   titles like "AFFIDAVIT OF" or "FORM 10-K", etc.).
4. Grep for each marker with `find_pattern.sh`. Look for:
   - Gaps in the sequence (you found 1,2,3,5 — where's 4?)
   - Partial captures where OCR broke a line mid-title
   - Markers that only appear once (are they really structural?)
5. For gaps and partial captures, open the page image directly
   (`pages/p-NNN.png`) and read it. OCR can fail on a specific page while
   succeeding everywhere else — especially when the page layout is unusual.
6. Record the full map in `index/patterns-<name>.md` by hand, then update
   `PATTERN_DETECTORS` in `build_index.py` so the next run captures it
   automatically.

This is where the human-in-the-loop actually produces value. The pipeline
gets you 90% of the way; the grep-and-verify loop is the remaining 10% that
matters for correctness.

### Re-OCR a single page

If a specific page's OCR text looks wrong:

```bash
# Try a different PSM
tesseract pages/p-042.png text/p-042 --psm 4

# Or try at higher DPI
pdftoppm -r 400 -png -gray -f 42 -l 42 source/<file>.pdf /tmp/p42
tesseract /tmp/p42-42.png text/p-042 --psm 6
```

Then rerun `build_index.py` to re-analyze that page.

## Multi-PDF corpora

When the input is a folder of PDFs (not one long PDF):

- `rasterize.sh` iterates `source/*.pdf` in filename order and assigns a global
  page number across the whole corpus. Page 1 is page 1 of the first file;
  page X+1 is page 1 of the second file, etc.
- `pages.jsonl` records the global page number but the `file` field still
  points at the per-page text location. If you need to know which source PDF
  a page came from, compute it: sort source files by name, sum their
  `pdfinfo Pages:` values, and find which cumulative range contains the
  global page number. (Future improvement: write an explicit `source_file`
  and `source_page` field into `pages.jsonl`.)
- `split_sections.sh` operates on a single combined PDF. For multi-PDF
  corpora where "sections" map 1:1 to source files, skip section splitting
  entirely — the original files already partition the corpus.

## Cost and time estimates

Rough, on a modern laptop:

| Step                | Time per 1000 pages | Disk per 1000 pages  |
| ------------------- | ------------------- | -------------------- |
| Rasterize (200 DPI) | 6–15 min            | ~900 MB              |
| OCR (8-way)         | 5–12 min            | ~5 MB                |
| Index rebuild       | 1–3 s               | ~1 MB                |
| Section split       | <30 s               | ~equal to source     |

For truly large corpora (50k+ pages), consider cloud OCR APIs
(AWS Textract, Google Document AI, Azure AI Document Intelligence).
The rest of the pipeline — classification, indexing, summary — doesn't
change; only the OCR backend swaps out.

## Known limitations

- The classifier is English-biased. Keyword hints like "account", "statement"
  are English; Korean or Spanish text gets bucketed as `image-heavy`.
- `documents.md` treats *consecutive* same-type pages as a block. A real
  document that switches between text and images (a legal filing with
  exhibit photos interleaved) comes out chopped into many blocks. Use the
  second-pass pattern discovery to stitch it back together mentally.
- Page-level classification can't tell you what a document *is* in domain
  terms. It can tell you "these 40 pages look like hospital records" but
  not "this is a discharge summary for admission X on date Y". That's the
  human's job, guided by the second-pass grep.
