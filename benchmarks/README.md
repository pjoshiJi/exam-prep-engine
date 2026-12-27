# Real-World Benchmark: 2 Live Exam Papers

After each exam, the student shared the actual question paper, and its questions were compared with the study material prepared beforehand. This folder contains sanitized topic-level summaries. The original exam papers and personal study files are not distributed.

| Paper | Exam date | Question match | Marks covered with internal choices |
|---|---|---|---|
| Digital Productivity Tools | 17 December 2026 | **26/26 (100%)** covered by the full notes | **60/60 (100%)** |
| Software Engineering | 24 December 2026 | **22/26 (84.6%)** direct matches; 4/26 briefly covered | **54/60 (90%)** as originally reported; **53/60 (88.3%)** counting direct matches only |

## Paper 1: Digital Productivity Tools

All 26 questions, worth 60 marks, were covered in the full notes. The 17-question predicted mock paper alone directly matched **12 of 26 questions (46.2%)**, enough to answer more than 50 of the 60 marks using internal choices.

The original comparison listed the following mock-paper matches. These listed entries account for 11 of the 12 reported mock matches; the record does not separately identify the remaining one.

| Exam question | Topic | Matching mock question |
|---|---|---|
| Q2(a) | Web browser vs search engine | Mock Q1 |
| Q5(a) | Ethical concerns of AI tools | Mock Q2 |
| Q3(c) | Mail Merge steps in MS Word | Mock Q11 |
| Q4(b) | SmartArt and infographics | Mock Q13 |
| Q2(b) | Sorting vs filtering in Excel | Mock Q8 |
| Q1(b)(d) | Relative cell reference (A1) | Mock Q10 |
| Q3(b) | Creating and formatting a Word document | Mock Q7 |
| Q2(c) | Save vs Save As | Mock Q7 |
| Q5(c) | Excel COUNT, AVERAGE, IF and COUNTIF formulas | Mock Q6 |
| Q1(b)(a) | Excel COUNT, AVERAGE, IF and COUNTIF formulas | Mock Q6 |
| Q1(b)(b) | Excel COUNT, AVERAGE, IF and COUNTIF formulas | Mock Q6 |

Topics covered by the full notes but not by the mock included RAM vs ROM, system vs application software, ALU, cache memory, computer generations, IP/DNS, firewalls and antivirus, input/output devices, version control, PivotTables, animations vs transitions, and cloud computing.

Two one-mark questions were only lightly covered: **Q1(a)(iii)**, wired vs wireless, appeared through Ethernet and Wi-Fi; **Q1(b)(c)**, Page Layout, appeared under page setup, orientation and margins.

## Paper 2: Software Engineering

The paper was compared with three documents: 20 priority questions with solutions, the Exam Prep Kit, and the Predicted Mock Paper.

| Section | Direct matches | Briefly covered | Marks in original report | Marks from direct matches only |
|---|---:|---|---:|---:|
| Q1(A) Very short answers | 5/6 | Sequence diagram | 6/6 | 5/6 |
| Q1(B) Multiple choice | 6/6 | None | 6/6 | 6/6 |
| Q2 Short answers (any 4 of 5) | 4/5 | Object orientation | 12/12 | 12/12 |
| Q3 Long answers (any 2 of 3) | 1/3 | Extreme Programming; testing principles | 6/12 | 6/12 |
| Q4 Long answers (any 2 of 3) | 3/3 | None | 12/12 | 12/12 |
| Q5 Long answers (any 2 of 3) | 3/3 | None | 12/12 | 12/12 |
| **Total** | **22/26** | **4/26** | **54/60** | **53/60** |

The original 54-mark figure counted all six Q1(A) questions as covered, including the brief mention of Sequence diagram. The stricter 53-mark figure counts only questions classified as direct matches. Both figures use the best available choices within each section.

Other recorded details:

- The Validation multiple-choice question appeared as Q1.9 in the mock paper.
- The ER diagram question used the same pattern as a prepared question, with a library instead of a hospital.
- Q3 was the weakest section: only SDLC was a direct match.

## Reproduce the Software Engineering calculation

```bash
python evaluate.py --reviewed benchmarks/software_engineering_2026-12-24.json --out output/evaluation
```

This command counts direct matches only and therefore reports 22/26 direct matches and 53/60 marks.

## Limitations

- These are two exams taken by one student. They are case studies, not an independent benchmark.
- The results measure overlap with prepared study material. They are not the student's exam scores.
- The headline measures differ between the papers, so they should not be treated as identical metrics.
- The comparisons are historical. They were not rerun using the consolidated v2 pipeline in this repository.
