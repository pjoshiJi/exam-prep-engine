"""Parser for university papers with mixed marks, nested sub-parts and short one-mark questions."""
from __future__ import annotations

import math
import re
from dataclasses import asdict

from .extract import DEVANAGARI
from .parse_questions import FURNITURE, Question, classify_format

TOP = re.compile(
    r"^\s*(?:Q(?:uestion)?\.?\s*(\d{1,2})\s*(?:\(\s*([A-Za-z]{1,4})\s*\))?[\.\):]?|"
    r"(\d{1,2})\s*(?:\(\s*([A-Za-z]{1,4})\s*\))?[\.\):])\s*(.*)$", re.I)
SUB = re.compile(r"^\s*(?:\(([A-Za-z]{1,4})\)|([a-z])\))\s*(.*)$")
NUMERIC_OPTION = re.compile(r"^\s*\(?[1-4][\.\)]\s+")
SECTION = re.compile(r"^\s*(?:section|part)\s*[-:]?\s*[A-Z0-9]+\b.*$", re.I)
MARK_ONE = re.compile(r"[\[(]\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)\s*[\])]", re.I)
MARK_BARE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*marks?\b", re.I)
MARK_PRODUCT = re.compile(
    r"(\d+)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:=\s*\d+(?:\.\d+)?)?\s*(?:marks?|m)?", re.I)
NOISE = re.compile(r"^\s*(?:P\.?\s*T\.?\s*O\.?|page\s+\d+(?:\s+of\s+\d+)?|\d+\s*/\s*\d+)\s*$", re.I)

DEFAULT_MARKS = {"vsa": 1.0, "mcq": 1.0, "short": 3.0, "long": 6.0}
TYPE_NAMES = {
    "vsa": "Very short answer",
    "mcq": "Multiple choice",
    "short": "Short answer",
    "long": "Long answer",
}


def heading_kind(text: str) -> str | None:
    t = text.lower()
    if re.search(r"very\s+short|\bvsa\b|one[- ]line answers?", t):
        return "vsa"
    if re.search(r"multiple[- ]choice|\bmcqs?\b|objective questions?", t):
        return "mcq"
    if re.search(r"short[- ]answer|short questions?|short notes questions?", t):
        return "short"
    if re.search(r"long[- ]answer|long questions?|descriptive questions?|essay questions?", t):
        return "long"
    return None


def is_heading(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if SECTION.match(t):
        return True
    if re.match(r"^(?:attempt|answer)\s+(?:any|all)\b", t, re.I):
        return True
    kind = heading_kind(t)
    if kind and len(t) < 180:
        # Headings usually name the section itself; actual questions ask something.
        if re.search(r"questions?|answer\s+(?:any|all)|compulsory|\[|\bmarks?\b", t, re.I):
            return not re.match(r"^(?:define|explain|what|why|how|write|describe|differentiate|distinguish|state|list|find|calculate|prove)\b", t, re.I)
    return bool(re.fullmatch(r"[\[(].*[\])]", t))


def read_marks(text: str) -> float | None:
    m = MARK_PRODUCT.search(text)
    if m and (re.search(r"marks?|\[", text, re.I)):
        value = float(m.group(2))
        if value > 0:
            return value
    m = MARK_ONE.search(text) or MARK_BARE.search(text)
    if m:
        value = float(m.group(1))
        if value > 0:
            return value
    return None


def strip_marks(text: str) -> str:
    text = re.sub(r"[\[(]\s*\d+\s*[x×*]\s*\d+(?:\.\d+)?\s*(?:=\s*\d+(?:\.\d+)?)?\s*(?:marks?|m)?\s*[\])]", " ", text, flags=re.I)
    text = MARK_ONE.sub(" ", text)
    text = re.sub(r"[\[(]\s*\d+(?:\.\d+)?\s*marks?\s+each\s*[\])]", " ", text, flags=re.I)
    text = re.sub(r"\(\s*CO\s*\d+\s*[,;]?\s*(?:BL\s*\d+)?\s*\)", " ", text, flags=re.I)
    text = re.sub(r"Space for Rough Work", " ", text, flags=re.I)
    text = FURNITURE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def infer_kind(text: str, marks: float | None, inherited: str | None) -> str:
    options = re.findall(r"(?:^|\s)\(?(?:[A-D]|[1-4])[\.\)]\s+", text)
    if re.search(r"\bOptions\s*:", text, re.I):
        return "mcq"
    if inherited:
        if inherited == "mcq" or not (len(options) >= 3 and re.search(r"which|choose|select", text, re.I)):
            return inherited
    if len(options) >= 3 or re.search(r"\bwhich of the following\b|\bchoose the correct\b", text, re.I):
        return "mcq"
    if marks is not None:
        if marks <= 1:
            return "vsa"
        if marks <= 3:
            return "short"
        return "long"
    if re.match(r"^(?:define|what is|what are|name|state|give)\b", text, re.I) and len(text.split()) <= 8:
        return "vsa"
    if re.match(r"^(?:explain|describe|discuss|derive|prove|draw|compare)\b", text, re.I):
        return "long"
    return "short"


def parse_university(stem: str, text: str, meta: dict, syllabus: dict) -> tuple[list[dict], dict]:
    default = float(syllabus.get("marks_per_question", 1))
    configured = {**DEFAULT_MARKS, **{k: float(v) for k, v in syllabus.get("type_marks", {}).items()}}
    blocks: list[dict] = []
    current: dict | None = None
    main: int | None = None
    group = ""
    kind: str | None = None
    section_marks: float | None = None
    group_marks: float | None = None

    def start(number, label, content):
        nonlocal current
        current = {"number": number, "label": label, "lines": [content] if content else [],
                   "kind": kind, "marks": group_marks if group_marks is not None else section_marks}
        blocks.append(current)

    for raw in text.splitlines():
        line = raw.strip()
        if not line or NOISE.match(line):
            continue
        dev = len(DEVANAGARI.findall(line))
        if dev and dev > 0.3 * max(1, len(line)):
            continue
        if re.fullmatch(r"(?:OR|or)", line):
            continue

        if SECTION.match(line):
            current = None
            kind = heading_kind(line)
            section_marks = read_marks(line)
            group_marks = None
            group = ""
            continue

        top = TOP.match(line)
        sub = SUB.match(line)

        # Numeric options belong to the preceding MCQ.
        if current is not None and (
            re.match(r"^\([1-4]\)", line)
            or (current["kind"] == "mcq" and NUMERIC_OPTION.match(line) and raw[:1].isspace())
        ):
            current["lines"].append(line)
            continue

        if top:
            num = int(top.group(1) or top.group(3))
            part = top.group(2) or top.group(4) or ""
            rest = top.group(5).strip()
            main = num
            group = part
            inline = SUB.match(rest)
            if inline:
                if not part:
                    group_marks = None
                label = inline.group(1) or inline.group(2)
                content = inline.group(3).strip()
                if is_heading(content):
                    h = heading_kind(content)
                    if h:
                        kind = h
                    group = label
                    group_marks = read_marks(content)
                    current = None
                    continue
                start(num, f"Q{num}" + (f"({part})" if part else "") + f"({label})", content)
                current["sub"] = label
                continue
            if is_heading(rest):
                h = heading_kind(rest)
                m = read_marks(rest)
                if h:
                    kind = h
                elif m is not None:
                    kind = "vsa" if m <= 1 else "short" if m <= 3 else "long"
                elif not part:
                    kind = None
                group_marks = m
                current = None
                continue
            if not part:
                # A standalone numbered question resets the previous question's local marks.
                group_marks = None
            start(num, f"Q{num}" + (f"({part})" if part else ""), rest)
            continue

        if sub:
            label = sub.group(1) or sub.group(2)
            rest = sub.group(3).strip()
            # Roman-numbered choices under a lettered question are MCQ options.
            roman = re.fullmatch(r"(?:i{1,3}|iv|v|vi)", label)
            if current is not None and roman:
                parent = current.get("sub", "")
                parent_is_letter = bool(parent) and (len(parent) == 1 or parent.isupper())
                is_option = current.get("roman_options", False)
                if parent_is_letter and (is_option or (label == "i" and (
                    current["kind"] == "mcq" or "?" in " ".join(current["lines"])
                    or current.get("marks") == 1))):
                    current["roman_options"] = True
                    current["kind"] = "mcq"
                    current["lines"].append(line)
                    continue
            # Uppercase lettered options inside a lowercase-labelled MCQ stay with that MCQ.
            if current is not None and current["kind"] == "mcq":
                parent = current.get("sub", "")
                if label.isupper() and parent.islower() and not is_heading(rest):
                    current["lines"].append(line)
                    continue
            if is_heading(rest):
                h = heading_kind(rest)
                if h:
                    kind = h
                group = label
                group_marks = read_marks(rest)
                current = None
                continue
            prefix = f"Q{main}" if main is not None else ""
            full = prefix + (f"({group})" if group else "") + f"({label})"
            start(main, full, rest)
            current["sub"] = label
            continue

        if is_heading(line) and (heading_kind(line) or re.match(r"^(?:attempt|answer)\s+", line, re.I)):
            h = heading_kind(line)
            if h:
                kind = h
            m = read_marks(line)
            if m is not None:
                section_marks = m
                group_marks = None
            current = None
            continue

        if current is not None:
            current["lines"].append(line)

    skip = int(meta.get("skip_first", 0))
    qs = []
    for pos, b in enumerate(blocks, 1):
        raw = " ".join(b["lines"])
        own = read_marks(raw)
        marks = own if own is not None else b["marks"]
        k = infer_kind(raw, marks, b["kind"])
        if marks is None:
            marks = configured.get(k, default) if syllabus.get("type_marks") or b["kind"] else default
        marks = float(marks)
        if not math.isfinite(marks) or marks <= 0:
            raise ValueError(f"Invalid marks in {stem}: {raw}")
        cleaned = strip_marks(raw)
        usable = bool(re.search(r"[A-Za-z]{2,}", cleaned))
        qtype = TYPE_NAMES[k]
        legacy = classify_format(cleaned)
        if k == "mcq" and legacy != "Direct MCQ (concept)":
            qtype = legacy
        q = asdict(Question(paper=stem, label=meta["label"], date=meta["date"], pos=pos,
                            number=b["number"], text=cleaned, qtype=qtype,
                            section="other" if pos <= skip else "subject", usable=usable, marks=marks))
        q.update(kind=k, qid=b["label"])
        qs.append(q)
    info = {"file": stem, "label": meta["label"], "date": meta["date"], "splitter": "university",
            "blocks": len(blocks), "usable": sum(q["usable"] for q in qs)}
    return qs, info


def parse_all_university(extracted, syllabus: dict, papers_meta: dict | None = None, log=print):
    from .parse_questions import infer_meta
    papers_meta = papers_meta or {}
    questions, infos = [], []
    for i, e in enumerate(extracted):
        meta = {**infer_meta(e.stem, i), **papers_meta.get(e.stem, {})}
        qs, info = parse_university(e.stem, e.text, meta, syllabus)
        info.update(pages=e.pages, ocr_pages=e.ocr_pages, text_pages=e.text_pages)
        log(f"  {meta['label']}: {info['usable']} usable questions (splitter: university)")
        questions.extend(qs)
        infos.append(info)
    return questions, infos
