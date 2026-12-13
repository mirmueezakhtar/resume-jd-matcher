# resume-jd-matcher

[![tests](https://github.com/mirmueezakhtar/resume-jd-matcher/actions/workflows/tests.yml/badge.svg)](https://github.com/mirmueezakhtar/resume-jd-matcher/actions/workflows/tests.yml)

A command line tool for the person **doing** the hiring. Point it at one job description and a folder of resumes (PDF, DOCX or TXT), and it ranks them, shows which required skills each candidate has and which are missing, and writes a CSV and an HTML report you can share with the team.

It runs locally. No resumes are uploaded anywhere, and no API keys are needed.

> Looking for the other side, checking *your own* resume against a job? That's [resume-ats-checker](https://github.com/mirmueezakhtar/resume-ats-checker).

## Why I made it

During my internship I saw how first-round screening works when 150 CVs arrive for one post: someone opens each PDF and searches for keywords by hand. Plain keyword search misses a lot ("k8s" vs "Kubernetes", "ReactJS" vs "React", "GitHub Actions" without the word "CI/CD") and gets fooled by others ("Spring 2025 semester" is not the Spring framework, "I excel at" is not Microsoft Excel). I wanted a small tool that handles those cases, explains every score, and leaves the final decision to a person.

## Install

```bash
pip install "resume-jd-matcher[pdf] @ git+https://github.com/mirmueezakhtar/resume-jd-matcher"
```

The `[pdf]` extra adds `pypdf` for reading PDFs. DOCX and TXT need nothing extra. Python 3.10+.

## Usage

```
$ resume-jd-matcher examples/jd-backend-python.txt examples/resumes --details 1
Job asks for 13 required and 7 other skill groups, 3+ years of experience.

 #  score  skills   text  years  resume
 1   74.6     87%   0.30    6.4  ayesha-khan.txt
 2   68.0     77%   0.27    5.3  zainab-malik.txt
 3   67.1     78%   0.22    8.5  hamza-raza.txt
 4   49.3     52%   0.12    4.9  fahad-mustafa.docx
 5   48.7     60%   0.10    2.0  sana-iqbal.txt
 6   27.9     20%   0.03    6.0  bilal-ahmed.txt
 7   24.2     13%   0.05    6.0  usman-tariq.txt

#1 ayesha-khan.txt
   has:     Amazon Web Services, AWS EC2, AWS S3, Celery, CI/CD, Database design, Django, Docker, FastAPI, Fintech, Git, GitHub Actions, PostgreSQL, pytest, Python, Redis, REST APIs, SQL, Unit testing
   missing: Written communication, English
   also not found: Kubernetes, OWASP Top 10, Secure coding
```

The sample job is a Python backend role at a fintech, and the 7 resumes go from a strong match to a data analyst and a frontend developer who don't fit. All of them are made-up people.

Reports for the hiring team:

```bash
resume-jd-matcher jd.txt resumes/ --csv ranking.csv --html ranking.html
```

The HTML report has a score bar per candidate and green / red / grey chips for found, missing-required and missing-optional skills.

Other handy commands:

```bash
resume-jd-matcher --skills-in some_cv.pdf      # what skills does the tool see in this file?
resume-jd-matcher --list-skills                # taxonomy size per category
resume-jd-matcher jd.txt resumes/ -f json      # everything, machine readable
```

### Options

| Option | Meaning |
|---|---|
| `-n, --top N` | Only list the top N. |
| `--details N` | Show has/missing skills for the top N (default 3). |
| `-f text\|json\|csv` | Output on stdout. |
| `--csv FILE`, `--html FILE` | Also write report files. |
| `--weights S,T,E` | Weight of skills, text similarity and experience. Default `0.6,0.25,0.15`. |
| `--method tfidf\|bm25` | Text similarity method (default TF-IDF cosine). |
| `--skills FILE` | Add your own skills (same format as the bundled file). |
| `--only-my-skills` | Use only your skills file. |

## How the score works

**score = 100 x (0.6 x skills + 0.25 x text + 0.15 x experience)**

1. **Skills (60%)**. The job description is read line by line (and sentence by sentence). Headings like *Requirements* / *Must have* mark skills as **required** (weight 1.0), *Nice to have* / *Preferred* / "is a plus" mark them as **preferred** (0.4), anything else counts 0.75. "Django **or** FastAPI" and "CI/CD (GitHub Actions or GitLab CI)" become one requirement that any of the options satisfies. Soft skills and spoken languages count less, because every resume claims them and few prove them. The skills score is the weighted share of requirements the resume meets.
2. **Text similarity (25%)**. TF-IDF cosine similarity between the job description and the resume (or BM25 from scratch with `--method bm25`, normalized to the best resume). This catches relevant experience that isn't in the skills list.
3. **Experience (15%)**. Years are read from date ranges like `Jan 2021 - Present` or `09/2021 - present`, overlapping jobs are merged, and dates in the Education section are ignored. "5 years of experience" in the text also counts. If the job asks for 3+ years, a candidate with 2 gets 0.67 here.

### The skills taxonomy

`src/resume_jd_matcher/data/skills.txt` has **1129 skills** in 30 categories (programming, cloud and DevOps, cybersecurity, ML/AI, data, design, finance, HR, marketing, certifications and more), with synonyms:

```
Kubernetes | k8s
React | react.js, reactjs
Microsoft Excel | Excel!, ms excel
Go! | golang
```

Matching handles symbols (`C++`, `C#`, `.NET`, `CI/CD`), spaces vs hyphens, and case-insensitive text. Names ending in `!` are matched case-sensitively, which stops "go to Lahore" counting as Go or "I excel at" as Excel. A small list of implications gives credit where it's earned: GitHub Actions implies CI/CD, pytest implies unit testing, PostgreSQL implies SQL, AWS EKS implies Kubernetes.

It's a plain text file, so adding your company's internal tools is one line each, or use `--skills`.

## Compared to other tools

- **ATS keyword filters** (Workday, Greenhouse and the like) are built into the hiring platform and usually do exact keyword search. This tool knows synonyms, alternatives and implied skills, and shows *why* each candidate scored what they did.
- **pyresparser / spaCy-based resume parsers** extract fields (name, email, skills) from a single resume. They don't rank a batch against a job. This tool is about ranking and explaining, with no model download.

## Limitations

- It can only see words. A resume that describes the work well but never names the tool will score lower than it deserves, and a resume stuffed with keywords will score higher. Treat the score as a way to sort the pile, not a decision.
- Scanned PDFs without a text layer can't be read (the tool says so); OCR them first.
- Experience years are estimated from dates. Gaps, part-time work and internships all count the same.
- English job descriptions and resumes only.
- Be careful with bias: the tool ignores names, photos and addresses, but the words people use still reflect their background. Review the shortlist yourself.

## Project layout

```
src/resume_jd_matcher/
  data/skills.txt  the taxonomy
  skills.py        loading and matching, implied skills
  extract.py       text from txt, docx (no dependency) and pdf (pypdf)
  jd.py            job description sections, or-groups, years of experience
  ranker.py        BM25 and TF-IDF from scratch, scoring
  report.py        text, csv, json, html
  cli.py
examples/          sample job and 7 resumes (one .docx)
tests/
```

## Tests

```bash
pip install -e ".[pdf]" pytest reportlab
pytest -q
```

19 tests: synonyms and symbols, no false matches on common words, case-sensitive short names, overlapping matches, or-groups and sections in job descriptions, sentence-level parsing, experience from date ranges with overlaps and education removed, implied skills, BM25/TF-IDF, the sample ranking, DOCX and PDF reading, broken files being skipped, custom skills files and the CLI.

## Things I want to add

- A small web page version that runs fully in the browser
- Weighting by how recently a skill was used
- Phone/email redaction in the HTML report for blind screening
- More skills for non-tech roles (healthcare, law)

## License

MIT
