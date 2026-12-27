"""Step 3: map every question to the syllabus and score what is likely to come next.

1. Embed questions, syllabus topics and (optional) micro-topics with the HuggingFace model
   ``sentence-transformers/all-MiniLM-L6-v2`` (384-d, normalised, CPU friendly).
2. Optional section filter: questions closer to an ``other_sections`` unit (e.g. a general
   paper) than to any subject topic are set aside.
3. Dual verification for every question:
   * unit vote  - k-nearest micro-topics vote for a unit (similarity weighted);
   * topic pick - cosine to each topic + keyword hits (capped) + a small bonus when the topic
     sits in the voted unit. ``kw_verified`` records whether a topic keyword literally appears.
4. Next-Exam Probability Model per topic:
       P = 0.40*frequency + 0.25*marks_share + 0.10*syllabus_coverage + 0.25*recency_trend
5. Near-repeat detector (cross-paper cosine > threshold), question archetype clustering and
   format-shift tracking.
"""
from __future__ import annotations

import collections
import datetime
import json
import re
from pathlib import Path

import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
WEIGHTS = {"frequency": 0.40, "marks_share": 0.25, "syllabus_coverage": 0.10, "recency_trend": 0.25}

BOILERPLATE = re.compile(
    r"(Match (the )?List[- ]?I with List[- ]?II|LIST ?I+|Choose the (most )?(correct|appropriate) answer from the "
    r"options given below:?|Minimum Instruction Time : ?\d*|Given below are two statements:?|In the light of the "
    r"above statements,?|One is labelled as Assertion A and the other is labelled as Reason R)", re.I)


class Embedder:
    def __init__(self, model_name: str = MODEL, device: str = "cpu"):
        from sentence_transformers import SentenceTransformer
        self.name = model_name
        self.m = SentenceTransformer(model_name, device=device)

    def __call__(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        return self.m.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)


def load_microtopics(syllabus: dict, root: Path) -> list[dict]:
    """Micro-topics: [{"unit": int, "title": str, "text": str}]. Inline list or a JSON file path."""
    mts = syllabus.get("microtopics") or []
    f = syllabus.get("microtopics_file")
    if not mts and f:
        p = Path(f) if Path(f).is_absolute() else root / f
        if p.exists():
            mts = json.loads(p.read_text())
    return mts


def kw_hits(text: str, kws: list[str]) -> int:
    tl = text.lower()
    return sum(1 for k in kws if k.lower() in tl)


def phrase_in(text: str, phrase: str) -> bool:
    """Whole-word or whole-phrase match, allowing a simple plural."""
    return bool(re.search(r"(?<!\w)" + re.escape(phrase.lower()) + r"(?:s|es)?(?!\w)", text.lower()))


def analyse(questions: list[dict], papers: list[dict], syllabus: dict, root: Path, embedder: Embedder | None = None,
            repeat_threshold: float = 0.86, n_archetypes: int = 40, log=print) -> dict:
    emb = embedder or Embedder(syllabus.get("model", MODEL))
    topics = syllabus["topics"]
    units = {int(k): v for k, v in syllabus["units"].items()}
    marks_q = float(syllabus.get("marks_per_question", 1))
    n_per_paper = int(syllabus.get("questions_per_paper", 100))

    Q = [q for q in questions if q["usable"] and q["section"] == "subject"]
    for q in Q:
        q["clean"] = BOILERPLATE.sub(" ", q["text"])
    log(f"Embedding {len(Q)} questions with {emb.name}")
    qe = emb([q["clean"][:600] for q in Q])
    te = emb([f"{t['name']}: {t.get('description', '')}" for t in topics])

    # optional section filter (semantic): drop questions that belong to another paper/section
    other = [u for s in syllabus.get("other_sections", []) for u in s.get("units", [])]
    n_other = 0
    if other:
        oe = emb([f"{u['name']}: {u.get('description', '')}" for u in other])
        keep = (qe @ te.T).max(1) >= (qe @ oe.T).max(1)
        n_other = int((~keep).sum())
        for q, k in zip(Q, keep):
            if not k:
                q["section"] = "other"
        Q = [q for q, k in zip(Q, keep) if k]
        qe = qe[keep]
        log(f"  set aside {n_other} questions that match other sections")

    weighted = bool(syllabus.get("weighted_marks", False))
    excluded = []
    excluded_terms = syllabus.get("excluded_topics", [])
    if excluded_terms:
        kept = []
        for i, q in enumerate(Q):
            hits = [term for term in excluded_terms if phrase_in(q["clean"], term)]
            # A current-syllabus keyword takes precedence over an ambiguous excluded term.
            current = any(phrase_in(q["clean"], k) for t in topics for k in t.get("keywords", []))
            if hits and not current:
                q["section"] = "out_of_syllabus"
                excluded.append({"paper": q["label"], "text": q["text"], "matched_terms": hits})
            else:
                kept.append(i)
        Q = [Q[i] for i in kept]
        qe = qe[kept]
        log(f"  set aside {len(excluded)} questions outside the current syllabus")
    if not Q:
        raise RuntimeError("No questions remain after syllabus filtering.")

    mts = load_microtopics(syllabus, root)
    if mts:
        mte = emb([f"{m['title']}. {m.get('text', '')[:400]}" for m in mts])
        mtu = np.array([int(m["unit"]) for m in mts])
        S = qe @ mte.T
        topk = np.argsort(-S, axis=1)[:, :7]
        mt_topic = np.argmax(mte @ te.T, axis=1)
        density = collections.Counter(mt_topic.tolist())
        coverage_raw = [density.get(i, 0) for i in range(len(topics))]
        log(f"  unit vote over {len(mts)} micro-topics")
    else:
        coverage_raw = [len(t.get("keywords", [])) + len(t.get("description", "").split()) / 5 for t in topics]

    for i, q in enumerate(Q):
        st = qe[i] @ te.T
        kw = np.array([kw_hits(q["clean"], t.get("keywords", [])) for t in topics])
        bonus = np.zeros(len(topics))
        if mts:
            votes = collections.Counter()
            for j in topk[i]:
                votes[int(mtu[j])] += float(S[i, j])
            q["unit_vote"] = votes.most_common(1)[0][0]
            q["nearest_microtopic"] = mts[topk[i][0]]["title"]
            bonus = np.array([0.05 if t["unit"] == q["unit_vote"] else 0 for t in topics])
        score = st + 0.06 * np.minimum(kw, 3) + bonus
        b = int(np.argmax(score))
        q.update(topic=topics[b]["name"], unit=topics[b]["unit"], topic_cos=round(float(st[b]), 3),
                 topic_score=round(float(score[b]), 3), kw_verified=bool(kw[b] > 0))

    papers = sorted([p for p in papers if any(q["paper"] == p["file"] for q in Q)], key=lambda p: p["date"])
    pids = [p["file"] for p in papers]
    plabel = {p["file"]: p["label"] for p in papers}
    npap = max(1, len(pids))
    per_paper_total = [max(1, sum(1 for q in Q if q["paper"] == p)) for p in pids]

    # archetypes (recurring question families)
    archetypes = []
    if len(Q) > n_archetypes:
        from sklearn.cluster import AgglomerativeClustering
        cl = AgglomerativeClustering(n_clusters=n_archetypes, metric="cosine", linkage="average").fit(qe)
        for c in range(n_archetypes):
            idx = np.where(cl.labels_ == c)[0]
            if len(idx) < 3:
                continue
            rep = idx[np.argmax(qe[idx] @ qe[idx].mean(0))]
            ps = sorted({Q[i]["paper"] for i in idx}, key=pids.index)
            archetypes.append({"size": int(len(idx)), "papers": len(ps), "paper_labels": [plabel[p] for p in ps],
                               "topic": collections.Counter(Q[i]["topic"] for i in idx).most_common(1)[0][0],
                               "representative": Q[rep]["text"][:300]})
        archetypes.sort(key=lambda a: (-a["papers"], -a["size"]))

    # near-repeats across papers
    sim = qe @ qe.T
    repeats = []
    for i, j in zip(*np.where(np.triu(sim, 1) > repeat_threshold)):
        if Q[i]["paper"] != Q[j]["paper"]:
            repeats.append({"a": Q[i]["label"], "b": Q[j]["label"], "cos": round(float(sim[i, j]), 3),
                            "topic": Q[i]["topic"], "text": Q[i]["text"][:220]})
    repeats.sort(key=lambda r: -r["cos"])

    if syllabus.get("deduplicate_repeats", False):
        unique, seen = [], set()
        for r in repeats:
            key = (re.sub(r"\s+", " ", r["text"]).strip().lower(), r["topic"])
            if key not in seen:
                seen.add(key)
                unique.append(r)
        repeats = unique

    # Next-Exam Probability Model
    stats = []
    for ti, t in enumerate(topics):
        per = [sum(1 for q in Q if q["paper"] == p and q["topic"] == t["name"]) for p in pids]
        share = [per[k] / per_paper_total[k] for k in range(npap)]
        if weighted:
            marked = [sum(float(q.get("marks", marks_q)) for q in Q if q["paper"] == p and q["topic"] == t["name"]) for p in pids]
            totals = [sum(float(q.get("marks", marks_q)) for q in Q if q["paper"] == p) or 1 for p in pids]
            share = [marked[k] / totals[k] for k in range(npap)]
        gap = next((k for k, x in enumerate(reversed(per)) if x > 0), npap)
        stats.append({"topic": t["name"], "unit": t["unit"], "unit_name": units.get(t["unit"], str(t["unit"])),
                      "per_paper": dict(zip([plabel[p] for p in pids], per)), "total_q": sum(per),
                      "avg_marks_per_paper": round((sum(marked) if weighted else marks_q * sum(per)) / npap, 2),
                      "appear_rate": round(sum(1 for x in per if x) / npap, 3),
                      "recent_share": round(float(np.mean(share[-3:])) if share else 0, 4),
                      "overall_share": round(float(np.mean(share)) if share else 0, 4),
                      "coverage_raw": coverage_raw[ti], "gap_since_last": int(gap)})
    mx_marks = max(1e-6, max(s["avg_marks_per_paper"] for s in stats))
    mx_cov = max(1e-6, max(s["coverage_raw"] for s in stats))
    for s in stats:
        trend = min(1.0, s["recent_share"] / max(1e-6, s["overall_share"]) / 1.5) if s["overall_share"] > 0 else 0
        gap_score = 1 if s["gap_since_last"] == 0 else 0.5 if s["gap_since_last"] == 1 else 0.2
        c = {"frequency": s["appear_rate"], "marks_share": round(s["avg_marks_per_paper"] / mx_marks, 3),
             "syllabus_coverage": round(s["coverage_raw"] / mx_cov, 3), "recency_trend": round(0.5 * trend + 0.5 * gap_score, 3)}
        s["components"] = c
        s["probability"] = round(sum(WEIGHTS[k] * c[k] for k in WEIGHTS), 3)
        blend = 0.5 * s["overall_share"] + 0.5 * s["recent_share"]
        s["expected_questions_next"] = round(n_per_paper * blend, 1)
        s["expected_marks_next"] = round(n_per_paper * marks_q * blend, 1)
    if weighted:
        # Expected marks are shares of all marks printed on a paper, including internal choices.
        offered = float(syllabus.get("offered_marks", 0)) or float(np.mean([
            sum(float(q.get("marks", marks_q)) for q in Q if q["paper"] == p) for p in pids]))
        for s in stats:
            blend = 0.5 * s["overall_share"] + 0.5 * s["recent_share"]
            qs = [q for q in Q if q["topic"] == s["topic"]]
            avg = sum(float(q.get("marks", marks_q)) for q in qs) / len(qs) if qs else marks_q
            s["expected_marks_next"] = round(offered * blend, 1)
            s["expected_questions_next"] = round(offered * blend / avg, 1) if avg else 0

    stats.sort(key=lambda s: -s["probability"])

    unit_rows = [{"unit": u, "name": n, "per_paper": {plabel[p]: sum(1 for q in Q if q["paper"] == p and q["unit"] == u) for p in pids}}
                 for u, n in units.items()]
    formats = {plabel[p]: dict(collections.Counter(q["qtype"] for q in Q if q["paper"] == p)) for p in pids}

    out = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "exam": syllabus.get("exam", ""),
           "paper": syllabus.get("paper", ""), "model": emb.name, "weights": WEIGHTS,
           "marks_per_question": marks_q, "questions_per_paper": n_per_paper,
           "n_questions": len(Q), "n_other_section": n_other,
           "papers": [{**p, "questions": sum(1 for q in Q if q["paper"] == p["file"])} for p in papers],
           "unit_vote_agreement": round(float(np.mean([q["unit"] == q.get("unit_vote") for q in Q])), 3) if mts and Q else None,
           "kw_verified_share": round(float(np.mean([q["kw_verified"] for q in Q])), 3) if Q else None,
           "topics": stats, "units": unit_rows, "formats_by_paper": formats, "archetypes": archetypes[:25],
           "near_repeats": repeats[:40], "n_near_repeats": len(repeats),
           "questions": [{k: q.get(k) for k in ("paper", "label", "pos", "text", "unit", "topic", "topic_cos", "topic_score",
                                                 "kw_verified", "qtype", "nearest_microtopic", "unit_vote")} for q in Q]}
    if weighted:
        out["weighted_marks"] = True
        out["offered_marks"] = round(offered, 1)
        out["unit_marks"] = [
            {"unit": u, "name": n, "per_paper": {
                plabel[p]: round(sum(float(q.get("marks", marks_q)) for q in Q
                                     if q["paper"] == p and q["unit"] == u), 2) for p in pids}}
            for u, n in units.items()]
    if syllabus.get("pipeline") == "v2":
        for saved, q in zip(out["questions"], Q):
            saved.update(marks=float(q.get("marks", marks_q)), kind=q.get("kind", "short"),
                         qid=q.get("qid", f"Q{q['pos']}"))
        out["pipeline"] = "v2"
        out["excluded_questions"] = excluded
        out["n_excluded"] = len(excluded)
    return out
