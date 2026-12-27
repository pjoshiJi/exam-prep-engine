"""Step 1: get English text out of every uploaded exam PDF.

For each page we try the PDF text layer first (Poppler ``pdftotext``). Pages that are
pictures (scanned or image-only exports, very common for official answer-key PDFs) fall back
to Tesseract OCR on a ``pdftoppm`` render. Results are cached per page, so re-runs are free.

Bilingual papers (for example English + Hindi) print every question twice. ``EnglishFilter``
keeps only lines that read as English, and the parser later drops the repeated copy.
"""
from __future__ import annotations

import collections
import hashlib
import zipfile
import xml.etree.ElementTree as ET
import json
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
WORD = re.compile(r"[A-Za-z]{2,}")

# Small closed-class list so the filter works even with a tiny syllabus.
COMMON = set("""a an the of to in on at by for from with without and or not no nor but if then than that this these those
is are was were be been being has have had do does did can could should would may might must shall will which who whom whose
what when where why how all any each few more most other some such only own same so too very it its as into about above below
between during before after again further once here there both up down out off over under one two three four five first second
third statement statements true false correct incorrect answer answers option options given below following choose list match
assertion reason select code codes arrange order sequence both neither either explanation passage read question questions""".split())


def require(binary: str) -> None:
    if shutil.which(binary) is None:
        raise RuntimeError(f"'{binary}' not found on PATH. Install poppler-utils and tesseract-ocr (see README).")


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    return int(m.group(1)) if m else 0


def text_layer(pdf: Path, page: int) -> str:
    r = subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), str(pdf), "-"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def image_pixels(pdf: Path, page: int) -> int:
    """Total pixel area of images embedded on a page (question text is often pasted in as pictures)."""
    r = subprocess.run(["pdfimages", "-list", "-f", str(page), "-l", str(page), str(pdf)], capture_output=True, text=True)
    total = 0
    for line in r.stdout.splitlines()[2:]:
        f = line.split()
        if len(f) > 4 and f[2] == "image":
            total += int(f[3]) * int(f[4])
    return total


def ocr_page(pdf: Path, page: int, lang: str = "eng", dpi: int = 140, psm: int = 4) -> str:
    """Render one page and OCR it. psm 4 = single column of variable-size text, best for MCQ sheets."""
    with tempfile.TemporaryDirectory() as tmp:
        stem = Path(tmp) / "pg"
        subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile",
                        str(pdf), str(stem)], check=True, capture_output=True)
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        r = subprocess.run(["tesseract", f"{stem}.png", "stdout", "-l", lang, "--psm", str(psm)],
                           capture_output=True, text=True, env=env)
        return r.stdout


@dataclass
class ExtractedPDF:
    stem: str
    path: str
    pages: int
    text_pages: int = 0
    ocr_pages: int = 0
    page_texts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.page_texts)


def extract_pdf(pdf: Path, cache_dir: Path, min_chars: int = 120, lang: str = "eng", dpi: int = 140,
                jobs: int | None = None, max_pages: int | None = None, ocr: str = "auto",
                image_px: int = 150_000, log=print) -> ExtractedPDF:
    """Extract every page of ``pdf``.

    ocr="auto": OCR a page when its text layer is (nearly) empty or when it carries large embedded
    images (exam portals often paste each question in as a picture next to a text-layer header).
    The full-page OCR then replaces the text layer. ocr="always" / "never" force the choice.
    """
    require("pdftotext"); require("pdftoppm"); require("pdfinfo")
    pdf = Path(pdf)
    n = page_count(pdf)
    if max_pages:
        n = min(n, max_pages)
    cdir = Path(cache_dir) / pdf.stem
    cdir.mkdir(parents=True, exist_ok=True)
    res = ExtractedPDF(stem=pdf.stem, path=str(pdf), pages=n, page_texts=[""] * n)
    kinds = [""] * n

    def work(i: int):
        p = i + 1
        cached = cdir / f"p{p:04d}.txt"
        if cached.exists() and cached.stat().st_size > 0:
            kind = "ocr" if (cdir / f"p{p:04d}.ocr").exists() else "text"
            return i, cached.read_text(errors="ignore"), kind
        t = text_layer(pdf, p)
        kind = "text"
        need = ocr == "always" or (ocr == "auto" and (len(re.sub(r"\s", "", t)) < min_chars
                                                      or image_pixels(pdf, p) >= image_px))
        if need:
            require("tesseract")
            t = ocr_page(pdf, p, lang=lang, dpi=dpi)
            kind = "ocr"
            (cdir / f"p{p:04d}.ocr").touch()
        cached.write_text(t)
        return i, t, kind

    with ThreadPoolExecutor(max_workers=jobs or max(1, (os.cpu_count() or 2))) as ex:
        for done, (i, t, kind) in enumerate(ex.map(work, range(n)), 1):
            res.page_texts[i] = t
            kinds[i] = kind
            if done % 50 == 0 or done == n:
                log(f"  {pdf.name}: {done}/{n} pages")
    res.text_pages = kinds.count("text")
    res.ocr_pages = kinds.count("ocr")
    return res


class EnglishFilter:
    """Keep lines that read as English.

    Tesseract run with the English model turns Hindi lines into Latin-letter noise, so a
    script check alone is not enough. A line is kept when at least ``ratio`` of its words are
    known: syllabus vocabulary + common English words + words that recur across the corpus
    (real words repeat; OCR noise almost never repeats exactly).
    """

    def __init__(self, syllabus: dict, corpus_texts: list[str], ratio: float = 0.6, min_corpus_freq: int = 4):
        vocab = collections.Counter()
        vocab.update(w.lower() for w in WORD.findall(json.dumps(syllabus, ensure_ascii=False)))
        for t in corpus_texts:
            vocab.update(w.lower() for w in WORD.findall(t))
        syl = {w.lower() for w in WORD.findall(json.dumps(syllabus, ensure_ascii=False))}
        self.vocab = {w for w, c in vocab.items() if c >= min_corpus_freq} | syl | COMMON
        self.ratio = ratio

    def is_english(self, line: str, trusted: bool = False) -> bool:
        """trusted = the paper is a clean, single-script PDF text layer (no OCR, no Devanagari), so every line is English."""
        if trusted:
            return bool(WORD.findall(line))
        if DEVANAGARI.search(line) and len(DEVANAGARI.findall(line)) > 0.3 * max(1, len(line.strip())):
            return False
        words = WORD.findall(line)
        if not words:
            return False
        return sum(w.lower() in self.vocab for w in words) / len(words) >= self.ratio


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SUPPORTED_EXTS = {".pdf", ".docx", ".pptx", ".txt", ".md"} | IMAGE_EXTS


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_paragraphs(data: bytes) -> list[str]:
    root = ET.fromstring(data)
    lines = []
    for p in root.iter():
        if _local(p.tag) != "p":
            continue
        parts = []
        for n in p.iter():
            name = _local(n.tag)
            if name == "t" and n.text:
                parts.append(n.text)
            elif name in ("tab", "br"):
                parts.append(" " if name == "tab" else "\n")
        line = "".join(parts).strip()
        if line:
            lines.append(line)
    return lines


def extract_document(path: Path, cache_dir: Path, max_pages: int | None = None, lang: str = "eng", **kw) -> ExtractedPDF:
    """Read Word, PowerPoint, plain-text and image inputs without requiring conversion to PDF."""
    path = Path(path)
    ext = path.suffix.lower()
    ocr_pages = 0
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        body = next((n for n in root if _local(n.tag) == "body"), root)
        lines = []

        def paragraph(p):
            parts = []
            for n in p.iter():
                name = _local(n.tag)
                if name == "t" and n.text:
                    parts.append(n.text)
                elif name in ("tab", "br"):
                    parts.append(" " if name == "tab" else "\n")
            return "".join(parts).strip()

        for node in body:
            if _local(node.tag) == "p":
                line = paragraph(node)
                if line:
                    lines.append(line)
            elif _local(node.tag) == "tbl":
                for row in node:
                    if _local(row.tag) == "tr":
                        cells = []
                        for cell in row:
                            if _local(cell.tag) == "tc":
                                cells.append(" ".join(paragraph(p) for p in cell.iter() if _local(p.tag) == "p").strip())
                        lines.append(" | ".join(cells))
        pages = ["\n".join(lines)]
    elif ext == ".pptx":
        with zipfile.ZipFile(path) as z:
            slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
            slides.sort(key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
            pages = ["\n".join(_xml_paragraphs(z.read(n))) for n in slides]
    elif ext in (".txt", ".md"):
        pages = path.read_text(encoding="utf-8-sig", errors="replace").split("\f")
    elif ext in IMAGE_EXTS:
        require("tesseract")
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        r = subprocess.run(["tesseract", str(path), "stdout", "-l", lang, "--psm", "4"],
                           capture_output=True, text=True, env=env, check=True)
        pages = [r.stdout]
        ocr_pages = 1
    else:
        raise ValueError(f"Unsupported input format: {path.name}")
    if max_pages:
        pages = pages[:max_pages]
    return ExtractedPDF(stem=path.stem, path=str(path), pages=len(pages),
                        text_pages=0 if ocr_pages else len(pages), ocr_pages=ocr_pages, page_texts=pages)


def extract_all(input_dir: Path, work_dir: Path, extended: bool = False, **kw) -> list[ExtractedPDF]:
    allowed = SUPPORTED_EXTS if extended else {".pdf"}
    files = sorted(p for p in Path(input_dir).iterdir() if p.is_file() and p.suffix.lower() in allowed)
    if not files:
        raise FileNotFoundError(f"No supported input files found in {input_dir} ({', '.join(sorted(allowed))})")
    stems = [p.stem for p in files]
    if len(stems) != len(set(stems)):
        raise ValueError("Input files must have unique names before the extension.")
    log = kw.get("log", print)
    out = []
    for f in files:
        log(f"Extracting {f.name}")
        cache = Path(work_dir) / "pages"
        if extended:
            # A changed file or OCR setting must not reuse an earlier extraction.
            h = hashlib.sha256(f.read_bytes())
            h.update(json.dumps({k: kw.get(k) for k in ("lang", "ocr", "dpi", "min_chars", "image_px")},
                                sort_keys=True).encode())
            cache = cache / h.hexdigest()[:16]
        if f.suffix.lower() == ".pdf":
            e = extract_pdf(f, cache, **kw)
        else:
            e = extract_document(f, cache, **kw)
        out.append(e)
        log(f"  -> {e.pages} pages ({e.text_pages} text layer, {e.ocr_pages} OCR)")
    return out
