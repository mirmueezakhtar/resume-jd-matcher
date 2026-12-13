"""Scoring resumes against a job description."""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from .extract import ExtractError, extract
from .jd import JobDescription, experience_years, parse_jd, work_text
from .skills import Taxonomy

STOPWORDS = set("""a an and are as at be by for from has have in is it of on or our that the this to was we
will with you your they their i me my he she his her them who what which when where how not no
can could should would may might must also more most other such than then there these those all any
each few into over under about after before above below between up down out off very just only own
same so too if but because while during including per via etc""".split())


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9][a-z0-9+#.]*[a-z0-9+#]|[a-z0-9]", text.lower())
    return [t for t in toks if t not in STOPWORDS and len(t) > 1]


class BM25:
    """Okapi BM25 from scratch, k1 and b as in most search engines."""

    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in docs]
        self.lens = [len(d) for d in docs]
        self.avg = (sum(self.lens) / len(docs)) if docs else 0
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def score(self, query: list[str], i: int) -> float:
        d, dl = self.docs[i], self.lens[i]
        s = 0.0
        for t in set(query):
            tf = d.get(t, 0)
            if not tf:
                continue
            s += self.idf.get(t, 0) * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * dl / (self.avg or 1)))
        return s


def tfidf_cosine(query: list[str], docs: list[list[str]]) -> list[float]:
    n = len(docs) + 1
    df = Counter()
    for d in docs + [query]:
        df.update(set(d))
    idf = {t: math.log((1 + n) / (1 + f)) + 1 for t, f in df.items()}

    def vec(tokens):
        c = Counter(tokens)
        v = {t: (1 + math.log(f)) * idf[t] for t, f in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {t: x / norm for t, x in v.items()}

    q = vec(query)
    return [sum(q.get(t, 0) * x for t, x in vec(d).items()) for d in docs]


@dataclass
class Weights:
    skills: float = 0.6
    text: float = 0.25
    experience: float = 0.15


@dataclass
class Result:
    file: str
    score: float
    skill_score: float
    text_score: float
    experience_score: float
    years: float
    matched: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    missing_other: list[str] = field(default_factory=list)
    extra_skills: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def name(self) -> str:
        return os.path.basename(self.file)

    def to_dict(self) -> dict:
        return {
            "file": self.file, "score": self.score, "skill_score": self.skill_score,
            "text_score": self.text_score, "experience_score": self.experience_score, "years": self.years,
            "matched": self.matched, "missing_required": self.missing_required,
            "missing_other": self.missing_other, "extra_skills": self.extra_skills, "error": self.error,
        }


def rank(jd_text: str, files: list[str], taxonomy: Taxonomy | None = None, weights: Weights | None = None,
         method: str = "tfidf", texts: dict[str, str] | None = None) -> tuple[JobDescription, list[Result]]:
    taxonomy = taxonomy or Taxonomy.default()
    w = weights or Weights()
    jd = parse_jd(jd_text, taxonomy)
    total_w = sum(r.weight for r in jd.requirements)

    docs: list[str] = []
    ok_files: list[str] = []
    failed: list[Result] = []
    for f in files:
        try:
            text = texts[f] if texts and f in texts else extract(f)
        except ExtractError as exc:
            failed.append(Result(f, 0, 0, 0, 0, 0, error=str(exc)))
            continue
        docs.append(text)
        ok_files.append(f)

    tokens = [tokenize(d) for d in docs]
    query = tokenize(jd_text)
    if method == "bm25" and docs:
        bm = BM25(tokens)
        raw = [bm.score(query, i) for i in range(len(docs))]
        top = max(raw) or 1
        text_scores = [r / top for r in raw]
    else:
        text_scores = tfidf_cosine(query, tokens) if docs else []

    results: list[Result] = []
    for f, text, ts in zip(ok_files, docs, text_scores):
        found = taxonomy.find_with_implied(text)
        hit = [r for r in jd.requirements if any(m in found for m in r.members)]
        matched = [m for r in hit for m in r.members if m in found]
        skill_score = (sum(r.weight for r in hit) / total_w) if total_w else 0.0
        years = experience_years(work_text(text))
        if jd.min_years:
            exp_score = min(1.0, years / jd.min_years)
        else:
            exp_score = 1.0
        score = 100 * (w.skills * skill_score + w.text * ts + w.experience * exp_score) / (w.skills + w.text + w.experience)
        missing_req = [r.label for r in jd.requirements if r not in hit and r.section == "required"]
        missing_other = [r.label for r in jd.requirements if r not in hit and r.section != "required"]
        wanted = {m for r in jd.requirements for m in r.members}
        extra = sorted((s for s in found if s not in wanted and found[s] > 0), key=lambda s: -found[s])[:15]
        results.append(Result(f, round(score, 1), round(skill_score, 3), round(ts, 3), round(exp_score, 3), years,
                              sorted(set(matched), key=str.lower), missing_req, missing_other, extra))
    results.sort(key=lambda r: (-r.score, r.name))
    return jd, results + failed
