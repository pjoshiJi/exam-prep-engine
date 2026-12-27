#!/usr/bin/env python3
"""Compare an actual exam paper with the study material prepared before the exam.

Reviewed input:
    python evaluate.py --reviewed benchmarks/review.json --out output/evaluation

Automatic candidate matching:
    python evaluate.py --paper actual.pdf --syllabus config/university_data_structures.json \
        --material output/Prep_Kit.pdf output/Mock_Paper.pdf --out output/evaluation

Automatic matches are suggestions for review. Only reviewed labels produce a verified score.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

STATUSES = ("direct", "partial", "missed")


def summarize(data: dict) -> dict:
    sections = data.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("Reviewed evaluation needs a non-empty sections list.")
    rows = []
    total = direct = partial = missed = 0
    covered_marks = attemptable_marks = 0.0
    for s in sections:
        qs = s.get("questions", [])
        if not qs:
            raise ValueError(f"Section {s.get('id')} has no questions.")
        attempt = s.get("attempt", len(qs))
        if not isinstance(attempt, int) or not 0 < attempt <= len(qs):
            raise ValueError(f"Invalid attempt count in section {s.get('id')}.")
        marks = float(s["marks"])
        if not math.isfinite(marks) or marks <= 0:
            raise ValueError(f"Invalid marks in section {s.get('id')}.")
        counts = {k: 0 for k in STATUSES}
        for q in qs:
            if q.get("status") not in counts:
                raise ValueError(f"Unknown status for {q.get('id')}: {q.get('status')}")
            counts[q["status"]] += 1
        covered = min(attempt, counts["direct"]) * marks
        available = attempt * marks
        rows.append({"id": s["id"], "title": s.get("title", ""), "questions": len(qs),
                     **counts, "attempt": attempt, "covered_marks": covered, "attemptable_marks": available})
        total += len(qs)
        direct += counts["direct"]
        partial += counts["partial"]
        missed += counts["missed"]
        covered_marks += covered
        attemptable_marks += available
    return {"exam": data.get("exam", ""), "method": "reviewed",
            "total_questions": total, "direct": direct, "partial": partial, "missed": missed,
            "direct_percent": round(100 * direct / total, 1),
            "covered_questions": direct + partial,
            "covered_percent": round(100 * (direct + partial) / total, 1),
            "covered_marks": covered_marks, "attemptable_marks": attemptable_marks,
            "covered_marks_percent": round(100 * covered_marks / attemptable_marks, 1),
            "sections": rows}


def markdown(report: dict) -> str:
    lines = [f"# Exam match report: {report['exam']}", ""]
    if report["method"] == "reviewed":
        lines += [
            f"- Direct matches: **{report['direct']}/{report['total_questions']} ({report['direct_percent']:g}%)**",
            f"- Direct or partial coverage: **{report['covered_questions']}/{report['total_questions']} ({report['covered_percent']:g}%)**",
            f"- Fully covered marks using internal choices: **{report['covered_marks']:g}/{report['attemptable_marks']:g} "
            f"({report['covered_marks_percent']:g}%)**",
            "", "These figures measure coverage of the prepared study material, not the student's exam grade.", "",
            "| Section | Direct | Partial | Missed | Fully covered marks |",
            "|---|---:|---:|---:|---:|"]
        for s in report["sections"]:
            lines.append(f"| {s['id']} {s['title']} | {s['direct']}/{s['questions']} | {s['partial']} | "
                         f"{s['missed']} | {s['covered_marks']:g}/{s['attemptable_marks']:g} |")
    else:
        lines += ["Automatic similarity suggestions. Review each question before reporting a match score.", "",
                  "| Question | Suggested status | Similarity | Best source |", "|---|---|---:|---|"]
        for q in report["questions"]:
            source = str(q["source"]).replace("|", "/")
            lines.append(f"| {q['id']} | {q['suggested_status']} | {q['similarity']:.3f} | {source} |")
    return "\n".join(lines) + "\n"


def read_file(path: Path) -> str:
    from src import extract
    import tempfile
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        with tempfile.TemporaryDirectory() as tmp:
            return extract.extract_pdf(path, Path(tmp), log=lambda *_: None).text
    return extract.extract_document(path, Path(".")).text


def chunks(text: str, size: int = 90, overlap: int = 30) -> list[str]:
    words = re.sub(r"\s+", " ", text).strip().split()
    if not words:
        return []
    out = []
    step = size - overlap
    for i in range(0, len(words), step):
        out.append(" ".join(words[i:i + size]))
        if i + size >= len(words):
            break
    return out


def suggest(questions: list[dict], materials: dict[str, str], embedder) -> dict:
    passages = [(name, c) for name, text in materials.items() for c in chunks(text)]
    if not questions or not passages:
        raise ValueError("Both the exam paper and the study material must contain readable questions or text.")
    qe = embedder([q["text"] for q in questions])
    pe = embedder([c for _, c in passages])
    sim = qe @ pe.T
    rows = []
    for i, q in enumerate(questions):
        j = int(sim[i].argmax())
        score = float(sim[i, j])
        status = "direct" if score >= 0.65 else "partial" if score >= 0.40 else "missed"
        rows.append({"id": q.get("qid", f"Q{i + 1}"), "question": q["text"], "marks": q.get("marks"),
                     "suggested_status": status, "similarity": round(score, 3),
                     "source": passages[j][0], "evidence": passages[j][1]})
    return {"method": "automatic_suggestions", "questions": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reviewed", type=Path, help="JSON containing reviewed question-by-question labels")
    ap.add_argument("--paper", type=Path, help="actual exam paper")
    ap.add_argument("--syllabus", type=Path, help="syllabus JSON used to parse the actual paper")
    ap.add_argument("--material", type=Path, nargs="+", help="study material prepared before the exam")
    ap.add_argument("--out", type=Path, default=Path("output/evaluation"))
    a = ap.parse_args()
    if a.reviewed:
        report = summarize(json.loads(a.reviewed.read_text()))
    else:
        if not (a.paper and a.syllabus and a.material):
            ap.error("provide --reviewed, or --paper with --syllabus and --material")
        from src.predict import Embedder
        from src.university import parse_university
        syllabus = json.loads(a.syllabus.read_text())
        qs, _ = parse_university(a.paper.stem, read_file(a.paper), {"label": a.paper.stem, "date": ""}, syllabus)
        materials = {}
        for p in a.material:
            if p.name in materials:
                ap.error(f"duplicate material filename: {p.name}")
            materials[p.name] = read_file(p)
        report = suggest([q for q in qs if q["usable"]], materials, Embedder())
        report["exam"] = syllabus.get("exam", a.paper.stem)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "evaluation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    (a.out / "evaluation.md").write_text(markdown(report))
    print(markdown(report))


if __name__ == "__main__":
    main()
