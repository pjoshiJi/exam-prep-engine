#!/usr/bin/env python3
"""Exam Prep Engine CLI.

Example:
    python run.py --v2 --input data/input --syllabus config/sample_syllabus.json --out output/
"""
import argparse
from pathlib import Path

from src import pipeline


def main():
    ap = argparse.ArgumentParser(description="Past exam papers + syllabus JSON -> predictions, charts and a complete study pack.")
    ap.add_argument("--input", default="data/input", help="folder with past papers (optional papers.json inside)")
    ap.add_argument("--syllabus", default="config/sample_syllabus.json", help="syllabus JSON")
    ap.add_argument("--out", default="output", help="output folder")
    ap.add_argument("--papers-meta", default=None, help="papers.json with label/date per paper (default: <input>/papers.json)")
    ap.add_argument("--notes", default=None, help="folder of <topic-slug>.md notes to include in the prep kit")
    ap.add_argument("--jobs", type=int, default=None, help="parallel OCR workers (default: CPU count)")
    ap.add_argument("--max-pages", type=int, default=None, help="only read the first N pages of each document (quick test)")
    ap.add_argument("--lang", default="eng", help="Tesseract language code(s), e.g. eng or eng+hin")
    ap.add_argument("--ocr", choices=["auto", "always", "never"], default="auto",
                    help="auto = OCR pages with no text layer or with large embedded images")
    ap.add_argument("--no-pdf", action="store_true", help="skip the PDF build (analysis + charts only)")
    ap.add_argument("--v2", action="store_true", help="use the updated university pipeline")
    ap.add_argument("--blueprint", default=None, help="exam blueprint JSON (enables v2)")
    ap.add_argument("--supplementary", default=None, help="folder of assignments, teacher notes or question banks (enables v2)")
    ap.add_argument("--study-bank", default=None, help="JSON with solved questions and formulas (enables v2)")
    a = ap.parse_args()
    path = lambda x: Path(x) if x else None
    pipeline.run(Path(a.input), Path(a.syllabus), Path(a.out), a.papers_meta, path(a.notes),
                 a.jobs, a.max_pages, a.lang, not a.no_pdf, a.ocr,
                 v2=a.v2, blueprint_path=path(a.blueprint), supplementary=path(a.supplementary),
                 study_bank=path(a.study_bank))


if __name__ == "__main__":
    main()
