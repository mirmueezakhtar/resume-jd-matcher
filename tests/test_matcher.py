import json
import zipfile
from pathlib import Path

import pytest

from resume_jd_matcher import Taxonomy, extract, parse_jd, rank
from resume_jd_matcher.cli import main
from resume_jd_matcher.extract import ExtractError, find_resumes
from resume_jd_matcher.jd import experience_years, work_text
from resume_jd_matcher.ranker import BM25, tfidf_cosine, tokenize

EX = Path(__file__).resolve().parent.parent / "examples"
TAX = Taxonomy.default()


def test_taxonomy_is_big_and_has_categories():
    assert len(TAX) >= 1000
    assert TAX.category("Wazuh") == "Cybersecurity"
    assert TAX.category("Django") == "Backend"


def test_synonyms_and_symbols():
    found = TAX.find("Python3, ReactJS, node.js, C#, C++, CI/CD, k8s, sklearn")
    for s in ["Python", "React", "Node.js", "C#", "C++", "CI/CD", "Kubernetes", "scikit-learn"]:
        assert s in found


def test_no_false_matches_on_common_words():
    found = TAX.find("Spring 2025 semester. I excel at writing. CV attached. Let's go to Lahore.")
    for s in ["Spring Framework", "Microsoft Excel", "Computer vision", "Go"]:
        assert s not in found


def test_case_sensitive_short_names():
    assert "Go" in TAX.find("Backend in Go and Rust")
    assert "R" in TAX.find("Statistics in R and Python")
    assert "C" in TAX.find("Embedded C programming, C and C++")


def test_inner_matches_are_not_double_counted():
    found = TAX.find("Dashboards in Power BI")
    assert "Power BI" in found and "Business intelligence" not in found


def test_jd_or_groups_and_sections():
    jd = parse_jd(
        "Requirements\n- Django or FastAPI\n- Docker and CI/CD (GitHub Actions or GitLab CI)\n"
        "Nice to have\n- Kubernetes\n- Redis is a plus\n", TAX)
    labels = {r.label: r.section for r in jd.requirements}
    assert labels["Django or FastAPI"] == "required"
    assert labels["CI/CD or GitHub Actions or GitLab CI"] == "required"
    assert labels["Kubernetes"] == "preferred" and labels["Redis"] == "preferred"


def test_jd_without_headings_is_all_required():
    jd = parse_jd("We want Python, PostgreSQL and Docker. Kafka would be great.", TAX)
    sec = {r.label: r.section for r in jd.requirements}
    assert sec["Python"] == "required" and sec["Apache Kafka"] == "preferred"


def test_jd_years():
    assert parse_jd("3+ years of experience with Python", TAX).min_years == 3
    assert parse_jd("2-4 years experience", TAX).min_years == 2
    assert parse_jd("Python developer", TAX).min_years is None


def test_experience_from_date_ranges_merges_overlaps():
    import datetime as dt
    text = "Engineer, A, Jan 2020 - Dec 2021\nEngineer, B, Jun 2021 - Dec 2022\n"
    assert experience_years(text, dt.date(2026, 1, 1)) == 3.0
    assert experience_years("Lead, X, 09/2021 - present", dt.date(2026, 9, 1)) == 5.1


def test_education_years_are_not_work():
    text = "EXPERIENCE\nDev, 2024 - 2025\nEDUCATION\nBS CS, 2016 - 2020\nSKILLS\nPython"
    assert "2016" not in work_text(text)


def test_implied_skills():
    found = TAX.find_with_implied("Set up GitHub Actions and wrote pytest suites on PostgreSQL")
    assert {"CI/CD", "Unit testing", "SQL"} <= set(found)


def test_bm25_and_tfidf_prefer_relevant_doc():
    docs = [tokenize("python django postgres api"), tokenize("photoshop illustrator branding")]
    q = tokenize("django api developer")
    bm = BM25(docs)
    assert bm.score(q, 0) > bm.score(q, 1)
    a, b = tfidf_cosine(q, docs)
    assert a > b and 0 <= a <= 1


def test_sample_ranking_order():
    jd_text = (EX / "jd-backend-python.txt").read_text()
    jd, results = rank(jd_text, find_resumes(str(EX / "resumes")))
    names = [r.name for r in results]
    assert set(names[:3]) == {"ayesha-khan.txt", "zainab-malik.txt", "hamza-raza.txt"}
    assert set(names[-2:]) == {"bilal-ahmed.txt", "usman-tariq.txt"}


def test_docx_reader():
    text = extract(str(EX / "resumes" / "fahad-mustafa.docx"))
    assert "Fahad Mustafa" in text and "FastAPI" in text


def test_pdf_reader(tmp_path):
    pytest.importorskip("pypdf")
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    p = tmp_path / "cv.pdf"
    c = canvas.Canvas(str(p))
    c.drawString(72, 720, "Python developer with Django and Docker")
    c.save()
    assert "Django" in extract(str(p))


def test_bad_files_are_skipped_not_fatal(tmp_path):
    (tmp_path / "good.txt").write_text("Python Django PostgreSQL")
    (tmp_path / "broken.docx").write_bytes(b"not a zip")
    (tmp_path / "old.doc").write_bytes(b"\xd0\xcf")
    jd, results = rank("Requirements\nPython and Django", find_resumes(str(tmp_path)))
    errors = {r.name: r.error for r in results}
    assert errors["good.txt"] is None
    assert "not a valid .docx" in errors["broken.docx"]
    assert ".doc" in errors["old.doc"]


def test_custom_skills_file(tmp_path):
    f = tmp_path / "mine.txt"
    f.write_text("# Internal\nOurFramework | of-lib\n")
    tax = Taxonomy.from_file(str(f))
    assert "OurFramework" in tax.find("Built services on of-lib")
    assert len(tax) == len(TAX) + 1


def test_cli_outputs(tmp_path, capsys):
    jd = str(EX / "jd-backend-python.txt")
    res = str(EX / "resumes")
    assert main([jd, res, "--csv", str(tmp_path / "r.csv"), "--html", str(tmp_path / "r.html")]) == 0
    out = capsys.readouterr().out
    assert "ayesha-khan.txt" in out and "missing:" in out
    assert (tmp_path / "r.csv").read_text().startswith("rank,file,score")
    assert "<table>" in (tmp_path / "r.html").read_text()
    assert main([jd, res, "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["job"]["min_years"] == 3 and len(data["results"]) == 7


def test_cli_errors(tmp_path, capsys):
    assert main([str(tmp_path / "nope.txt"), str(tmp_path)]) == 2
    (tmp_path / "jd.txt").write_text("Python")
    assert main([str(tmp_path / "jd.txt"), str(tmp_path / "empty")]) == 2
    assert main([str(tmp_path / "jd.txt"), str(tmp_path), "--weights", "1,2"]) == 2
