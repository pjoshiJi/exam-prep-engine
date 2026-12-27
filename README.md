<p align="center">
  <img src="assets/hero-banner.png" alt="exam-prep-engine: past papers and syllabus into topic forecasts, mock exams and study kits" width="100%">
</p>

<p align="center">
  <strong>Give it your past exam papers and syllabus. Get a ranked study plan, a mock exam, and printable revision PDFs.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-303b33?style=flat-square" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-303b33?style=flat-square" alt="MIT License"></a>
  <a href="#tests"><img src="https://img.shields.io/badge/Tests-14%2F14%20passing-303b33?style=flat-square" alt="14/14 tests passing"></a>
  <a href="#real-world-proof-4-uttaranchal-university-semester-exams"><img src="https://img.shields.io/badge/Live%20exams-4%20verified-a84424?style=flat-square" alt="4 live exams verified"></a>
</p>

<p align="center">
  <img src="assets/demo.gif" alt="Terminal demo: run the synthetic example, rank topics, generate five study PDFs, and print results from four university exams" width="100%">
</p>

<p align="center"><sub>Condensed playback of a local run on synthetic papers. The final screen reads the recorded results from four real exams.</sub></p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#real-world-proof-4-uttaranchal-university-semester-exams">Exam results</a> ·
  <a href="#how-the-v2-pipeline-works">Pipeline</a> ·
  <a href="#use-your-own-papers">Your own papers</a> ·
  <a href="#reference">Reference</a>
</p>

## Quick start

Install [Poppler and Tesseract](#installation) first, then run:

```bash
git clone https://github.com/pjoshiJi/exam-prep-engine.git && cd exam-prep-engine
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && python -m playwright install chromium
python run.py --v2 --input examples/synthetic/papers --syllabus config/university_data_structures.json --supplementary examples/synthetic/supplementary --notes examples/synthetic/notes --study-bank examples/synthetic/study_bank.json --out output/demo
```

Open the PDFs in `output/demo/`. Everything runs locally, with no LLM API key. The first run downloads the embedding model.

## Real-world proof: 4 Uttaranchal University semester exams

I used this tool for all four of my December 2026 end-semester exams in BCA Semester 1 at **Uttaranchal University**. After each exam, I compared the actual paper with the material prepared beforehand. Every question in the evaluated papers was covered, either directly or partially.

<p align="center">
  <img src="assets/benchmark-4papers.png" alt="Question and marks coverage for four Uttaranchal University exams: Digital Productivity Tools, English Communication, Software Engineering and Elementary Mathematics" width="100%">
</p>

| Exam | Questions | Marks covered with internal choices |
|---|---|---|
| **Digital Productivity Tools**, 17 Dec | **26/26 (100%)** in the full notes | **60/60 (100%)** |
| **English Communication**, 22 Dec, Q2–Q5 only | **12/14 (85.7%)** direct, 2 partial | **36/42 (85.7%)** direct; 42/42 including partial |
| **Software Engineering**, 24 Dec | **22/26 (84.6%)** direct, 4 partial | **53/60 (88.3%)** direct; 54/60 (90%) originally reported |
| **Elementary Mathematics**, 26 Dec | **26/26 (100%)** direct | **60/60 (100%)** |

In Mathematics, six questions were already in the prepared material as the same question, with the same numbers for numerical problems. For Digital Productivity Tools, the 17-question mock paper alone directly matched 12/26 questions (46.2%), enough for more than 50/60 marks with internal choices.

These are four exams taken by one student. The figures measure coverage of the study material, not exam grades, and they refer to the material prepared at the time, before the pipeline was consolidated into v2. English Communication includes only the photographed Q2–Q5 (42 marks). See the [full benchmark report](benchmarks/README.md), or print the summary:

```bash
python evaluate.py --all
```

## How the v2 pipeline works

1. **Extract.** Read PDF, DOCX, PPTX, text, Markdown and images. Run Tesseract OCR on scanned pages.
2. **Parse.** Split questions and sub-questions, remove bilingual duplicates, and record each question's type and marks.
3. **Map.** Match questions to the current syllabus using `all-MiniLM-L6-v2` embeddings, keywords and unit votes. Drop topics marked as excluded.
4. **Rank.** Score topics by frequency, marks, syllabus coverage and recency. Assignments and teacher material provide a separate unit-level signal.
5. **Build.** Write the study PDFs and a mock paper in your exam's format. After the exam, compare the actual paper with your material using `evaluate.py`.

```text
score = 0.40 × frequency + 0.25 × marks share + 0.10 × syllabus coverage + 0.25 × recency trend
```

The score determines study order. It is not a calibrated probability.

## Use your own papers

Copy [`config/university_data_structures.json`](config/university_data_structures.json), edit the units and topics, and put your papers in `data/input/`:

```bash
python run.py --v2 --input data/input \
  --syllabus config/university_data_structures.json \
  --blueprint config/blueprints/university_60.json \
  --notes notes/ --out output/
```

| File | Contents |
|---|---|
| `Prep_Kit.pdf` | Study order, charts and notes for every syllabus topic |
| `Mock_Paper.pdf` | Mock exam in your chosen format, with answers and sources |
| `Priority_Questions.pdf` | Up to 20 questions to practise first |
| `Rapid_Revision.pdf` | Very short answers and multiple-choice questions |
| `Formula_Sheet.pdf` | Formulas and common mistakes, if supplied |

The engine attaches answers from your study bank. Other questions retain a reference to their source paper. If there aren't enough questions of a required type, the mock paper lists the missing slots.

To use the browser uploader, start it and open [127.0.0.1:8000](http://127.0.0.1:8000):

```bash
uvicorn app:app --host 127.0.0.1 --port 8000
```

## Reference

### Installation

```bash
# Ubuntu / Debian
sudo apt install poppler-utils tesseract-ocr

# macOS
brew install poppler tesseract
```

On Windows, activate the virtual environment with `.venv\Scripts\activate`.

<details>
<summary><b>CLI options</b></summary>

| Option | Purpose |
|---|---|
| `--input`, `--syllabus`, `--out` | Set the input folder, syllabus JSON and output folder |
| `--v2` | Use v2; also enabled by `"pipeline": "v2"` in the syllabus |
| `--blueprint` | Choose an exam blueprint JSON |
| `--supplementary` | Add assignments, teacher notes or question banks |
| `--study-bank` | Add solved questions and formulas |
| `--notes` | Add notes named `<topic-slug>.md` |
| `--papers-meta` | Set paper labels and dates |
| `--ocr auto\|always\|never` | Control OCR; default is `auto` |
| `--lang eng+hin` | Set Tesseract languages; default is `eng` |
| `--jobs`, `--max-pages` | Set OCR parallelism or limit pages per document |
| `--no-pdf` | Generate analysis and charts without PDFs |

Without `--v2` or a v2 setting, the engine uses the original pipeline. Run `python run.py --help` for defaults.

</details>

<details>
<summary><b>Input formats and exam configuration</b></summary>

**Past papers.** Put files directly in the input folder. v2 accepts `pdf`, `docx`, `pptx`, `txt`, `md`, `png`, `jpg`, `jpeg`, `webp`, `tif`, `tiff` and `bmp` files. The original pipeline accepts PDFs.

**Paper metadata.** Optionally add `papers.json` to the input folder, keyed by filename without its extension. See the [metadata example](data/input/papers.example.json).

```json
{
  "Paper_2025": {"label": "Dec 2025", "date": "2025-12-01"}
}
```

**Syllabus.** Define your units and topics:

```json
{
  "exam": "Data Structures",
  "pipeline": "v2",
  "marks_per_question": 1,
  "questions_per_paper": 26,
  "units": {"1": "Linear structures"},
  "topics": [
    {
      "unit": 1,
      "name": "Stacks & queues",
      "description": "stack push pop queue deque",
      "keywords": ["stack", "queue", "deque"]
    }
  ],
  "type_marks": {"vsa": 1, "mcq": 1, "short": 3, "long": 6},
  "excluded_topics": [],
  "blueprint": "config/blueprints/university_60.json"
}
```

Use `excluded_topics` for material removed from the syllabus. For objective papers such as UGC NET, use the original pipeline or set `"parser": "legacy"`. Optional `other_sections` filters out another part of an exam, and `microtopics_file` adds finer-grained topics.

**Notes and answers.** Pass a folder of `<topic-slug>.md` files with `--notes`. Add solved questions and formulas through `--study-bank`; see the [study bank example](examples/synthetic/study_bank.json).

**Exam blueprint.** Each section has an `id`, `title`, `kind` (`vsa`, `mcq`, `short` or `long`), `count`, `attempt` and `marks`. Attemptable marks must add up to `total_marks`. The [default 60-mark blueprint](config/blueprints/university_60.json) contains six very short answers, six multiple-choice questions, four of five short answers, and three long-answer groups with two of three choices each.

</details>

<details>
<summary><b>Scoring details</b></summary>

| Factor | Definition |
|---|---|
| Frequency | Share of past papers in which the topic appeared |
| Marks share | Average marks per paper for the topic, relative to the highest-scoring topic |
| Syllabus coverage | Share of micro-topics associated with the topic, or a keyword and description weight |
| Recency trend | Half recent-to-overall trend and half a score based on how recently the topic appeared |

Topic assignment starts with cosine similarity, adds 0.06 per keyword hit (up to three), and adds 0.05 when the topic belongs to the unit selected by the nearest micro-topics. Questions from different papers with cosine similarity above 0.86 are recorded as near-repeats.

Supplementary material feeds a separate unit breakdown: 60% latest past paper and 40% supplementary material. The prep kit includes every syllabus topic, including those absent from past papers, and flags missing or brief notes.

</details>

<details>
<summary><b>Evaluate another exam</b></summary>

Calculate coverage from reviewed labels:

```bash
python evaluate.py --reviewed benchmarks/software_engineering_2026-12-24.json --out output/evaluation
```

Generate matching suggestions for a new paper:

```bash
python evaluate.py --paper actual_exam.pdf \
  --syllabus config/university_data_structures.json \
  --material output/demo/Prep_Kit.pdf output/demo/Mock_Paper.pdf \
  --out output/evaluation
```

Reviewed labels are `direct`, `partial` or `missed`. Check automatic suggestions before reporting them as results.

</details>

<details>
<summary><b>Project layout</b></summary>

```text
run.py                 Command-line interface
evaluate.py            Post-exam matching and benchmark summaries
app.py                 Local web uploader
src/                   Extraction, parsing, scoring and PDF generation
config/                Syllabi and exam blueprints
examples/synthetic/    Synthetic papers, notes and answers
benchmarks/            Sanitized results from four university exams
tests/                 Unit and integration tests
web/                   Web interface
```

</details>

<details>
<summary><b>Earlier development benchmark</b></summary>

The original method was developed on eight UGC NET Psychology Paper 2 exams from 2020 to 2026. The initial analysis processed 1,082 image pages and parsed 1,136 questions across Paper 1 and Paper 2.

```bash
python scripts/fetch_net_psychology_microtopics.py
python run.py --input data/input --syllabus config/ugc_net_psychology.json --out output/ugc-net
```

</details>

## Tests

```bash
python -m pytest -q
```

The tests use a deterministic embedder and don't download the language model.

## Limitations

OCR errors and multi-column papers can affect parsing. Check `questions.json` when trying a new paper format. When a paper doesn't print marks or section headings, the engine infers them and may get some wrong.

Inputs and outputs stay on your machine. The repository includes only synthetic examples and sanitized benchmark summaries.

<details>
<summary><b>Credits</b></summary>

- [Sentence Transformers](https://github.com/UKPLab/sentence-transformers) and [`all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), used for topic matching.
- [Tesseract](https://github.com/tesseract-ocr/tesseract) and [Poppler](https://poppler.freedesktop.org), used for OCR and PDF extraction.
- [ankitvrsharma/NET-Psychology](https://github.com/ankitvrsharma/NET-Psychology) (MIT), for the 549 UGC NET Psychology micro-topics.
- [kousalyavelumani005-max/UGC-NET-PAPER-1-CLASSIFIER](https://github.com/kousalyavelumani005-max/UGC-NET-PAPER-1-CLASSIFIER), a reference for filtering exam sections.
- [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design), for the original diagram and chart design rules.
- [PyTorch](https://pytorch.org), [scikit-learn](https://scikit-learn.org), [Playwright](https://playwright.dev) and [FastAPI](https://fastapi.tiangolo.com).

</details>

## License

[MIT](LICENSE) © 2026 Prafull Joshi
