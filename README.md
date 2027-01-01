# exam-prep-engine

Give it your past exam papers and syllabus. Get a ranked study plan, a mock exam, and printable revision PDFs, all locally with no API key.

![exam-prep-engine banner](assets/hero-banner.png)

<p align="center">
  <img src="assets/demo.gif" alt="exam-prep-engine terminal run" width="100%" />
</p>

## What it does

1. **Extract**: Reads PDF, DOCX, PPTX, TXT, Markdown, and scanned images (via Tesseract OCR).
2. **Parse**: Splits questions and sub-questions, strips bilingual duplicates, and captures marks and question types.
3. **Map**: Matches questions to syllabus topics using local `all-MiniLM-L6-v2` embeddings, keywords, and unit votes.
4. **Rank**: Scores every topic by frequency (0.40), marks share (0.25), syllabus coverage (0.10), and recency trend (0.25).
5. **Build**: Generates five printable PDFs (`Prep_Kit.pdf`, `Mock_Paper.pdf`, `Priority_Questions.pdf`, `Rapid_Revision.pdf`, `Formula_Sheet.pdf`) plus topic charts.

## Real-world proof: 4 Uttaranchal University exams

Used for all four December 2026 BCA Semester 1 end-semester exams at Uttaranchal University. Every question in the evaluated papers was covered directly or partially in the prepared material.

![Benchmark across 4 exams](assets/benchmark-4papers.png)

| Exam | Questions covered | Marks covered |
|---|---|---|
| Digital Productivity Tools (17 Dec) | 26/26 (100%) | 60/60 (100%) |
| English Communication (22 Dec, Q2-Q5) | 12/14 (85.7%) direct, 2 partial | 36/42 direct (42/42 with partial) |
| Software Engineering (24 Dec) | 22/26 (84.6%) direct, 4 partial | 53/60 direct |
| Elementary Mathematics (26 Dec) | 26/26 (100%) direct | 60/60 (100%) |

Print the recorded evaluation summary:

```bash
python evaluate.py --all
```

## How to run it

Install system dependencies first:

```bash
# Ubuntu / Debian
sudo apt install poppler-utils tesseract-ocr

# macOS
brew install poppler tesseract
```

Then install Python dependencies and run the included synthetic example:

```bash
git clone https://github.com/pjoshiJi/exam-prep-engine.git
cd exam-prep-engine
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium

python run.py --v2 \
  --input examples/synthetic/papers \
  --syllabus config/university_data_structures.json \
  --supplementary examples/synthetic/supplementary \
  --notes examples/synthetic/notes \
  --study-bank examples/synthetic/study_bank.json \
  --out output/demo
```

Run the test suite:

```bash
python -m pytest
```

Or start the local browser uploader at [http://127.0.0.1:8000](http://127.0.0.1:8000):

```bash
uvicorn app:app --host 127.0.0.1 --port 8000
```

| Web uploader | Generated study order PDF |
|---|---|
| ![Web uploader](assets/web-ui.png) | ![Generated Prep Kit](assets/prep-kit-preview.png) |

## Tech stack

Python 3.10+, sentence-transformers (`all-MiniLM-L6-v2`), scikit-learn, pdfplumber, pypdf, Tesseract OCR, Matplotlib, Playwright (PDF rendering), FastAPI, Uvicorn.

## Project layout

```text
exam-prep-engine/
├── run.py                  # CLI entry point (--v2 and legacy pipelines)
├── app.py                  # FastAPI local browser uploader
├── evaluate.py             # Post-exam coverage benchmark runner
├── src/                    # extract, parse_questions, predict, charts, study_pack, build_kit
├── config/                 # Syllabus JSONs and exam blueprints
├── examples/synthetic/     # Sample papers, notes, and study bank
├── benchmarks/             # Recorded coverage data from 4 real exams
├── web/                    # Uploader frontend
└── tests/                  # Unit and pipeline tests
```

## License

MIT
