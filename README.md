# Exam Prep Engine

**Turn past exam papers and a syllabus into a complete, prioritized study pack.** Exam Prep Engine extracts questions from digital documents and scans, maps them to syllabus topics with sentence embeddings, and ranks topics using historical frequency, marks, syllabus coverage and recency. It generates a full-syllabus prep kit, priority questions, rapid-revision material and a mock paper that follows the current exam format.

Used to prepare for four real Uttaranchal University BCA Semester 1 end-semester exams in December 2026.

Runs locally from the command line or through a web uploader. No hosted LLM API is required.

## Real-World Benchmark: 4 Live Uttaranchal University Exam Papers

Exam Prep Engine was used to prepare for real **Uttaranchal University** BCA Semester 1 end-semester exams in December 2026. After each exam, the actual question paper was compared with the study material prepared beforehand. The four papers below are from that use.

| Live exam paper | Question match | Marks covered using internal choices |
|---|---|---|
| **Digital Productivity Tools** — 17 Dec 2026 | **26/26 (100%)** covered by the full notes | **60/60 (100%)** |
| **English Communication (BCA-103)** — 22 Dec 2026, Q2–Q5 only | **12/14 (85.7%)** direct matches; 2/14 partial | **36/42 (85.7%)** from direct matches only; **42/42** including partial matches |
| **Software Engineering** — 24 Dec 2026 | **22/26 (84.6%)** direct matches; the other 4 briefly covered | **54/60 (90%)** as originally reported; **53/60 (88.3%)** from direct matches only |
| **Elementary Mathematics (BCA-105-MD1)** — 26 Dec 2026 | **26/26 (100%)** direct matches | **60/60 (100%)** |

English Communication pages 1–3 (Section A, Q1) were not photographed. Only Q2–Q5 were evaluated: 14 questions. As printed, Q2 asks for any two of five 3-mark questions, worth 6 marks. Q3, Q4 and Q5 are worth 12 marks each, so the photographed sections total **42 marks**.

### Digital Productivity Tools

The full notes covered every question. The 17-question predicted mock paper alone directly matched **12/26 questions (46.2%)**, enough for more than 50 of 60 marks with internal choices.

| Exam question | Topic | Source of match |
|---|---|---|
| Q2(a) | Web browser vs search engine | Mock Q1 |
| Q5(a) | Ethical concerns of AI tools | Mock Q2 |
| Q3(c) | Mail Merge in MS Word | Mock Q11 |
| Q4(b) | SmartArt and infographics | Mock Q13 |
| Q2(b) | Sorting vs filtering in Excel | Mock Q8 |
| Q1(b)(d) | Relative cell references | Mock Q10 |
| Q3(b), Q2(c) | Word document formatting; Save vs Save As | Mock Q7 |
| Q5(c), Q1(b)(a–b) | Excel formulas | Mock Q6 |

The table shows the recorded examples, which account for 11 of the 12 reported mock matches. Two one-mark questions were only lightly covered in the notes.

### English Communication

| Section | Direct matches | Partial matches | Direct-only marks with choices |
|---|---:|---:|---:|
| Q2 Short answers | 5/5 | 0 | 6/6 |
| Q3 Long answers | 3/3 | 0 | 12/12 |
| Q4 Long answers | 3/3 | 0 | 12/12 |
| Q5 Long answers | 1/3 | 2 | 6/12 |
| **Total** | **12/14** | **2** | **36/42** |

The two partial matches were a formal letter requesting leave (the kit taught the formal-letter format but had no leave-request sample) and a detailed comparison of meetings and conferences (the kit compared them only briefly). See the [question-by-question English Communication record](benchmarks/english_communication_2026-12-22.json).

### Software Engineering

| Section | Direct matches | Briefly covered |
|---|---:|---|
| Q1(A) Very short answers | 5/6 | Sequence diagram |
| Q1(B) Multiple choice | 6/6 | — |
| Q2 Short answers, any 4 of 5 | 4/5 | Object orientation |
| Q3 Long answers, any 2 of 3 | 1/3 | Extreme Programming; testing principles |
| Q4 Long answers, any 2 of 3 | 3/3 | — |
| Q5 Long answers, any 2 of 3 | 3/3 | — |
| **Total** | **22/26** | **4 questions** |

The original marks report counted all six Q1(A) items as covered, including one brief mention. Counting only direct matches gives 53/60 instead of 54/60.

### Elementary Mathematics

| Section | Direct matches | Partial matches | Direct-only marks with choices |
|---|---:|---:|---:|
| Q1(A) Very short answers | 6/6 | 0 | 6/6 |
| Q1(B) Multiple choice questions | 6/6 | 0 | 6/6 |
| Q2 Short answers | 5/5 | 0 | 12/12 |
| Q3 Long answers | 3/3 | 0 | 12/12 |
| Q4 Long answers | 3/3 | 0 | 12/12 |
| Q5 Long answers | 3/3 | 0 | 12/12 |
| **Total** | **26/26** | **0** | **60/60** |

Six questions were already present as the same question, with the same data for numerical problems. The other 20 were covered by the same definitions, formulas or methods. See the [question-by-question Elementary Mathematics record](benchmarks/elementary_mathematics_2026-12-26.json).

These are four case studies from one student at Uttaranchal University. They measure coverage of prepared study material, not exam grades, and they compare against material prepared before each exam rather than a rerun of the consolidated v2 pipeline. See the [full benchmark report](benchmarks/README.md) and [sanitized JSON](benchmarks/live_exams.json).

## Architecture

```mermaid
flowchart LR
    A[Past papers and syllabus] --> B[Extract text and OCR]
    B --> C[Parse questions, types and marks]
    C --> D[MiniLM topic mapping]
    D --> E[Filter current syllabus]
    E --> F[Mark-weighted topic scoring]
    G[Assignments and teacher material] --> F
    F --> H[Full-syllabus study pack]
    I[Exam blueprint] --> H
    H --> J[Compare with actual exam]
```

| Stage | Module | Description |
|---|---|---|
| 1. Extract | `src/extract.py` | Reads PDF text with Poppler and uses Tesseract OCR for scanned pages. The updated pipeline also reads DOCX, PPTX, TXT, Markdown and images. |
| 2. Parse | `src/parse_questions.py`, `src/university.py` | Detects numbering styles, removes bilingual duplicates and splits nested sub-questions. The university parser retains short one-mark questions and records each question's type and marks. |
| 3. Map | `src/predict.py` | Embeds questions and syllabus topics with `all-MiniLM-L6-v2`, combining cosine similarity, keyword matches and unit votes. |
| 4. Score | `src/predict.py` | Scores topics, finds near-repeated questions and tracks changes in question formats. |
| 5. Build | `src/study_pack.py`, `src/build_kit.py`, `src/charts.py` | Produces charts and PDFs, including every syllabus topic and a mock paper based on a configurable blueprint. |
| 6. Evaluate | `evaluate.py` | Compares an actual exam with previously prepared material and calculates coverage under internal choices. |

## What's new in v2

The original engine was extended through later use on programming, English, software engineering and mathematics courses. Version 2 brings those changes into one reusable pipeline:

- **Mark-weighted analysis.** A six-mark question contributes six times as much as a one-mark question, without duplicating questions.
- **Current-syllabus filtering.** Optional `excluded_topics` removes outdated material from older papers.
- **Teacher material as a separate signal.** Assignments and question banks produce an additional unit-level breakdown: 60% latest past paper and 40% supplementary material.
- **Full-syllabus coverage.** The prep kit includes every topic, even topics absent from past papers, and flags missing or brief notes.
- **Configurable exam blueprints.** The default 60-mark blueprint follows the updated university format: 6 very short answers, 6 multiple-choice questions, 4 of 5 short answers, and three long-answer groups with 2 of 3 choices.
- **Complete revision pack.** Generates up to 20 priority questions, separate very-short-answer and multiple-choice revision banks, and a formula sheet when formulas are supplied.
- **Post-exam evaluation.** Produces reviewed match reports or automatic similarity suggestions for manual review.

## Scoring

```text
score = 0.40 × frequency + 0.25 × marks share + 0.10 × syllabus coverage + 0.25 × recency trend
```

| Factor | Definition |
|---|---|
| Frequency | Share of past papers in which the topic appeared |
| Marks share | Average marks per paper for the topic, relative to the highest-scoring topic |
| Syllabus coverage | Share of micro-topics associated with the topic, or a keyword and description weight |
| Recency trend | Half recent-to-overall trend and half a score based on how recently the topic appeared |

Topic assignment uses cosine similarity + 0.06 per keyword hit (up to three) + 0.05 when the topic belongs to the unit selected by the nearest micro-topics. Questions from different papers with cosine similarity above 0.86 are recorded as near-repeats.

## Installation

```bash
git clone https://github.com/pjoshiJi/exam-prep-engine.git
cd exam-prep-engine
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium

# Ubuntu / Debian
sudo apt install poppler-utils tesseract-ocr
# macOS
brew install poppler tesseract
```

The first run downloads the embedding model from Hugging Face.

## Quickstart

Run the included synthetic example:

```bash
python run.py --v2 --input examples/synthetic/papers \
  --syllabus config/university_data_structures.json \
  --supplementary examples/synthetic/supplementary \
  --notes examples/synthetic/notes \
  --study-bank examples/synthetic/study_bank.json \
  --out output/demo
```

Use your own material:

```bash
python run.py --v2 --input data/input \
  --syllabus config/university_data_structures.json \
  --blueprint config/blueprints/university_60.json \
  --notes notes/ --out output/
```

| Output | Contents |
|---|---|
| `Prep_Kit.pdf` | Study order, charts, every syllabus topic, notes and coverage checks |
| `Mock_Paper.pdf` | Mock paper in the selected blueprint, with answers and sources |
| `Priority_Questions.pdf` | Up to 20 high-priority questions |
| `Rapid_Revision.pdf` | Very short answers and multiple-choice questions |
| `Formula_Sheet.pdf` | Formulas and common mistakes, if supplied |
| `analysis_results.json`, `questions.json`, `coverage.json`, `study_pack.json` | Structured analysis and generated study data |
| `charts/` | Topic scores, recurrence matrix and study map |

The engine attaches answers only when you supply them in a study bank. Other questions retain a reference to their source paper. If there are not enough questions of a required type, the mock paper reports the missing slots.

### CLI options

| Option | Purpose |
|---|---|
| `--v2` | Enable the updated pipeline; also enabled by `"pipeline": "v2"` in the syllabus |
| `--blueprint` | Choose an exam blueprint JSON |
| `--supplementary` | Add a folder of assignments, teacher notes or question banks |
| `--study-bank` | Add solved questions and formulas; see [example](examples/synthetic/study_bank.json) |
| `--notes` | Add notes named `<topic-slug>.md` |
| `--papers-meta` | Set paper labels and dates; see [example](data/input/papers.example.json) |
| `--ocr auto\|always\|never`, `--lang eng+hin` | Control OCR |
| `--jobs`, `--max-pages` | Set OCR parallelism or limit pages for a quick run |
| `--no-pdf` | Skip PDF generation |

Without `--v2`, existing syllabus files use the original pipeline, which preserves the earlier workflow for objective exam papers.

### Web uploader

```bash
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000, upload papers, choose or upload a syllabus, and run the analysis. The updated pipeline is selected by default.

## Configure your exam

Copy `config/university_data_structures.json` and edit the units and topics:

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

A blueprint lists sections with `id`, `title`, `kind` (`vsa`, `mcq`, `short` or `long`), `count`, `attempt` and `marks`. The engine checks that the attemptable marks add up to `total_marks`.

For objective papers such as UGC NET, use the original pipeline or set `"parser": "legacy"` in a v2 syllabus. Optional `other_sections` filters out questions from another part of an exam, and `microtopics_file` adds finer-grained syllabus topics.

## Evaluate an actual exam

Calculate a score from reviewed labels:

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

Reviewed labels are `direct`, `partial` or `missed`. Automatic suggestions use similarity thresholds and should be reviewed before being reported as results.

## Earlier development benchmark

The original method was developed on eight UGC NET Psychology Paper 2 exams from 2020 to 2026. The initial analysis processed 1,082 image pages and parsed 1,136 questions across Paper 1 and Paper 2. To reproduce that workflow with your own papers:

```bash
python scripts/fetch_net_psychology_microtopics.py
python run.py --input data/input --syllabus config/ugc_net_psychology.json --out output/ugc-net
```

![Topic scores from the earlier UGC NET analysis](assets/topic-probability.png)

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use a deterministic test embedder and do not download the language model.

## Repository layout

```text
run.py                 Command-line interface
evaluate.py            Post-exam matching and coverage reports
app.py                 FastAPI web uploader
src/                   Extraction, parsing, scoring and document generation
config/                Syllabi and exam blueprints
examples/synthetic/    Self-contained synthetic demonstration
benchmarks/            Sanitized results from four live exams
tests/                 Unit and integration tests
web/                   Web interface
```

## Limitations

- Scores rank topics for study; they are not calibrated probabilities or guarantees.
- OCR errors and multi-column layouts can affect parsing. Check `questions.json` when using a new paper format.
- When a paper does not print marks or section headings, question types and marks are inferred and may be less accurate.

## Privacy

Input files and generated outputs stay on your machine. The repository includes only synthetic examples and sanitized benchmark summaries. Use study material that you have permission to process and share.

## Credits

**HuggingFace model**

* [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2): the embedding model behind every topic match, unit vote, cluster and near-repeat.

**GitHub repos and open-source tools**

* [`UKPLab/sentence-transformers`](https://github.com/UKPLab/sentence-transformers): the library that loads and runs the model.
* [`tesseract-ocr/tesseract`](https://github.com/tesseract-ocr/tesseract): OCR for scanned and image-only papers.
* [`ankitvrsharma/NET-Psychology`](https://github.com/ankitvrsharma/NET-Psychology) (MIT): the 549 UGC NET Psychology micro-topics used for unit voting and syllabus coverage.
* [`kousalyavelumani005-max/UGC-NET-PAPER-1-CLASSIFIER`](https://github.com/kousalyavelumani005-max/UGC-NET-PAPER-1-CLASSIFIER): reference for how Paper 1 questions split by unit, which shaped the section filter.
* [`cathrynlavery/diagram-design`](https://github.com/cathrynlavery/diagram-design): the editorial rules for the architecture diagram and charts.
* [PyTorch](https://pytorch.org), [scikit-learn](https://scikit-learn.org) (clustering), [Poppler](https://poppler.freedesktop.org) (`pdftotext`, `pdftoppm`), [Playwright](https://playwright.dev) with Chromium (PNG and PDF rendering), [FastAPI](https://fastapi.tiangolo.com).

**Built here**

* The 4-factor Next-Exam Probability Model, with dual verification, near-repeat detection and format-shift tracking.
* The bilingual OCR pipeline and auto-detecting question and format parser.
* The automated Prep Kit and Predicted Mock Paper generator, and the local web uploader.

## License

MIT © Prafull Joshi
