# pdf-corpus-investigator

A [Claude Code skill](https://docs.anthropic.com/en/docs/claude-code/skills) for
making sense of large PDF dumps — one massive PDF, a folder of many, or a ZIP
archive. Builds a cached, searchable workspace and a standalone summary.

Works for anything where someone hands you hundreds of pages and asks "what's
in here?" — discovery productions, FOIA releases, research archives, board
packets, meeting minute backruns, medical records, financial statement runs,
client document handoffs.

## What it does

Given a pile of PDFs, the skill walks through:

1. **Inventory** the input — count pages, detect scanned vs. text-layer PDFs.
2. **Rasterize** pages at 200 DPI (if scanned) — one PNG per page, cached.
3. **OCR** every page with Tesseract in parallel — one `.txt` per page, cached.
4. **Index** every page with a heuristic classifier that tags it as
   `legal-filing`, `email`, `financial-statement`, `text-message-screenshot`,
   `document-text`, `image-heavy`, etc.; extracts dates, amounts, phones,
   emails; groups consecutive same-type pages into blocks.
5. **Run a second-pass pattern grep** for structural markers the corpus
   author actually used (exhibit letters, Bates stamps, section numbers,
   tab dividers, Bright Futures-style headers, and so on). **This is where
   the real value is** — the heuristic classifier alone always misses
   something, and one grep pass usually surfaces it.
6. **Split** the source into navigable section PDFs based on the block map.
7. **Write a standalone summary** that works alongside only the original
   PDF(s) — no dependency on the generated workspace, so it can be handed
   off to someone else.

Every expensive step is cached per-page. Reruns cost nothing, which means
you can freely iterate on the classifier and the pattern greps until the
map is right.

## Why the second pass matters

The skill was designed around a specific failure mode: first-pass
classification, no matter how well-tuned, misses structural details because
it runs page-by-page. A grep pass that runs across the whole OCR'd corpus
at once reveals repeating structure (exhibit letters, Bates stamps, tab
numbers, section headings) that local classification can't see. See
[`skills/pdf-corpus-investigator/examples.md`](skills/pdf-corpus-investigator/examples.md)
for a worked example where pass 1 caught 12 exhibits and pass 2 closed
the sequence to all 22 — including the one that turned out to matter most.

## Install

### As a personal skill (available in all your Claude Code sessions)

```bash
git clone https://github.com/<you>/pdf-corpus-investigator ~/tmp/pdf-corpus-investigator
cp -R ~/tmp/pdf-corpus-investigator/skills/pdf-corpus-investigator ~/.claude/skills/
```

Verify it's loaded:

```bash
ls ~/.claude/skills/pdf-corpus-investigator/SKILL.md
```

Next time you start Claude Code, it will see the skill and use it when
you ask something like "help me make sense of this 400-page PDF".

### As a project skill (only in one repo)

```bash
mkdir -p .claude/skills
cp -R path/to/pdf-corpus-investigator/skills/pdf-corpus-investigator .claude/skills/
# commit .claude/skills/pdf-corpus-investigator to your repo
```

### As a plugin (for sharing with a team)

Package the `skills/` directory as part of a Claude Code plugin following
the [plugin documentation](https://docs.anthropic.com/en/docs/claude-code/plugins).

## Standalone use (without Claude Code)

The scripts under `skills/pdf-corpus-investigator/scripts/` work on their
own — you don't need Claude Code to use them. From the repo root:

```bash
./skills/pdf-corpus-investigator/scripts/bootstrap.sh ~/projects/my-corpus path/to/dump.pdf
./skills/pdf-corpus-investigator/scripts/rasterize.sh ~/projects/my-corpus
./skills/pdf-corpus-investigator/scripts/ocr.sh       ~/projects/my-corpus
python3 ./skills/pdf-corpus-investigator/scripts/build_index.py ~/projects/my-corpus
```

Open `~/projects/my-corpus/index/documents.md` to orient, then run
targeted greps:

```bash
./skills/pdf-corpus-investigator/scripts/find_pattern.sh \
  ~/projects/my-corpus '^\s*Exhibit\s+[A-Z]\b'
```

Edit `~/projects/my-corpus/sections.tsv` (auto-created on first run of
`split_sections.sh`) to define section ranges, then:

```bash
./skills/pdf-corpus-investigator/scripts/split_sections.sh ~/projects/my-corpus
```

## Requirements

- **macOS** or **Linux**. Windows works under WSL.
- [poppler](https://poppler.freedesktop.org/) — provides `pdfinfo`, `pdftotext`,
  `pdftoppm`, `pdfseparate`, `pdfunite`.
  - macOS: `brew install poppler`
  - Debian/Ubuntu: `apt install poppler-utils`
- [tesseract](https://github.com/tesseract-ocr/tesseract) — OCR engine.
  - macOS: `brew install tesseract` (add `tesseract-lang` for non-English)
  - Debian/Ubuntu: `apt install tesseract-ocr` (add `tesseract-ocr-<lang>`)
- Python 3.9+ (standard library only — no pip packages needed).

The `bootstrap.sh` script checks for these and, on macOS with Homebrew,
offers to install them.

## Repository layout

```
.
├── README.md
├── LICENSE
└── skills/
    └── pdf-corpus-investigator/
        ├── SKILL.md            — entry point Claude Code reads
        ├── reference.md        — OCR tuning, classifier design, multi-PDF handling
        ├── examples.md         — worked multi-pass example
        └── scripts/
            ├── bootstrap.sh
            ├── rasterize.sh
            ├── ocr.sh
            ├── build_index.py
            ├── split_sections.sh
            └── find_pattern.sh
```

## License

MIT. See [`LICENSE`](LICENSE).

## Contributing

Issues and PRs welcome. The classifier and the `PATTERN_DETECTORS` dict in
`build_index.py` are the most obvious places to extend — if you find yourself
adding a corpus-specific detector that would help others, upstream it.
