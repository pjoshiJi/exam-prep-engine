"""Step 2: split extracted text into clean English question records and tag their format.

Splitting is automatic: the parser tries the numbering styles used by common exam PDFs
(NTA/TCS "Question Number : N", "Sl. No. N", "Objective Question" blocks, "N)" and "Q.N" lists)
and keeps the one that finds the most questions. Bilingual repeats (same number printed twice)
are dropped, keeping the English copy.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .extract import DEVANAGARI, EnglishFilter

SPLITTERS = [
    ("question_number", re.compile(r"Question Number\s*:\s*(\d+)", re.I), True),
    ("sl_no", re.compile(r"S[lI1]\.?\s*No\.?\s*(\d+)"), True),
    ("objective_block", re.compile(r"Objective Question"), False),
    ("paren_number", re.compile(r"\n\s*(\d{1,3})\)\s"), True),
    ("q_number", re.compile(r"\n\s*Q\.?\s*(\d{1,3})[\.\):]\s", re.I), True),
    ("dot_number", re.compile(r"\n\s*(\d{1,3})\.\s+(?=[A-Z])"), True),
]

# Fallback for descriptive papers (IGNOU/university long-answer style): "1. (a) ...", "(b) ...", "(i) ...".
# Each lettered or roman sub-part is treated as one question. Only used when no numbered style finds >= 10.
SUBPART = re.compile(r"\n\s*(?=(?:\d{1,2}\.\s+)?\((?:[a-h]|i{1,3}|iv|v|vi{1,3}|ix|x)\)\s)")

NOISE = re.compile(
    r"(Question Number|Question Id|Question Type|Option Shuffling|Mandatory|Orientation|Correct Marks|Wrong Marks|"
    r"^Options\s*:|^\s*\d{8,}\.?\s*\d?\s*$|Option ID|QBID|Objective Question|\.html|file:///|^\s*A\d\s*$|"
    r"Sub-Section|Question Description|\[Question ID)", re.I)
# Page furniture and sub-part labels in descriptive papers: "B-1036/BCS-011/BCS-111", "P. T. O.", "5. (a)", trailing marks.
FURNITURE = re.compile(r"\b[A-Z]\s?[–-]\s?\d{2,5}(?:/[A-Z]{2,5}[–-]\d{2,4})+|\b[A-Z]{2,5}[–-]\d{2,4}(?:/[A-Z]{2,5}[–-]\d{2,4})+|\bP\.\s?T\.\s?O\.?")
LEAD_LABEL = re.compile(r"^\s*(?:\d{1,2}\.\s*)?(?:\((?:[a-h]|[ivx]{1,4})\)\s*)+")
TRAIL_MARKS = re.compile(r"(?<=[?.:])\s+\d{1,2}\s*$")

OPTION = re.compile(r"^\(?([1-4A-D])[\.\)]")

FORMATS = [
    ("Assertion-Reason / Statements", re.compile(r"assertion|two statements|statement i\b|statement-i", re.I)),
    ("Match the List", re.compile(r"match list|list[- ]?i\b|list[- ]?ii|match the following", re.I)),
    ("Sequence / Arrange", re.compile(r"arrange|sequence|correct order|chronological", re.I)),
    ("Multiple-statement (A,B,C,D)", re.compile(r"choose the correct answer from the options|which of the above", re.I)),
    ("Passage / Case-based", re.compile(r"passage|read the|case study|case of|vignette", re.I)),
]


@dataclass
class Question:
    paper: str
    label: str
    date: str
    pos: int
    number: int | None
    text: str
    qtype: str
    section: str = "subject"
    usable: bool = True
    marks: float = 2.0


def classify_format(text: str) -> str:
    for name, rx in FORMATS:
        if rx.search(text):
            return name
    if re.search(r"\bA\. .* B\. ", text):
        return "Multiple-statement (A,B,C,D)"
    return "Direct MCQ (concept)"


def clean_block(block: str, eng: EnglishFilter, trusted: bool = False) -> str:
    out, opts = [], 0
    for line in (l.strip() for l in block.split("\n")):
        if not line or NOISE.search(line):
            continue
        if not eng.is_english(line, trusted):
            if out and opts >= 4:
                break
            continue
        out.append(line)
        if OPTION.match(line):
            opts += 1
        if opts >= 4 and re.match(r"^\(?(4|D)[\.\)]", line):
            break
    text = re.sub(r"\s+", " ", " ".join(out)).strip()
    text = re.sub(r"\s+", " ", FURNITURE.sub(" ", text)).strip()
    text = TRAIL_MARKS.sub("", LEAD_LABEL.sub("", text)).strip()
    return text


def split_blocks(text: str) -> tuple[str, list[tuple[int | None, str]]]:
    """Return (splitter name, [(question number, raw block)]) for the best-fitting numbering style."""
    best_name, best_blocks, best_score = "none", [], 0
    for name, rx, numbered in SPLITTERS:
        parts = rx.split("\n" + text)
        if numbered:
            blocks = [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
            score = len({n for n, _ in blocks})
        else:
            blocks = [(None, b) for b in parts[1:]]
            score = len(blocks)
        if score >= 10 and score > best_score:
            best_name, best_blocks, best_score = name, blocks, score
    if best_score < 10:
        parts = SUBPART.split("\n" + text)
        blocks = [(None, b) for b in parts[1:]]
        if len(blocks) >= 10:
            return "subpart", blocks
    return best_name, best_blocks


def parse_paper(stem: str, text: str, meta: dict, eng: EnglishFilter, marks: float, trusted: bool = False) -> tuple[list[Question], dict]:
    splitter, blocks = split_blocks(text)
    seen: dict[int, int] = {}
    rows: list[tuple[int | None, str]] = []
    for num, block in blocks:
        c = clean_block(block, eng, trusted)
        if num is not None and num in seen:
            # Same number printed again = the other-language copy. Keep the better English text.
            j = seen[num]
            if len(rows[j][1]) < 25 and len(c) > len(rows[j][1]):
                rows[j] = (num, c)
            continue
        if num is not None:
            seen[num] = len(rows)
        rows.append((num, c))
    skip = int(meta.get("skip_first", 0))
    qs = []
    for pos, (num, c) in enumerate(rows, 1):
        usable = len(re.findall(r"[A-Za-z]{3,}", c)) >= 4
        qs.append(Question(paper=stem, label=meta["label"], date=meta["date"], pos=pos, number=num, text=c,
                           qtype=classify_format(c), section="other" if pos <= skip else "subject",
                           usable=usable, marks=marks))
    info = {"file": stem, "label": meta["label"], "date": meta["date"], "splitter": splitter,
            "blocks": len(rows), "usable": sum(q.usable for q in qs)}
    return qs, info


def infer_meta(stem: str, index: int) -> dict:
    """Fallback paper label/date when no papers.json is given: look for a year in the file name."""
    m = re.search(r"(19|20)\d{2}", stem)
    year = m.group(0) if m else str(2000 + index)
    return {"label": stem.replace("_", " "), "date": f"{year}-01-01"}


def parse_all(extracted, syllabus: dict, papers_meta: dict | None = None, log=print):
    papers_meta = papers_meta or {}
    eng = EnglishFilter(syllabus, [e.text for e in extracted])
    marks = float(syllabus.get("marks_per_question", 1))
    questions, infos = [], []
    for i, e in enumerate(extracted):
        meta = {**infer_meta(e.stem, i), **papers_meta.get(e.stem, {})}
        trusted = e.ocr_pages == 0 and not DEVANAGARI.search(e.text)
        qs, info = parse_paper(e.stem, e.text, meta, eng, marks, trusted)
        info.update(pages=e.pages, ocr_pages=e.ocr_pages, text_pages=e.text_pages)
        log(f"  {meta['label']}: {info['usable']} usable questions (splitter: {info['splitter']})")
        questions += qs
        infos.append(info)
    return [asdict(q) for q in questions], infos
