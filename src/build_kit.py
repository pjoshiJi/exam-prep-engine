"""Step 5: build the Prep Kit PDF and the Predicted Mock Paper PDF (HTML -> headless Chromium).

Prep Kit: study order, the three charts, format shifts, near-repeats, one page of evidence per
high-priority topic (score breakdown, paper-by-paper counts, real past questions), optional
hand-written notes per topic, and a one-page last-night sheet.

Mock Paper: a full-length paper assembled from real past questions, allocated to topics in
proportion to each topic's expected share of the next paper, with a source key so every answer
can be checked against the official key for that paper.
"""
from __future__ import annotations

import base64
import html
import math
import re
from pathlib import Path

e = html.escape
CSS = """@page{size:A4;margin:18mm 17mm}
body{font-family:'IBM Plex Serif',Georgia,serif;color:#2d3142;font-size:10.4pt;line-height:1.5;margin:0}
h1,h2,h3,th,.sans{font-family:Geist,system-ui,sans-serif} h1{font-size:22pt;font-weight:600;margin:0 0 6pt}
h2{font-size:15pt;font-weight:600;margin:16pt 0 6pt;border-bottom:1px solid #d9d6cf;padding-bottom:3pt}
h3{font-size:11.5pt;font-weight:600;margin:10pt 0 3pt} .acc{color:#bf4520}
.mono{font-family:'Geist Mono',ui-monospace,monospace;font-size:8.4pt;color:#6b7080}
.pb{page-break-before:always} table{border-collapse:collapse;width:100%;font-size:9pt;margin:6pt 0}
th{text-align:left;border-bottom:1.2px solid #2d3142;padding:3pt 4pt;font-weight:600}
td{border-bottom:1px solid #e6e3dc;padding:3pt 4pt;vertical-align:top}
.box{border-left:3px solid #bf4520;padding:4pt 9pt;margin:6pt 0;background:#faf6f2}
.q{break-inside:avoid;margin:6pt 0} img{max-width:100%} .small{font-size:9pt}
.cover{height:250mm;display:flex;flex-direction:column;justify-content:space-between}"""


def _doc(body: str) -> str:
    return f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>"


def _img(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(Path(p).read_bytes()).decode()


def _notes_for(topic: str, notes_dir: Path | None) -> str:
    if not notes_dir:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    f = Path(notes_dir) / f"{slug}.md"
    if not f.exists():
        return ""
    paras = [p.strip() for p in f.read_text().split("\n\n") if p.strip()]
    return "<h3>Notes</h3>" + "".join(f"<p>{e(p)}</p>" for p in paras)


def kit_html(R: dict, charts: dict[str, Path], top_n: int = 14, notes_dir: Path | None = None) -> str:
    T, papers = R["topics"], R["papers"]
    mq = R["marks_per_question"]
    total = R["questions_per_paper"] * mq
    top = T[:top_n]
    top12 = round(sum(t["expected_marks_next"] for t in T[:12]), 1)
    k = [f"<div class='cover'><div><div class='mono'>{e(R['exam'].upper())}</div>"
         f"<h1 style='font-size:34pt;margin-top:40mm'>Exam Prep Kit</h1></div>"
         f"<div class='sans small'><b>Evidence</b> {len(papers)} past papers ({e(papers[0]['label'])} to {e(papers[-1]['label'])}) · "
         f"{R['n_questions']} parsed questions<br><b>Model</b> {e(R['model'])} + 4-factor Next-Exam Probability Model<br>"
         f"<b>Generated</b> {e(R['generated'][:10])}</div></div>"]
    k.append("<div class='pb'></div><h1>Study order</h1>"
             f"<p>The top 12 topics cover about <b>{top12} of {total:g}</b> expected marks. Work down this list; "
             "the probability column is the model score, expected marks is the blended historical share.</p>"
             "<table><tr><th>#</th><th>Topic</th><th>Unit</th><th>Probability</th><th>Expected marks</th><th>Seen in</th></tr>")
    for i, t in enumerate(T[:20]):
        seen = sum(1 for v in t["per_paper"].values() if v)
        k.append(f"<tr><td>{i + 1}</td><td><b>{e(t['topic'])}</b></td><td>U{t['unit']}</td><td>{t['probability']:.2f}</td>"
                 f"<td>{t['expected_marks_next']}</td><td>{seen}/{len(papers)} papers</td></tr>")
    k.append("</table><div class='box small'>P = 0.40 × frequency + 0.25 × marks share + 0.10 × syllabus coverage + "
             "0.25 × recency trend. All four factors are scaled to 0–1.</div>")
    for name, title in (("topic-probability", "Topic probability"), ("recurrence-matrix", "Recurrence matrix"),
                        ("study-roi-map", "Study ROI map")):
        if name in charts:
            k.append(f"<div class='pb'></div><h2>{title}</h2><img src='{_img(charts[name])}'>")
    fmts = sorted({f for v in R["formats_by_paper"].values() for f in v})
    k.append("<div class='pb'></div><h1>How the paper is changing</h1><table><tr><th>Paper</th>" +
             "".join(f"<th>{e(f)}</th>" for f in fmts) + "</tr>")
    for p in papers:
        row = R["formats_by_paper"].get(p["label"], {})
        k.append(f"<tr><td>{e(p['label'])}</td>" + "".join(f"<td>{row.get(f, 0)}</td>" for f in fmts) + "</tr>")
    k.append("</table>")
    if R["near_repeats"]:
        k.append(f"<h2>Near-repeats ({R['n_near_repeats']} pairs)</h2><p class='small'>Questions asked again almost word for word "
                 "in a later paper. Learn these cold.</p><table><tr><th>Papers</th><th>Similarity</th><th>Question</th></tr>")
        for r in R["near_repeats"][:12]:
            k.append(f"<tr><td class='small'>{e(r['a'])}<br>{e(r['b'])}</td><td>{r['cos']}</td><td class='small'>{e(r['text'])}</td></tr>")
        k.append("</table>")
    byt = {}
    for q in R["questions"]:
        byt.setdefault(q["topic"], []).append(q)
    for i, t in enumerate(top):
        c = t["components"]
        qs = sorted(byt.get(t["topic"], []), key=lambda q: -(q["topic_score"] or 0))
        picked, used = [], set()
        for q in qs:
            if q["paper"] not in used:
                picked.append(q); used.add(q["paper"])
            if len(picked) == 4:
                break
        mts = sorted({q["nearest_microtopic"] for q in qs if q.get("nearest_microtopic")})[:8]
        k.append(f"<div class='pb'></div><div class='mono'>PRIORITY {i + 1} · UNIT {t['unit']} · {e(t['unit_name'].upper())}</div>"
                 f"<h1>{e(t['topic'])}</h1><table><tr><th>Probability</th><th>Frequency</th><th>Marks share</th><th>Coverage</th>"
                 f"<th>Recency</th><th>Expected marks</th></tr><tr><td><b class='acc'>{t['probability']:.2f}</b></td>"
                 f"<td>{c['frequency']}</td><td>{c['marks_share']}</td><td>{c['syllabus_coverage']}</td><td>{c['recency_trend']}</td>"
                 f"<td>{t['expected_marks_next']}</td></tr></table><h3>Paper by paper</h3><p class='small'>" +
                 " · ".join(f"{e(l.split(' (')[0])}: <b>{v}</b>" for l, v in t["per_paper"].items()) + "</p>")
        if mts:
            k.append("<h3>Sub-topics the questions landed on</h3><p class='small'>" + "; ".join(e(m) for m in mts) + "</p>")
        k.append(_notes_for(t["topic"], notes_dir))
        if picked:
            k.append("<h3>Real past questions</h3>")
            for q in picked:
                k.append(f"<div class='q small'><span class='mono'>{e(q['label'])} · Q{q['pos']} · {e(q['qtype'])}</span><br>{e(q['text'][:700])}</div>")
    k.append("<div class='pb'></div><h1>Last-night sheet</h1><table><tr><th>#</th><th>Topic</th><th>Expect</th><th>Typical format</th></tr>")
    for i, t in enumerate(T[:20]):
        fm = {}
        for q in byt.get(t["topic"], []):
            fm[q["qtype"]] = fm.get(q["qtype"], 0) + 1
        top_fmt = max(fm, key=fm.get) if fm else "-"
        k.append(f"<tr><td>{i + 1}</td><td>{e(t['topic'])}</td><td>~{t['expected_questions_next']} Q</td><td>{e(top_fmt)}</td></tr>")
    k.append("</table>")
    return _doc("".join(k))


def mock_html(R: dict) -> str:
    n = R["questions_per_paper"]
    T = [t for t in R["topics"] if t["expected_questions_next"] > 0]
    weight = sum(t["expected_questions_next"] for t in T) or 1
    alloc = {t["topic"]: t["expected_questions_next"] * n / weight for t in T}
    counts = {k: math.floor(v) for k, v in alloc.items()}
    for k in sorted(alloc, key=lambda k: -(alloc[k] - counts[k]))[: n - sum(counts.values())]:
        counts[k] += 1
    order = {p["label"]: i for i, p in enumerate(R["papers"])}
    byt = {}
    for q in R["questions"]:
        if len(q["text"]) > 40:
            byt.setdefault(q["topic"], []).append(q)
    chosen = []
    for t in T:
        pool = sorted(byt.get(t["topic"], []), key=lambda q: (-order.get(q["label"], 0), -(q["topic_score"] or 0)))
        seen = set()
        for q in pool:
            key = q["text"][:80].lower()
            if key in seen:
                continue
            seen.add(key)
            chosen.append((t["topic"], q))
            if sum(1 for c in chosen if c[0] == t["topic"]) >= counts.get(t["topic"], 0):
                break
    body = [f"<div class='mono'>{e(R['exam'].upper())}</div><h1>Predicted Mock Paper</h1>"
            f"<p class='small'>{len(chosen)} questions · {R['marks_per_question']:g} marks each · assembled from real past questions "
            "in proportion to each topic's predicted share of the next paper.</p>"]
    for i, (_, q) in enumerate(chosen, 1):
        body.append(f"<div class='q'><b>{i}.</b> {e(q['text'][:900])}</div>")
    body.append("<div class='pb'></div><h1>Source key</h1><p class='small'>Check each answer against the official answer key of the "
                "source paper. The engine does not invent answers.</p><table><tr><th>#</th><th>Topic</th><th>Source paper</th><th>Q</th></tr>")
    for i, (topic, q) in enumerate(chosen, 1):
        body.append(f"<tr><td>{i}</td><td>{e(topic)}</td><td>{e(q['label'])}</td><td>{q['pos']}</td></tr>")
    body.append("</table>")
    return _doc("".join(body))


def html_to_pdf(doc: str, out_pdf: Path) -> Path:
    from playwright.sync_api import sync_playwright
    from .charts import launch_browser
    with sync_playwright() as p:
        b = launch_browser(p)
        pg = b.new_page()
        pg.set_content(doc, wait_until="load")
        pg.pdf(path=str(out_pdf), format="A4", print_background=True)
        b.close()
    return Path(out_pdf)


def build_all(R: dict, charts: dict[str, Path], out_dir: Path, notes_dir: Path | None = None) -> dict[str, Path]:
    out_dir = Path(out_dir)
    kit, mock = kit_html(R, charts, notes_dir=notes_dir), mock_html(R)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    (out_dir / "html" / "Prep_Kit.html").write_text(kit)
    (out_dir / "html" / "Mock_Paper.html").write_text(mock)
    return {"prep_kit": html_to_pdf(kit, out_dir / "Prep_Kit.pdf"), "mock_paper": html_to_pdf(mock, out_dir / "Mock_Paper.pdf")}
