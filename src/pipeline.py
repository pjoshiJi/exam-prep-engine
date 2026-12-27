"""Glue: run every step in order. Shared by run.py (CLI) and app.py (web uploader)."""
from __future__ import annotations

import json
from pathlib import Path

from . import build_kit, charts, extract, parse_questions, predict, study_pack, university

ROOT = Path(__file__).resolve().parents[1]


def run(input_dir: Path, syllabus_path: Path, out_dir: Path, papers_meta_path: Path | None = None,
        notes_dir: Path | None = None, jobs: int | None = None, max_pages: int | None = None,
        lang: str = "eng", make_pdfs: bool = True, ocr: str = "auto", log=print,
        v2: bool = False, blueprint_path: Path | None = None, supplementary: Path | None = None,
        study_bank: Path | None = None, embedder=None, legacy: bool = False) -> dict:
    input_dir, out_dir = Path(input_dir), Path(out_dir)
    syllabus = dict(json.loads(Path(syllabus_path).read_text()))
    updated = bool(v2 or syllabus.get("pipeline") == "v2" or blueprint_path or supplementary or study_bank)
    if legacy:
        updated = False
    if updated:
        syllabus["pipeline"] = "v2"
        syllabus["weighted_marks"] = True
        syllabus["deduplicate_repeats"] = True
        bp = blueprint_path or syllabus.get("blueprint") or ROOT / "config" / "blueprints" / "university_60.json"
        if isinstance(bp, str) and not Path(bp).is_absolute():
            local = Path(bp)
            bp = local if local.exists() else ROOT / bp
        blueprint = study_pack.load_blueprint(bp)
        bank = study_pack.load_study_bank(study_bank)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_file = Path(papers_meta_path) if papers_meta_path else input_dir / "papers.json"
    papers_meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}

    log("[1/5] Extracting text (documents, pdftotext, Tesseract OCR fallback)")
    extra = {"extended": True} if updated else {}
    ex = extract.extract_all(input_dir, out_dir / "cache", jobs=jobs, max_pages=max_pages, lang=lang, ocr=ocr, log=log, **extra)

    log("[2/5] Parsing questions and formats")
    if updated and syllabus.get("parser", "university") == "university":
        questions, infos = university.parse_all_university(ex, syllabus, papers_meta, log=log)
    else:
        questions, infos = parse_questions.parse_all(ex, syllabus, papers_meta, log=log)
        if updated:
            for q in questions:
                q["kind"] = university.infer_kind(q["text"], None, None)
                q["qid"] = f"Q{q['number'] or q['pos']}"
    if not any(q["usable"] and q["section"] == "subject" for q in questions):
        raise RuntimeError("No questions could be parsed. Check that the input files are question papers and the numbering style is supported.")

    log("[3/5] Embedding + Next-Exam Probability Model")
    papers = [{"file": i["file"], "label": i["label"], "date": i["date"]} for i in infos]
    if updated and embedder is None:
        embedder = predict.Embedder(syllabus.get("model", predict.MODEL))
    R = predict.analyse(questions, papers, syllabus, ROOT, embedder=embedder, log=log)
    (out_dir / "questions.json").write_text(json.dumps(questions, indent=1, ensure_ascii=False))
    R["extraction"] = infos
    R["pages_total"] = sum(i["pages"] for i in infos)
    R["pages_ocr"] = sum(i["ocr_pages"] for i in infos)

    if updated:
        R["blueprint"] = blueprint
        if supplementary:
            study_pack.add_supplementary(R, syllabus, Path(supplementary), out_dir, embedder, log=log,
                                         jobs=jobs, max_pages=max_pages, lang=lang, ocr=ocr)
        R["coverage"] = study_pack.coverage_report(R, syllabus, notes_dir)
        (out_dir / "coverage.json").write_text(json.dumps(R["coverage"], indent=2, ensure_ascii=False))

    (out_dir / "analysis_results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))

    log("[4/5] Rendering charts")
    ch = charts.render_charts(R, out_dir / "charts")

    files = {"analysis": out_dir / "analysis_results.json", **{f"chart_{k}": v for k, v in ch.items()}}
    if updated:
        files["coverage"] = out_dir / "coverage.json"
        log("[5/5] Building full-syllabus study pack" if make_pdfs else "[5/5] Building study pack data")
        files.update(study_pack.build_pack(R, syllabus, ch, out_dir, notes_dir, bank, make_pdfs=make_pdfs))
        mock = json.loads((out_dir / "study_pack.json").read_text())["mock"]
        if not mock["complete"]:
            log(f"Warning: mock paper is missing {mock['missing_questions']} question(s). See study_pack.json.")
    elif make_pdfs:
        log("[5/5] Building Prep Kit + Mock Paper PDFs")
        files.update(build_kit.build_all(R, ch, out_dir, notes_dir=notes_dir))
    log("Done. Top topics:")
    for t in R["topics"][:8]:
        log(f"  {t['probability']:.2f}  {t['topic']}  (~{t['expected_marks_next']} marks)")
    return {"results": R, "files": {k: str(v) for k, v in files.items()}}
