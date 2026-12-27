"""Step 4: editorial charts (inline SVG in HTML, rendered to PNG with Playwright/Chromium).

Style: warm paper, one ink, one accent used only on the top-2 topics, no shadows or gradients.
Charts: topic probability ranking, paper x topic recurrence matrix, study-ROI quadrant.
"""
from __future__ import annotations

import html
from pathlib import Path

INK, MUT, RULE, ACC, PAPER = "#2d3142", "#6b7080", "#d9d6cf", "#bf4520", "#fbfaf7"
CSS = (f"body{{margin:0;background:{PAPER};font-family:Geist,system-ui,sans-serif;color:{INK}}} .w{{padding:28px 36px}} "
       f"h1{{font-family:'IBM Plex Serif',Georgia,serif;font-weight:500;font-size:26px;margin:0 0 4px}} "
       f".s{{font-family:'Geist Mono',ui-monospace,monospace;font-size:12px;color:{MUT};margin-bottom:14px}} "
       f"text{{font-family:Geist,system-ui,sans-serif}} .m{{font-family:'Geist Mono',ui-monospace,monospace}}")
e = html.escape


def _page(title: str, sub: str, svg: str, w: int) -> str:
    return (f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body><div class='w' style='width:{w}px'>"
            f"<h1>{e(title)}</h1><div class='s'>{e(sub)}</div>{svg}</div></body></html>")


def topic_probability(R: dict, n: int = 16) -> str:
    top = R["topics"][:n]
    W, rh, x0, bw = 1000, 30, 330, 430
    H = len(top) * rh + 60
    mx_marks = max(1, max(t["expected_marks_next"] for t in top))
    scale = 150 / mx_marks
    s = [f"<svg role='img' aria-labelledby='tp-title tp-desc' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>"
         "<title id='tp-title'>Topic probability ranking</title><desc id='tp-desc'>Top topics by Next-Exam Probability "
         "Score with expected marks.</desc>",
         f"<text x='{x0}' y='14' font-size='11' class='m' fill='{MUT}'>NEXT-EXAM PROBABILITY SCORE (0–1)</text>"
         f"<text x='{x0 + bw + 40}' y='14' font-size='11' class='m' fill='{MUT}'>EXPECTED MARKS</text>"]
    for i, t in enumerate(top):
        y = 30 + i * rh
        c, op = (ACC, "1") if i < 2 else (INK, "0.78")
        s.append(f"<text x='{x0 - 12}' y='{y + 15}' font-size='13.5' text-anchor='end' font-weight='{600 if i < 2 else 500}' "
                 f"fill='{INK}'>{e(t['topic'])}</text><text x='8' y='{y + 15}' font-size='11' class='m' fill='{MUT}'>U{t['unit']}</text>"
                 f"<rect x='{x0}' y='{y + 3}' width='{bw * t['probability']:.1f}' height='16' fill='{c}' opacity='{op}'/>"
                 f"<text x='{x0 + bw * t['probability'] + 6:.1f}' y='{y + 15}' font-size='12' class='m'>{t['probability']:.2f}</text>"
                 f"<rect x='{x0 + bw + 40}' y='{y + 3}' width='{t['expected_marks_next'] * scale:.1f}' height='16' fill='{MUT}' opacity='0.45'/>"
                 f"<text x='{x0 + bw + 46 + t['expected_marks_next'] * scale:.1f}' y='{y + 15}' font-size='12' class='m'>{t['expected_marks_next']}</text>")
    s.append("</svg>")
    sub = f"{R['exam']} · {len(R['papers'])} papers · {R['n_questions']} parsed questions · {R['model'].split('/')[-1]} mapping"
    return _page("Which topics are most likely next", sub, "".join(s), W)


def recurrence_matrix(R: dict, n: int = 20) -> str:
    T = R["topics"][:n]
    labels = [p["label"] for p in R["papers"]]
    short = [l.split(" (")[0].replace(" cycle", "")[:12] for l in labels]
    cw, x0, rh = 78, 320, 24
    W, H = x0 + cw * len(labels) + 120, 60 + rh * len(T) + 20
    mx = max(1, max(max(t["per_paper"].values() or [0]) for t in T))
    s = [f"<svg role='img' aria-labelledby='rm-title rm-desc' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>"
         "<title id='rm-title'>Paper by topic recurrence matrix</title><desc id='rm-desc'>Question counts per topic in "
         "each paper.</desc>"]
    for j, l in enumerate(short):
        s.append(f"<text x='{x0 + j * cw + cw / 2}' y='40' font-size='11' text-anchor='middle' class='m' fill='{MUT}'>{e(l)}</text>")
    s.append(f"<text x='{x0 + len(labels) * cw + 50}' y='40' font-size='11' text-anchor='middle' class='m' fill='{ACC}'>NEXT P</text>")
    for i, t in enumerate(T):
        y = 50 + i * rh
        s.append(f"<text x='{x0 - 10}' y='{y + 16}' font-size='12.5' text-anchor='end'>{e(t['topic'])}</text>")
        for j, l in enumerate(labels):
            v = t["per_paper"].get(l, 0)
            a = 0.08 + 0.85 * v / mx if v else 0
            s.append(f"<rect x='{x0 + j * cw + 2}' y='{y + 2}' width='{cw - 4}' height='{rh - 4}' fill='{INK}' fill-opacity='{a:.2f}' "
                     f"stroke='{RULE}' stroke-width='0.5'/><text x='{x0 + j * cw + cw / 2}' y='{y + 16}' font-size='11.5' "
                     f"text-anchor='middle' class='m' fill='{'#fff' if a > 0.5 else INK}'>{v if v else '·'}</text>")
        s.append(f"<text x='{x0 + len(labels) * cw + 50}' y='{y + 16}' font-size='12' text-anchor='middle' class='m' "
                 f"fill='{ACC if i < 2 else INK}' font-weight='{600 if i < 2 else 400}'>{t['probability']:.2f}</text>")
    s.append("</svg>")
    return _page("What appeared where, and what comes next",
                 "Cell = questions mapped to the topic in that paper · darker = more · NEXT P = probability score", "".join(s), W)


def study_roi(R: dict) -> str:
    T = R["topics"]
    W, H, L, Tp, Wd, Hd = 1120, 600, 70, 30, 700, 500
    ps = [t["probability"] for t in T]
    ms = [t["expected_marks_next"] for t in T]
    pmin, pmax, mmax = min(ps) - 0.02, max(ps) + 0.02, max(ms) + 1
    X = lambda p: L + (p - pmin) / (pmax - pmin) * Wd
    Y = lambda m: Tp + Hd - (m / mmax) * Hd
    pm, mm = sorted(ps)[len(ps) // 2], sorted(ms)[len(ms) // 2]
    s = [f"<svg role='img' aria-labelledby='sq-title sq-desc' width='{W}' height='{H + 40}' viewBox='0 0 {W} {H + 40}'>"
         "<title id='sq-title'>Study priority quadrant</title><desc id='sq-desc'>Topics placed by probability and expected "
         "marks; top right is master first.</desc>",
         f"<rect x='{L}' y='{Tp}' width='{Wd}' height='{Hd}' fill='none' stroke='{RULE}'/>"
         f"<line x1='{X(pm)}' y1='{Tp}' x2='{X(pm)}' y2='{Tp + Hd}' stroke='{MUT}' stroke-dasharray='5,4'/>"
         f"<line x1='{L}' y1='{Y(mm)}' x2='{L + Wd}' y2='{Y(mm)}' stroke='{MUT}' stroke-dasharray='5,4'/>"]
    for txt, x, y, c in [("MASTER FIRST", L + Wd - 8, Tp + 18, ACC), ("QUICK WINS", L + 8, Tp + 18, MUT),
                         ("STEADY SCORERS", L + Wd - 8, Tp + Hd - 10, MUT), ("LAST PASS", L + 8, Tp + Hd - 10, MUT)]:
        s.append(f"<text x='{x}' y='{y}' font-size='11' class='m' fill='{c}' text-anchor='{'end' if x > L + 100 else 'start'}' "
                 f"letter-spacing='1'>{txt}</text>")
    for i, t in enumerate(T):
        x, y = X(t["probability"]), Y(t["expected_marks_next"])
        hi = t["probability"] >= pm and t["expected_marks_next"] >= mm
        s.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{5 if hi else 3.5}' fill='{ACC if i < 2 else (INK if hi else MUT)}'/>")
        if i < 12:
            s.append(f"<text x='{x - 9:.1f}' y='{y + 4 - (8 if i % 2 else -6):.1f}' font-size='10' class='m' text-anchor='end' "
                     f"fill='{ACC if i < 2 else INK}'>{i + 1}</text>")
    for i, t in enumerate(T[:12]):
        s.append(f"<text x='{L + Wd + 24}' y='{Tp + 16 + i * 22}' font-size='12' fill='{ACC if i < 2 else INK}'>"
                 f"<tspan class='m' font-size='10.5'>{i + 1:>2}</tspan>  {e(t['topic'])}</text>")
    s.append(f"<text x='{L + Wd / 2}' y='{Tp + Hd + 34}' font-size='11' class='m' text-anchor='middle' fill='{MUT}'>"
             f"NEXT-EXAM PROBABILITY SCORE →</text><text x='22' y='{Tp + Hd / 2}' font-size='11' class='m' fill='{MUT}' "
             f"text-anchor='middle' transform='rotate(-90 22 {Tp + Hd / 2})'>EXPECTED MARKS →</text></svg>")
    return _page("Where your study hours pay most",
                 "Each dot is a topic · dashed lines = medians · top-right = highest probability and marks", "".join(s), W)


CHARTS = {"topic-probability": topic_probability, "recurrence-matrix": recurrence_matrix, "study-roi-map": study_roi}


def launch_browser(p):
    import shutil
    for exe in (None, shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        try:
            return p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception:
            continue
    raise RuntimeError("No Chromium found. Run: python -m playwright install chromium")


def render_charts(R: dict, out_dir: Path) -> dict[str, Path]:
    from playwright.sync_api import sync_playwright
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    with sync_playwright() as p:
        b = launch_browser(p)
        pg = b.new_page(device_scale_factor=2)
        for name, fn in CHARTS.items():
            doc = fn(R)
            (out_dir / f"{name}.html").write_text(doc)
            pg.set_content(doc)
            pg.wait_for_timeout(250)
            pg.locator(".w").screenshot(path=str(out_dir / f"{name}.png"))
            paths[name] = out_dir / f"{name}.png"
        b.close()
    return paths
