import copy
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

import evaluate
from src import extract, parse_questions, pipeline, predict, study_pack, university

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "synthetic"


class FakeEmbedder:
    """Deterministic bag-of-words embedder so tests run without downloading a model."""
    name = "test/bag-of-words"

    def __call__(self, texts):
        import re
        import zlib
        out = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in re.findall(r"[a-z]+", text.lower()):
                out[i, zlib.crc32(word.encode()) % 384] += 1
            n = np.linalg.norm(out[i])
            if n:
                out[i] /= n
        return out


def load(path):
    return json.loads(Path(path).read_text())


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.syllabus = load(ROOT / "config" / "university_data_structures.json")

    def parse(self, text):
        qs, _ = university.parse_university("paper", text, {"label": "Paper", "date": "2025-01-01"}, self.syllabus)
        return qs

    def test_mixed_paper_preserves_short_questions_and_marks(self):
        qs = self.parse((DEMO / "papers" / "Paper_2024.txt").read_text())
        self.assertEqual(len(qs), 26)
        self.assertEqual(qs[0]["text"], "Define a linked list.")
        self.assertTrue(qs[0]["usable"])
        self.assertEqual(sum(q["marks"] for q in qs), 81)
        self.assertEqual([q["kind"] for q in qs].count("mcq"), 6)
        self.assertIn("D. Queue", qs[6]["text"])

    def test_inline_subparts_and_individual_marks(self):
        qs = self.parse("1. (a) Define a stack. [1 mark]\n(b) Explain merge sort. [6 marks]\n")
        self.assertEqual([q["qid"] for q in qs], ["Q1(a)", "Q1(b)"])
        self.assertEqual([q["marks"] for q in qs], [1, 6])

    def test_roman_options_and_options_marker(self):
        qs = self.parse(
            "1. Attempt all questions. (1 Marks each)\n"
            "(a) Which structure is LIFO?\n i) Stack\n ii) Queue\n iii) Tree\n iv) Graph\n"
            "2. Which algorithm sorts data? Options: merge sort binary search BFS DFS\n")
        self.assertEqual(len(qs), 2)
        self.assertEqual([q["kind"] for q in qs], ["mcq", "mcq"])
        self.assertIn("iv) Graph", qs[0]["text"])

    def test_legacy_parser_still_works(self):
        text = "\n".join(f"{i}. Explain the operation of data structure number {i}." for i in range(1, 12))
        name, blocks = parse_questions.split_blocks(text)
        self.assertEqual(name, "dot_number")
        self.assertEqual(len(blocks), 11)


class ExtractionTests(unittest.TestCase):
    def test_docx_pptx_and_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            with zipfile.ZipFile(d / "a.docx", "w") as z:
                z.writestr("word/document.xml",
                           f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>1. Define a stack.</w:t></w:r></w:p>'
                           '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Topic</w:t></w:r></w:p></w:tc>'
                           '<w:tc><w:p><w:r><w:t>Marks</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
            a = "http://schemas.openxmlformats.org/drawingml/2006/main"
            with zipfile.ZipFile(d / "b.pptx", "w") as z:
                for n in (10, 2):
                    z.writestr(f"ppt/slides/slide{n}.xml", f'<root xmlns:a="{a}"><a:p><a:r><a:t>Slide {n}</a:t></a:r></a:p></root>')
            (d / "c.md").write_text("1. Define a queue.")
            out = extract.extract_all(d, d / "cache", extended=True, log=lambda *_: None)
            self.assertEqual(len(out), 3)
            self.assertIn("Topic | Marks", out[0].text)
            self.assertEqual(out[1].page_texts, ["Slide 2", "Slide 10"])
            self.assertEqual(out[2].text, "1. Define a queue.")

    def test_duplicate_stems_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "a.txt").write_text("one")
            (d / "a.md").write_text("two")
            with self.assertRaises(ValueError):
                extract.extract_all(d, d / "cache", extended=True, log=lambda *_: None)


class PipelineTests(unittest.TestCase):
    def run_demo(self, out, **kwargs):
        with patch("src.charts.render_charts", return_value={}):
            return pipeline.run(DEMO / "papers", ROOT / "config" / "university_data_structures.json", out,
                                notes_dir=DEMO / "notes", supplementary=DEMO / "supplementary",
                                study_bank=DEMO / "study_bank.json", make_pdfs=False,
                                embedder=FakeEmbedder(), log=lambda *_: None, **kwargs)

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = self.run_demo(out)["results"]
            self.assertEqual(result["n_questions"], 52)
            self.assertEqual(result["offered_marks"], 81)
            self.assertEqual(result["supplementary"]["items"], 3)
            self.assertEqual(result["supplementary"]["excluded"], 1)
            self.assertEqual(result["coverage"]["topics_with_notes"], 8)
            pack = load(out / "study_pack.json")
            self.assertTrue(pack["mock"]["complete"])
            self.assertEqual(pack["mock"]["total_marks"], 60)
            texts = [q["text"] for s in pack["mock"]["sections"] for q in s["questions"]]
            self.assertEqual(len(texts), len(set(texts)))
            self.assertEqual(len(pack["priority_questions"]), 20)
            self.assertAlmostEqual(sum(t["avg_marks_per_paper"] for t in result["topics"]), 81, places=1)

    def test_exclusion_and_unseen_topic_coverage(self):
        syllabus = load(ROOT / "config" / "university_data_structures.json")
        syllabus["weighted_marks"] = True
        qs, _ = university.parse_university(
            "p", "1. Define a stack. [1 mark]\n2. Explain SQL join operations. [3 marks]",
            {"label": "P", "date": "2025"}, syllabus)
        r = predict.analyse(qs, [{"file": "p", "label": "P", "date": "2025"}], syllabus, ROOT,
                            embedder=FakeEmbedder(), log=lambda *_: None)
        self.assertEqual(r["n_excluded"], 1)
        self.assertEqual(r["n_questions"], 1)
        cov = study_pack.coverage_report(r, syllabus, None)
        self.assertEqual(len(cov["topics_without_past_questions"]), 7)
        self.assertEqual(len(cov["missing_notes"]), 8)
        doc = study_pack.full_kit(r | {"coverage": cov}, syllabus, None, {})
        for t in syllabus["topics"]:
            self.assertIn(study_pack.e(t["name"]), doc)

    def test_invalid_blueprint_and_missing_questions(self):
        bp = study_pack.load_blueprint(ROOT / "config" / "blueprints" / "university_60.json")
        bad = copy.deepcopy(bp)
        bad["total_marks"] = 100
        with self.assertRaises(ValueError):
            study_pack.load_blueprint(bad)
        mock = study_pack.build_mock({"topics": []}, bp, [])
        self.assertFalse(mock["complete"])
        self.assertEqual(mock["missing_questions"], 26)

    def test_pdf_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            r = self.run_demo(out)["results"]
            syllabus = load(ROOT / "config" / "university_data_structures.json")
            bank = study_pack.load_study_bank(DEMO / "study_bank.json")

            def fake_pdf(doc, path):
                Path(path).write_text(doc)
                return Path(path)

            with patch("src.study_pack.html_to_pdf", side_effect=fake_pdf):
                files = study_pack.build_pack(r, syllabus, {}, out, DEMO / "notes", bank)
            self.assertEqual(set(files), {"study_pack_data", "prep_kit", "mock_paper", "priority_questions",
                                          "rapid_revision", "formula_sheet"})


class EvaluationTests(unittest.TestCase):
    def test_recorded_software_engineering_benchmark(self):
        data = load(ROOT / "benchmarks" / "software_engineering_2026-12-24.json")
        r = evaluate.summarize(data)
        self.assertEqual((r["direct"], r["partial"], r["total_questions"]), (22, 4, 26))
        self.assertEqual((r["covered_marks"], r["attemptable_marks"]), (53, 60))
        summary = load(ROOT / "benchmarks" / "live_exams.json")
        papers = {p["exam"]: p for p in summary["papers"]}
        self.assertEqual(papers["Digital Productivity Tools"]["covered_questions"], 26)
        self.assertEqual(papers["Software Engineering"]["reported_covered_marks"], 54)

    def test_recorded_additional_live_exam_benchmarks(self):
        summary = load(ROOT / "benchmarks" / "live_exams.json")
        papers = {p["exam"]: p for p in summary["papers"]}
        self.assertEqual(len(papers), 4)
        expected = {
            "English Communication": ("english_communication_2026-12-22.json", (12, 2, 0, 14), (36, 42)),
            "Elementary Mathematics": ("elementary_mathematics_2026-12-26.json", (26, 0, 0, 26), (60, 60)),
        }
        for exam, (filename, counts, marks) in expected.items():
            with self.subTest(exam=exam):
                data = load(ROOT / "benchmarks" / filename)
                r = evaluate.summarize(data)
                self.assertEqual((r["direct"], r["partial"], r["missed"], r["total_questions"]), counts)
                self.assertEqual((r["covered_marks"], r["attemptable_marks"]), marks)
                self.assertEqual(papers[exam]["direct_matches"], r["direct"])
                self.assertEqual(papers[exam]["strict_direct_only_marks"], r["covered_marks"])
                self.assertEqual(papers[exam]["evaluated_marks"], r["attemptable_marks"])
                for source in data["pre_exam_sources"]:
                    self.assertLessEqual(source["prepared_at"][:10], data["date"])

    def test_invalid_review_label(self):
        data = {"sections": [{"id": "Q1", "marks": 1, "questions": [{"id": "1", "status": "unknown"}]}]}
        with self.assertRaises(ValueError):
            evaluate.summarize(data)

    def test_automatic_matching_returns_suggestions(self):
        r = evaluate.suggest([{"qid": "Q1", "text": "Define a stack", "marks": 1}],
                             {"notes.txt": "Define a stack. A stack is last in, first out."}, FakeEmbedder())
        self.assertEqual(r["method"], "automatic_suggestions")
        self.assertEqual(r["questions"][0]["source"], "notes.txt")


if __name__ == "__main__":
    unittest.main()
