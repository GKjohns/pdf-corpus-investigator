#!/usr/bin/env python3
"""
Build per-page and per-document index from OCR output.

Idempotent: reads <workspace>/text/p-NNN.txt, writes <workspace>/index/pages.jsonl,
pages.csv, documents.md, and patterns.jsonl. Re-running only re-computes analysis
(cheap); OCR itself is cached in text/ and is never redone.

Usage: build_index.py <workspace>
"""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path


DATE_PATTERNS = [
    re.compile(r"\b(0?[1-9]|1[0-2])[/-](0?[1-9]|[12][0-9]|3[01])[/-](20[0-2][0-9])\b"),
    re.compile(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+20[0-2][0-9]\b",
        re.I,
    ),
    re.compile(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+\d{1,2},?\s+20[0-2][0-9]\b",
        re.I,
    ),
]
MONEY_RE = re.compile(r"\$\s?[\d,]+\.\d{2}")
TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\s?(?:AM|PM|am|pm)\b")
PHONE_RE = re.compile(r"\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://\S+")
BATES_RE = re.compile(r"\b([A-Z]{2,}[-_]?\d{3,6})\b")

# Second-pass structural-marker patterns. Every corpus has at least one of these.
PATTERN_DETECTORS = {
    "exhibit": re.compile(r"^\s*Exhibit\s+([A-Z])(?:\.([a-z]))?\.\s*(.+?)\s*$", re.M),
    "bates": re.compile(r"\b([A-Z]{2,}[-_]?\d{4,7})\b"),
    "section_num": re.compile(r"^\s*§\s*(\d+(?:\.\d+)*)", re.M),
    "tab": re.compile(r"^\s*Tab\s+(\d+)\b", re.M),
    "motion": re.compile(r"^\s*(Motion|Resolution|Call to order|Adjourn)\b", re.M | re.I),
    "email_hdr": re.compile(r"^(From|To|Sent|Subject):\s+(.+)$", re.M),
    "abstract": re.compile(r"^\s*(Abstract|Introduction|References|Conclusion)\s*$", re.M | re.I),
    "redaction": re.compile(r"\[REDACTED\]|\(b\)\(\d\)"),
    "mrn": re.compile(r"\bMRN:\s*(\d+)"),
}

FIN_HINTS = [
    "account", "balance", "transaction", "deposit", "withdrawal", "statement",
    "routing", "debit", "credit", "atm", "merchant", "posted",
]
LEGAL_HINTS = [
    "request for production", "response", "objection", "privilege", "produces",
    "responding party", "propounding", "exhibit", "interrogator", "deposition",
    "subpoena", "affidavit", "verification",
]
EMAIL_DOC_HINTS = ["from:", "to:", "subject:", "sent:", "cc:"]
TEXT_MSG_HINTS = ["imessage", "sms", "read ", "delivered", "yesterday", "today"]
CAL_HINTS = [
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
]


def classify(text: str) -> dict:
    lower = text.lower()
    n_chars = len(text)
    n_words = len(text.split())
    n_lines = text.count("\n") + 1
    money_hits = len(MONEY_RE.findall(text))
    time_hits = len(TIME_RE.findall(text))
    dates = []
    for p in DATE_PATTERNS:
        dates.extend(m.group(0) for m in p.finditer(text))

    fin_score = sum(lower.count(h) for h in FIN_HINTS) + money_hits
    legal_score = sum(lower.count(h) for h in LEGAL_HINTS)
    email_score = sum(lower.count(h) for h in EMAIL_DOC_HINTS)
    text_msg_score = sum(lower.count(h) for h in TEXT_MSG_HINTS) + time_hits
    cal_score = sum(lower.count(h) for h in CAL_HINTS)

    if n_chars < 80:
        doc_type = "image-or-blank"
    elif legal_score >= 3:
        doc_type = "legal-filing"
    elif fin_score >= 4 or money_hits >= 5:
        doc_type = "financial-statement"
    elif email_score >= 2:
        doc_type = "email"
    elif text_msg_score >= 3 and n_chars < 800:
        doc_type = "text-message-screenshot"
    elif cal_score >= 3 and n_chars < 1200:
        doc_type = "calendar-screenshot"
    elif n_chars < 300:
        doc_type = "image-heavy"
    else:
        doc_type = "document-text"

    return dict(
        chars=n_chars, words=n_words, lines=n_lines,
        money_hits=money_hits, time_hits=time_hits,
        dates=dates[:8],
        fin_score=fin_score, legal_score=legal_score,
        email_score=email_score, text_msg_score=text_msg_score,
        cal_score=cal_score,
        doc_type=doc_type,
    )


def first_nonblank_lines(text: str, n: int = 3) -> list:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s:
            out.append(s)
        if len(out) >= n:
            break
    return out


def detect_patterns(text: str, page_num: int) -> list:
    found = []
    for name, pat in PATTERN_DETECTORS.items():
        for m in pat.finditer(text):
            found.append(dict(
                kind=name,
                match=m.group(0)[:200],
                groups=[g for g in m.groups() if g is not None][:4],
                page=page_num,
            ))
    return found


def main():
    if len(sys.argv) < 2:
        print("usage: build_index.py <workspace>", file=sys.stderr)
        sys.exit(2)
    root = Path(sys.argv[1]).resolve()
    text_dir = root / "text"
    index_dir = root / "index"
    index_dir.mkdir(exist_ok=True)

    records = []
    patterns = []
    txt_files = sorted(text_dir.glob("p-*.txt"))
    for txt in txt_files:
        page_str = txt.stem.split("-", 1)[1]
        page_num = int(page_str)
        text = txt.read_text(errors="replace")
        cls = classify(text)
        cls["page"] = page_num
        cls["file"] = str(txt.relative_to(root))
        cls["image"] = f"pages/p-{page_str}.png"
        cls["head"] = first_nonblank_lines(text, 3)
        records.append(cls)
        patterns.extend(detect_patterns(text, page_num))

    with (index_dir / "pages.jsonl").open("w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")

    with (index_dir / "pages.csv").open("w") as f:
        f.write("page,doc_type,chars,words,money,times,dates_found,head\n")
        for r in records:
            head = " | ".join(r["head"])[:120].replace(",", ";").replace("\n", " ")
            dates_str = ";".join(r["dates"])[:80]
            f.write(
                f'{r["page"]},{r["doc_type"]},{r["chars"]},{r["words"]},'
                f'{r["money_hits"]},{r["time_hits"]},"{dates_str}","{head}"\n'
            )

    with (index_dir / "patterns.jsonl").open("w") as f:
        for p in patterns:
            f.write(json.dumps(p) + "\n")

    # Block segmentation: consecutive pages of same doc_type.
    blocks = []
    cur = None
    for r in records:
        if cur is None or r["doc_type"] != cur["doc_type"]:
            if cur:
                blocks.append(cur)
            cur = dict(
                start=r["page"], end=r["page"], doc_type=r["doc_type"],
                dates=list(r["dates"]), sample_heads=[r["head"]],
                total_money=r["money_hits"], total_chars=r["chars"],
            )
        else:
            cur["end"] = r["page"]
            cur["dates"].extend(r["dates"])
            cur["total_money"] += r["money_hits"]
            cur["total_chars"] += r["chars"]
            if len(cur["sample_heads"]) < 3:
                cur["sample_heads"].append(r["head"])
    if cur:
        blocks.append(cur)

    with (index_dir / "documents.md").open("w") as f:
        f.write("# Detected document blocks\n\n")
        f.write(
            "Grouped by consecutive runs of the same detected page type. "
            "Treat as a *guide*, not ground truth — do a second pass with "
            "targeted pattern greps before drawing conclusions.\n\n"
        )
        f.write(f"Total pages analyzed: {len(records)}\n\n")
        type_counts = Counter(r["doc_type"] for r in records)
        f.write("## Page type distribution\n\n")
        for t, n in type_counts.most_common():
            f.write(f"- **{t}**: {n} pages\n")

        f.write("\n## Blocks\n\n")
        f.write("| Pages | Type | Chars | $ | Sample first line |\n")
        f.write("|-------|------|-------|---|-------------------|\n")
        for b in blocks:
            span = f"{b['start']}" if b["start"] == b["end"] else f"{b['start']}–{b['end']}"
            head = (
                b["sample_heads"][0][0] if b["sample_heads"] and b["sample_heads"][0] else ""
            ).replace("|", "\\|")[:80]
            f.write(f"| {span} | {b['doc_type']} | {b['total_chars']} | {b['total_money']} | {head} |\n")

        f.write("\n## Second-pass pattern hits\n\n")
        pattern_counts = Counter(p["kind"] for p in patterns)
        if pattern_counts:
            for k, n in pattern_counts.most_common():
                f.write(f"- **{k}**: {n} occurrences → see `index/patterns.jsonl`\n")
        else:
            f.write("No structural markers detected by default patterns. "
                    "Consider adding corpus-specific regexes to `build_index.py` "
                    "(see PATTERN_DETECTORS).\n")

        f.write("\n## Notable dates (first 60 unique, in order of first appearance)\n\n")
        all_dates = []
        for r in records:
            all_dates.extend(r["dates"])
        seen = set()
        uniq = []
        for d in all_dates:
            if d not in seen:
                seen.add(d)
                uniq.append(d)
        for d in uniq[:60]:
            f.write(f"- {d}\n")

    print(f"indexed {len(records)} pages, {len(blocks)} blocks, {len(patterns)} pattern hits")
    print(f"type distribution: {dict(Counter(r['doc_type'] for r in records))}")


if __name__ == "__main__":
    main()
