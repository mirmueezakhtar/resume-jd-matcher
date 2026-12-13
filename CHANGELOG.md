# Changelog

## 1.0.0 (2026-12-13)

First release.

- Ranks a folder of resumes (TXT, MD, DOCX, PDF) against one job description
- Bundled taxonomy of 1129 skills in 30 categories with synonyms, case-sensitive short names and implied skills
- Job description parsing: required and preferred sections, inline "is a plus", "A or B" alternatives, years of experience
- Score from weighted skill coverage, TF-IDF or BM25 text similarity and experience years
- Experience from date ranges with overlap merging, education dates ignored
- Text, JSON and CSV output, HTML report with found and missing skills
- `--skills-in`, `--list-skills`, custom skills files, adjustable weights
- Broken or unsupported files are skipped with a reason
- 19 tests on Linux and Windows
