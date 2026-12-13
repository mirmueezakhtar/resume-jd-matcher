"""Understanding the job description and a resume's experience."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .skills import LOW_WEIGHT_CATEGORIES, Taxonomy

REQUIRED_HEADINGS = re.compile(
    r"^\s*(requirements?|required( skills| qualifications)?|qualifications|must[\s-]have|what you('ll)? need|"
    r"you (have|bring)|minimum qualifications|skills required|key skills|technical skills|responsibilities)\b",
    re.I)
PREFERRED_HEADINGS = re.compile(
    r"^\s*(nice[\s-]to[\s-]have|preferred( qualifications| skills)?|bonus( points)?|good to have|plus|"
    r"it would be great|desirable|optional)\b", re.I)
OTHER_HEADINGS = re.compile(r"^\s*(about (us|the company|the role)|benefits|what we offer|perks|how to apply|salary)\b", re.I)

# Inline hints inside a line: "Docker is a plus", "(preferred)"
PREFERRED_INLINE = re.compile(r"\b(is a plus|a plus|nice to have|preferred|bonus|good to have|would be great)\b", re.I)

WEIGHT = {"required": 1.0, "general": 0.75, "preferred": 0.4}

YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|to)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+\w+){0,4}?\s*(?:experience|exp\b)", re.I)


@dataclass
class Requirement:
    """One requirement; any member satisfies it ("Django or FastAPI")."""
    members: list[str]
    section: str
    weight: float

    @property
    def label(self) -> str:
        return " or ".join(self.members)


@dataclass
class JobDescription:
    text: str
    requirements: list[Requirement] = field(default_factory=list)
    min_years: float | None = None

    @property
    def skills(self) -> dict[str, float]:
        return {r.label: r.weight for r in self.requirements}

    @property
    def section_of(self) -> dict[str, str]:
        return {r.label: r.section for r in self.requirements}

    @property
    def required(self) -> list[Requirement]:
        return [r for r in self.requirements if r.section == "required"]


_JOIN = re.compile(r"^\s*(?:\(|,|/|or|and/or|,\s*or|e\.g\.,?|such as|like)\s*$", re.I)


def _groups_in_line(line: str, taxonomy: Taxonomy) -> list[list[str]]:
    spans = taxonomy.spans(line)
    groups: list[list[str]] = []
    prev_end = None
    for start, end, name in spans:
        between = line[prev_end:start] if prev_end is not None else None
        inside_paren = line[:start].count("(") > line[:start].count(")")
        alt = between is not None and _JOIN.match(between) and (
            inside_paren or re.search(r"\bor\b|/|\(", between, re.I))
        if alt and groups:
            if name not in groups[-1]:
                groups[-1].append(name)
        else:
            groups.append([name])
        prev_end = end
    return groups


def parse_jd(text: str, taxonomy: Taxonomy) -> JobDescription:
    jd = JobDescription(text=text)
    section = "general"
    saw_heading = False
    seen: dict[tuple, Requirement] = {}
    # sentences, so "We need Python. Kafka would be great." keeps Python required
    pieces = [p for line in text.splitlines() for p in re.split(r"(?<=[.!?;])\s+(?=[A-Z])", line)]
    for line in pieces:
        stripped = line.strip().rstrip(":")
        if not stripped:
            continue
        short = len(stripped) < 60
        if short and PREFERRED_HEADINGS.match(stripped):
            section, saw_heading = "preferred", True
            continue
        if short and REQUIRED_HEADINGS.match(stripped):
            section, saw_heading = "required", True
            continue
        if short and OTHER_HEADINGS.match(stripped):
            section, saw_heading = "other", True
            continue
        sec = "preferred" if PREFERRED_INLINE.search(line) else section
        if sec == "other":
            sec = "general"
        for members in _groups_in_line(line, taxonomy):
            key = tuple(sorted(members))
            factor = max(LOW_WEIGHT_CATEGORIES.get(taxonomy.category(m), 1.0) for m in members)
            req = Requirement(members, sec, round(WEIGHT[sec] * factor, 3))
            old = seen.get(key)
            # a skill mentioned under several headings keeps its strongest one
            if old is None or WEIGHT[sec] > WEIGHT[old.section]:
                seen[key] = req
    reqs = list(seen.values())
    # drop a single skill that is already an option in a bigger group from the same JD
    grouped = {m for r in reqs if len(r.members) > 1 for m in r.members}
    reqs = [r for r in reqs if len(r.members) > 1 or r.members[0] not in grouped or r.section == "required"
            and not any(r.members[0] in g.members and g.section == "required" for g in reqs if len(g.members) > 1)]
    if not saw_heading:
        for r in reqs:
            if r.section == "general":
                r.section = "required"
                r.weight = round(WEIGHT["required"] * r.weight / WEIGHT["general"], 3)
    jd.requirements = reqs
    years = [int(m.group(1)) for m in YEARS_RE.finditer(text)]
    jd.min_years = float(min(years)) if years else None
    return jd


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE = r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+|(\d{1,2})/)?((?:19|20)\d{2})"
RANGE_RE = re.compile(_DATE + r"\s*(?:-|to|until|till)\s*(?:" + _DATE + r"|(present|current|now|date|ongoing))", re.I)
STATED_YEARS = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+){0,3}?experience", re.I)


def _month(name: str | None, num: str | None, default: int) -> int:
    if name:
        return _MONTHS.get(name[:3].lower(), default)
    if num and 1 <= int(num) <= 12:
        return int(num)
    return default


def experience_years(text: str, today: dt.date | None = None) -> float:
    """Total years from date ranges, overlaps merged. Falls back to "X years of experience"."""
    today = today or dt.date.today()
    spans = []
    for m in RANGE_RE.finditer(text):
        m1, n1, y1, m2, n2, y2, now = m.groups()
        start = int(y1) * 12 + _month(m1, n1, 1) - 1
        if now:
            end = today.year * 12 + today.month - 1
        else:
            end = int(y2) * 12 + _month(m2, n2, 12) - 1
        if end < start or end - start > 50 * 12:
            continue
        spans.append((start, end + 1))
    if spans:
        spans.sort()
        merged = [list(spans[0])]
        for s, e in spans[1:]:
            if s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        months = sum(e - s for s, e in merged)
        from_ranges = months / 12
    else:
        from_ranges = 0.0
    stated = [float(x) for x in STATED_YEARS.findall(text)]
    return round(max([from_ranges] + stated), 1)


def education_section_spans(text: str) -> list[tuple[int, int]]:
    """Rough location of the Education section, so degree years aren't counted as work."""
    spans = []
    for m in re.finditer(r"^\s*(education|academic|qualifications)\b.*$", text, re.I | re.M):
        nxt = re.search(r"^\s*(experience|work|employment|projects|skills|certifications?)\b", text[m.end():], re.I | re.M)
        spans.append((m.start(), m.end() + (nxt.start() if nxt else len(text) - m.end())))
    return spans


def work_text(text: str) -> str:
    out, last = [], 0
    for s, e in education_section_spans(text):
        out.append(text[last:s])
        last = e
    out.append(text[last:])
    return "".join(out)
