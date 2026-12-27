"""Updated study pipeline: full-syllabus coverage, teacher material, current exam blueprints
and a complete revision pack."""
from __future__ import annotations

import collections
import json
import math
import re
from pathlib import Path

from . import extract, university
from .build_kit import _doc, e, html_to_pdf


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_blueprint(path: Path | str | dict) -> dict:
    b = path if isinstance(path, dict) else json.loads(Path(path).read_text())
    sections = b.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("Blueprint must contain a non-empty sections list.")
    ids = set()
    total = 0.0
    for s in sections:
        for key in ("id", "title", "kind", "count", "attempt", "marks"):
            if key not in s:
                raise ValueError(f"Blueprint section is missing '{key}'.")
        if s["id"] in ids:
            raise ValueError(f"Duplicate blueprint section: {s['id']}")
        ids.add(s["id"])
        if s["kind"] not in university.TYPE_NAMES:
            raise ValueError(f"Unknown question kind: {s['kind']}")
        if not isinstance(s["count"], int) or not isinstance(s["attempt"], int):
            raise ValueError("Blueprint count and attempt must be integers.")
        if not (0 < s["attempt"] <= s["count"]):
            raise ValueError(f"Invalid attempt count in {s['id']}.")
        if not isinstance(s["marks"], (int, float)) or not math.isfinite(s["marks"]) or s["marks"] <= 0:
            raise ValueError(f"Invalid marks in {s['id']}.")
        total += s["attempt"] * s["marks"]
    if "total_marks" in b and not math.isclose(total, float(b["total_marks"])):
        raise ValueError(f"Blueprint sections total {total:g} marks, expected {b['total_marks']}.")
    return b


def load_study_bank(path: Path | str | None) -> dict:
    if not path:
        return {"solutions": [], "formulas": []}
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict):
        raise ValueError("Study bank must be a JSON object.")
    solutions = data.get("solutions", [])
    formulas = data.get("formulas", [])
    for item in solutions:
        for key in ("topic", "question", "answer", "kind"):
            if not item.get(key):
                raise ValueError(f"Study-bank solution is missing '{key}'.")
        if item["kind"] not in university.TYPE_NAMES:
            raise ValueError(f"Unknown study-bank question kind: {item['kind']}")
    for item in formulas:
        if not item.get("topic") or not item.get("formula"):
            raise ValueError("Each formula needs a topic and a formula.")
    return {"solutions": solutions, "formulas": formulas}


def add_supplementary(R: dict, syllabus: dict, folder: Path, out_dir: Path, embedder, log=print, **extract_kw) -> None:
    """Use assignments and teacher question banks as a separate signal, without counting them as past exams."""
    from .predict import phrase_in

    ex = extract.extract_all(Path(folder), Path(out_dir) / "supplementary_cache", extended=True, log=log, **extract_kw)
    topics = syllabus["topics"]
    counts = collections.Counter()
    n_items = 0
    excluded = 0
    te = embedder([f"{t['name']}: {t.get('description', '')}" for t in topics])
    for doc in ex:
        qs, _ = university.parse_university(doc.stem, doc.text, {"label": doc.stem, "date": ""}, syllabus)
        items = [q["text"] for q in qs if q["usable"]]
        if not items:
            # Unnumbered teacher notes: use paragraphs or individual lines.
            items = [line.strip() for line in doc.text.splitlines() if len(re.findall(r"[A-Za-z]{3,}", line)) >= 3]
        kept = []
        for text in items:
            hits = [t for t in syllabus.get("excluded_topics", []) if phrase_in(text, t)]
            current = any(phrase_in(text, k) for t in topics for k in t.get("keywords", []))
            if hits and not current:
                excluded += 1
            else:
                kept.append(text)
        if not kept:
            continue
        vectors = embedder([t[:600] for t in kept])
        for i, text in enumerate(kept):
            scores = vectors[i] @ te.T
            scores = scores.copy()
            for j, t in enumerate(topics):
                scores[j] += 0.06 * min(3, sum(phrase_in(text, k) for k in t.get("keywords", [])))
            counts[topics[int(scores.argmax())]["name"]] += 1
        n_items += len(kept)

    latest = R["papers"][-1]["label"] if R["papers"] else None
    unit_of = {t["name"]: t["unit"] for t in topics}
    teacher_units = collections.Counter()
    for name, c in counts.items():
        teacher_units[unit_of[name]] += c
    latest_marks = collections.Counter()
    for q in R["questions"]:
        if q["label"] == latest:
            latest_marks[q["unit"]] += float(q.get("marks", R["marks_per_question"]))
    total_latest = sum(latest_marks.values())
    units = []
    for u, name in syllabus["units"].items():
        u = int(u)
        a = latest_marks[u] / total_latest if total_latest else 0
        b = teacher_units[u] / n_items if n_items else 0
        blended = 0.6 * a + 0.4 * b if n_items else a
        units.append({"unit": u, "name": name, "latest_paper_share": round(a, 4),
                      "supplementary_share": round(b, 4), "blended_share": round(blended, 4)})
    for t in R["topics"]:
        t["supplementary_count"] = counts[t["topic"]]
    R["supplementary"] = {"files": [Path(d.path).name for d in ex], "items": n_items, "excluded": excluded,
                          "latest_paper": latest, "weights": {"latest_paper": 0.6, "supplementary": 0.4},
                          "units": units}
    log(f"Supplementary material: {n_items} items from {len(ex)} files")


def coverage_report(R: dict, syllabus: dict, notes_dir: Path | None) -> dict:
    by_topic = {t["topic"]: t for t in R["topics"]}
    rows = []
    for t in syllabus["topics"]:
        name = t["name"]
        note = Path(notes_dir) / f"{slug(name)}.md" if notes_dir else None
        has_notes = bool(note and note.is_file() and note.read_text().strip())
        words = len(note.read_text().split()) if has_notes else 0
        rows.append({"topic": name, "unit": t["unit"],
                     "past_questions": by_topic[name]["total_q"],
                     "supplementary_items": by_topic[name].get("supplementary_count", 0),
                     "has_notes": has_notes, "note_words": words,
                     "notes_status": "missing" if not has_notes else ("brief" if words < 40 else "provided")})
    return {"total_topics": len(rows), "topics_with_notes": sum(r["has_notes"] for r in rows),
            "topics_without_past_questions": [r["topic"] for r in rows if not r["past_questions"]],
            "missing_notes": [r["topic"] for r in rows if not r["has_notes"]],
            "brief_notes": [r["topic"] for r in rows if r["notes_status"] == "brief"],
            "topics": rows}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def candidates(R: dict, bank: dict) -> list[dict]:
    rank = {t["topic"]: i for i, t in enumerate(R["topics"])}
    unit = {t["topic"]: t["unit"] for t in R["topics"]}
    order = {p["label"]: i for i, p in enumerate(R["papers"])}
    answers = {_norm(s["question"]): s for s in bank["solutions"]}
    out, seen = [], set()

    def add(item):
        key = _norm(item["text"])
        if key not in seen and item["topic"] in rank:
            seen.add(key)
            out.append(item)

    for s in bank["solutions"]:
        add({"topic": s["topic"], "unit": unit.get(s["topic"]), "text": s["question"], "kind": s["kind"],
             "answer": s["answer"], "options": s.get("options", []), "source": "Supplied study bank",
             "recency": len(order), "score": 1.0})
    for q in R["questions"]:
        s = answers.get(_norm(q["text"]))
        add({"topic": q["topic"], "unit": q["unit"], "text": q["text"], "kind": q.get("kind", "short"),
             "answer": s["answer"] if s else "", "options": s.get("options", []) if s else [],
             "source": f"{q['label']} · {q.get('qid', 'Q' + str(q['pos']))}",
             "recency": order.get(q["label"], 0), "score": q.get("topic_score") or 0})
    out.sort(key=lambda q: (rank[q["topic"]], -q["recency"], -q["score"]))
    return out


def build_mock(R: dict, blueprint: dict, pool: list[dict]) -> dict:
    blueprint = load_blueprint(blueprint)
    used: set[str] = set()
    topic_use = collections.Counter()
    rank = {t["topic"]: i for i, t in enumerate(R["topics"])}
    result = {}
    # Allocate scarce question types first, then restore the printed section order.
    availability = collections.Counter(q["kind"] for q in pool)
    demand = collections.Counter()
    for s in blueprint["sections"]:
        demand[s["kind"]] += s["count"]
    sections = sorted(enumerate(blueprint["sections"]),
                      key=lambda x: (availability[x[1]["kind"]] / max(1, demand[x[1]["kind"]]), x[0]))
    for _, s in sections:
        chosen = []
        for _ in range(s["count"]):
            available = [q for q in pool if q["kind"] == s["kind"] and _norm(q["text"]) not in used]
            if not available:
                break
            q = min(available, key=lambda q: (topic_use[q["topic"]], rank[q["topic"]], -q["recency"], -q["score"]))
            used.add(_norm(q["text"]))
            topic_use[q["topic"]] += 1
            chosen.append({**q, "label": f"{s['id']}({chr(97 + len(chosen))})" if len(chosen) < 26
                           else f"{s['id']}-{len(chosen) + 1}", "marks": s["marks"]})
        result[s["id"]] = {**s, "questions": chosen, "missing": s["count"] - len(chosen)}
    ordered = [result[s["id"]] for s in blueprint["sections"]]
    return {"name": blueprint.get("name", "Exam blueprint"),
            "total_marks": sum(s["attempt"] * s["marks"] for s in blueprint["sections"]),
            "offered_marks": sum(s["count"] * s["marks"] for s in blueprint["sections"]),
            "complete": all(s["missing"] == 0 for s in ordered),
            "missing_questions": sum(s["missing"] for s in ordered), "sections": ordered}


def priority_questions(R: dict, pool: list[dict], limit: int = 20) -> list[dict]:
    """Take the best question from each ranked topic before adding a second question per topic."""
    by_topic = collections.defaultdict(list)
    for q in pool:
        by_topic[q["topic"]].append(q)
    for qs in by_topic.values():
        qs.sort(key=lambda q: (not bool(q["answer"]), -university.DEFAULT_MARKS.get(q["kind"], 1), -q["recency"]))
    out = []
    depth = 0
    while len(out) < limit:
        added = False
        for t in R["topics"]:
            qs = by_topic[t["topic"]]
            if depth < len(qs):
                out.append(qs[depth])
                added = True
                if len(out) == limit:
                    break
        if not added:
            break
        depth += 1
    return out


def _question(q: dict, label: str, answer: bool = False) -> str:
    h = f"<div class='q'><b>{e(label)}.</b> {e(q['text'])}"
    if q.get("options"):
        h += "<ol type='A'>" + "".join(f"<li>{e(str(o))}</li>" for o in q["options"]) + "</ol>"
    if answer:
        h += (f"<div class='box small'><b>Answer:</b> {e(q['answer'])}</div>" if q.get("answer")
              else f"<div class='mono'>Check the source: {e(q['source'])}</div>")
    return h + "</div>"


def mock_document(R: dict, mock: dict) -> str:
    h = [f"<div class='mono'>{e(R['exam'].upper())}</div><h1>Predicted Mock Paper</h1>",
         f"<p>{e(mock['name'])} · <b>{mock['total_marks']:g} marks</b></p>"]
    if not mock["complete"]:
        h.append(f"<div class='box'>Incomplete mock: {mock['missing_questions']} question(s) could not be filled "
                 "from the supplied material. Add more past papers or study-bank questions.</div>")
    for s in mock["sections"]:
        choice = "All compulsory" if s["count"] == s["attempt"] else f"Attempt any {s['attempt']} of {s['count']}"
        h.append(f"<h2>{e(s['id'])}. {e(s['title'])}</h2><p class='small'>{choice} · "
                 f"{s['attempt']} × {s['marks']:g} = {s['attempt'] * s['marks']:g} marks</p>")
        for q in s["questions"]:
            h.append(_question(q, q["label"]))
    h.append("<div class='pb'></div><h1>Answers and sources</h1>")
    for s in mock["sections"]:
        h.append(f"<h2>{e(s['id'])}. {e(s['title'])}</h2>")
        for q in s["questions"]:
            answer = e(q["answer"]) if q["answer"] else "No answer supplied; consult the source."
            h.append(f"<div class='q'><b>{e(q['label'])}</b> · {e(q['topic'])}<br>{answer}"
                     f"<div class='mono'>{e(q['source'])}</div></div>")
    return _doc("".join(h))


def full_kit(R: dict, syllabus: dict, notes_dir: Path | None, charts: dict) -> str:
    from .build_kit import kit_html
    # The original kit stopped after 14 topics. Include every syllabus topic.
    doc = kit_html(R, charts, top_n=len(R["topics"]), notes_dir=notes_dir)
    cov = R["coverage"]
    extra = ["<div class='pb'></div><h1>Full-syllabus coverage</h1>",
             "<p>Study in priority order, but cover every topic in the current syllabus.</p>",
             "<table><tr><th>Unit</th><th>Topic</th><th>Past questions</th><th>Notes</th></tr>"]
    for r in cov["topics"]:
        extra.append(f"<tr><td>U{r['unit']}</td><td>{e(r['topic'])}</td><td>{r['past_questions']}</td>"
                     f"<td>{e(r['notes_status'])}</td></tr>")
    extra.append("</table>")
    descriptions = {t["name"]: t.get("description", "") for t in syllabus["topics"]}
    missing = [r for r in cov["topics"] if not r["has_notes"]]
    if missing:
        extra.append("<h2>Topics that still need notes</h2><ul>")
        for r in missing:
            extra.append(f"<li><b>{e(r['topic'])}</b>: {e(descriptions.get(r['topic'], ''))}</li>")
        extra.append("</ul>")
    if R.get("unit_marks"):
        papers = [p["label"] for p in R["papers"]]
        extra.append("<h2>Marks offered by unit</h2><p class='small'>Includes questions offered as internal choices.</p>"
                     "<table><tr><th>Unit</th>" + "".join(f"<th>{e(p)}</th>" for p in papers) + "</tr>")
        for u in R["unit_marks"]:
            extra.append(f"<tr><td>U{u['unit']} · {e(u['name'])}</td>" +
                         "".join(f"<td>{u['per_paper'].get(p, 0):g}</td>" for p in papers) + "</tr>")
        extra.append("</table>")
    if R.get("supplementary"):
        extra.append("<h2>Latest paper and teacher material</h2><p class='small'>Supplementary weighting: "
                     "60% latest past paper, 40% assignments and teacher question banks. "
                     "This is reported separately from the four-factor topic score.</p>"
                     "<table><tr><th>Unit</th><th>Latest paper</th><th>Teacher material</th><th>Blended</th></tr>")
        for u in R["supplementary"]["units"]:
            extra.append(f"<tr><td>U{u['unit']} · {e(u['name'])}</td><td>{u['latest_paper_share']:.0%}</td>"
                         f"<td>{u['supplementary_share']:.0%}</td><td>{u['blended_share']:.0%}</td></tr>")
        extra.append("</table>")
    if R.get("excluded_questions"):
        extra.append(f"<h2>Excluded from the current syllabus</h2><p>{len(R['excluded_questions'])} question(s) "
                     "were set aside because they matched the configured excluded topics.</p>")
    if R.get("blueprint"):
        b = R["blueprint"]
        extra.append(f"<h2>Current exam blueprint</h2><p>{e(b.get('name', 'Exam blueprint'))}</p>"
                     "<table><tr><th>Section</th><th>Type</th><th>Attempt</th><th>Marks</th></tr>")
        for s in b["sections"]:
            extra.append(f"<tr><td>{e(s['id'])}</td><td>{e(s['title'])}</td>"
                         f"<td>{s['attempt']} of {s['count']}</td><td>{s['attempt'] * s['marks']:g}</td></tr>")
        extra.append("</table>")

    total = sum(s["attempt"] * s["marks"] for s in R["blueprint"]["sections"]) if R.get("blueprint") else None
    old = f"{R['questions_per_paper'] * R['marks_per_question']:g}"
    top12 = round(sum(t["expected_marks_next"] for t in R["topics"][:12]), 1)
    offered = R.get("offered_marks", 0)
    doc = doc.replace(
        f"The top 12 topics cover about <b>{top12} of {old}</b> expected marks.",
        f"The top 12 topics account for about <b>{top12:g} of {offered:g}</b> expected marks offered, including internal choices.")
    doc = doc.replace("<th>Expect</th><th>Typical format</th>", "<th>Expected marks offered</th><th>Typical format</th>")
    doc = re.sub(r"<td>~([\d.]+) Q</td>", lambda m: f"<td>~{m.group(1)} questions</td>", doc)
    if total is not None:
        extra.append(f"<p class='small'>The student attempts {total:g} marks in the current blueprint.</p>")
    return doc.replace("</body>", "".join(extra) + "</body>")


def build_pack(R: dict, syllabus: dict, charts: dict, out_dir: Path, notes_dir: Path | None,
               bank: dict, make_pdfs: bool = True) -> dict[str, Path]:
    out_dir = Path(out_dir)
    pool = candidates(R, bank)
    priority = priority_questions(R, pool, 20)
    rapid = [q for q in pool if q["kind"] in ("vsa", "mcq")]
    mock = build_mock(R, R["blueprint"], pool)
    data = {"priority_questions": priority, "rapid_revision": rapid, "mock": mock,
            "formulas": bank["formulas"]}
    pack_path = out_dir / "study_pack.json"
    pack_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    files = {"study_pack_data": pack_path}
    if not make_pdfs:
        return files

    head = f"<div class='mono'>{e(R['exam'].upper())}</div>"
    p = [head, f"<h1>{len(priority)} Priority Questions</h1>",
         "<p>Ranked by past-paper evidence, with one question per topic before repeating a topic.</p>"]
    for i, q in enumerate(priority, 1):
        p.append(_question(q, str(i), answer=True))

    r = [head, "<h1>Rapid Revision Bank</h1>"]
    for kind, title in (("vsa", "Very short answers"), ("mcq", "Multiple choice questions")):
        r.append(f"<h2>{title}</h2>")
        selected = [q for q in rapid if q["kind"] == kind][:30]
        if not selected:
            r.append("<p>No questions of this type were found in the supplied material.</p>")
        for i, q in enumerate(selected, 1):
            r.append(_question(q, str(i), answer=True))

    docs = {
        "prep_kit": ("Prep_Kit", full_kit(R, syllabus, notes_dir, charts)),
        "mock_paper": ("Mock_Paper", mock_document(R, mock)),
        "priority_questions": ("Priority_Questions", _doc("".join(p))),
        "rapid_revision": ("Rapid_Revision", _doc("".join(r))),
    }
    if bank["formulas"]:
        f = [head, "<h1>Formula and Revision Sheet</h1>"]
        units = {t["name"]: t["unit"] for t in syllabus["topics"]}
        grouped = collections.defaultdict(list)
        for item in bank["formulas"]:
            grouped[units.get(item["topic"], 0)].append(item)
        for u in sorted(grouped, key=lambda x: (x == 0, x)):
            title = syllabus["units"].get(str(u), "Other")
            f.append(f"<h2>{'Unit ' + str(u) + ' · ' if u else ''}{e(title)}</h2>"
                     "<table><tr><th>Topic</th><th>Formula</th><th>Notes and common mistakes</th></tr>")
            for item in grouped[u]:
                note = " ".join(str(item.get(k, "")) for k in ("explanation", "trap")).strip()
                f.append(f"<tr><td>{e(item['topic'])}</td><td><b>{e(item['formula'])}</b></td><td>{e(note)}</td></tr>")
            f.append("</table>")
        docs["formula_sheet"] = ("Formula_Sheet", _doc("".join(f)))

    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    for key, (name, doc) in docs.items():
        (out_dir / "html" / f"{name}.html").write_text(doc)
        files[key] = html_to_pdf(doc, out_dir / f"{name}.pdf")
    return files
