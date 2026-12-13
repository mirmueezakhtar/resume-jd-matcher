"""Skills taxonomy loading and matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import resources

# Characters that can be part of a skill name, so "c" doesn't match inside "c++" or "c#".
_EDGE = r"a-zA-Z0-9+#"


def _key(term: str) -> str:
    return re.sub(r"[\s\-_/]+", " ", term.strip().lower())


def _pattern(term: str) -> str:
    parts = [re.escape(p) for p in re.split(r"[\s\-_/]+", term.strip()) if p]
    body = r"[\s\-_/]*".join(parts)
    return rf"(?<![{_EDGE}]){body}(?![{_EDGE}])"


# Having the child skill proves the parent: GitHub Actions means you've done CI/CD.
IMPLIES = {
    "GitHub Actions": ["CI/CD", "Git"], "GitLab CI": ["CI/CD", "Git"], "Jenkins": ["CI/CD"], "CircleCI": ["CI/CD"],
    "Travis CI": ["CI/CD"], "Azure DevOps": ["CI/CD"], "Argo CD": ["CI/CD", "GitOps"],
    "pytest": ["Unit testing"], "JUnit": ["Unit testing"], "Jest": ["Unit testing"], "unittest": ["Unit testing"],
    "Mocha": ["Unit testing"], "Vitest": ["Unit testing"], "TestNG": ["Unit testing"],
    "PostgreSQL": ["SQL"], "MySQL": ["SQL"], "Microsoft SQL Server": ["SQL"], "Oracle Database": ["SQL"],
    "MariaDB": ["SQL"], "SQLite": ["SQL"], "T-SQL": ["SQL"], "PL/SQL": ["SQL"],
    "AWS EC2": ["Amazon Web Services"], "AWS S3": ["Amazon Web Services"], "AWS Lambda": ["Amazon Web Services"],
    "AWS RDS": ["Amazon Web Services"], "AWS EKS": ["Amazon Web Services", "Kubernetes"], "AWS ECS": ["Amazon Web Services"],
    "Azure Functions": ["Microsoft Azure"], "Azure Kubernetes Service": ["Microsoft Azure", "Kubernetes"],
    "Google Kubernetes Engine": ["Google Cloud Platform", "Kubernetes"],
    "Django": ["Python"], "Flask": ["Python"], "FastAPI": ["Python", "REST APIs"], "Pandas": ["Python"],
    "Spring Boot": ["Java", "Spring Framework"], "Express.js": ["Node.js"], "NestJS": ["Node.js", "TypeScript"],
    "Next.js": ["React"], "React Native": ["React"], "Laravel": ["PHP"], "Ruby on Rails": ["Ruby"],
    "Docker Compose": ["Docker"], "Helm": ["Kubernetes"], "Power BI": ["Data visualization"],
    "Tableau": ["Data visualization"], "PyTorch": ["Deep learning"], "TensorFlow": ["Deep learning"],
    "Keras": ["Deep learning"], "scikit-learn": ["Machine learning"], "Wazuh": ["SIEM"], "Splunk": ["SIEM"],
    "Microsoft Sentinel": ["SIEM"], "IBM QRadar": ["SIEM"], "Burp Suite": ["Web application security"],
}

# Soft skills and spoken languages are hard to prove from a resume, so they count less.
LOW_WEIGHT_CATEGORIES = {"Soft skills": 0.4, "Spoken languages": 0.4, "Office and productivity": 0.7}


@dataclass(frozen=True)
class Skill:
    name: str
    category: str


class Taxonomy:
    def __init__(self, lines: list[str]):
        self.skills: dict[str, Skill] = {}
        self._ci: dict[str, str] = {}  # normalized term -> canonical
        self._cs: dict[str, str] = {}  # exact term -> canonical
        category = "Other"
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                head = line.lstrip("#").strip()
                if head and "|" not in head and len(head) < 60 and not head.lower().startswith(("format", "a \"#", "add ", "skills taxonomy", "names ending", "case-sensitively")):
                    category = head
                continue
            name, _, syn = line.partition("|")
            name = name.strip()
            terms = [name] + [s.strip() for s in syn.split(",") if s.strip()]
            canonical = name.rstrip("!")
            self.skills[canonical] = Skill(canonical, category)
            for t in terms:
                if t.endswith("!"):
                    self._cs[t[:-1]] = canonical
                else:
                    self._ci[_key(t)] = canonical
        self._build()

    def _build(self) -> None:
        ci = sorted(self._ci, key=len, reverse=True)
        cs = sorted(self._cs, key=len, reverse=True)
        self._ci_re = re.compile("|".join(_pattern(t) for t in ci), re.IGNORECASE) if ci else None
        self._cs_re = re.compile("|".join(_pattern(t) for t in cs)) if cs else None

    @classmethod
    def default(cls) -> "Taxonomy":
        text = resources.files("resume_jd_matcher").joinpath("data/skills.txt").read_text(encoding="utf-8")
        return cls(text.splitlines())

    @classmethod
    def from_file(cls, path: str, extend: bool = True) -> "Taxonomy":
        with open(path, encoding="utf-8") as fh:
            extra = fh.read().splitlines()
        if not extend:
            return cls(extra)
        base = resources.files("resume_jd_matcher").joinpath("data/skills.txt").read_text(encoding="utf-8")
        return cls(base.splitlines() + extra)

    def __len__(self) -> int:
        return len(self.skills)

    def spans(self, text: str) -> list[tuple[int, int, str]]:
        """Matches with positions, used to read "A or B" in job descriptions."""
        out = []
        if self._ci_re:
            out += [(m.start(), m.end(), self._ci[_key(m.group(0))]) for m in self._ci_re.finditer(text)
                    if _key(m.group(0)) in self._ci]
        if self._cs_re:
            cs_keys = {_key(k): v for k, v in self._cs.items()}
            for m in self._cs_re.finditer(text):
                if any(m.start() < e and s < m.end() for s, e, _ in out):
                    continue
                name = self._cs.get(m.group(0)) or cs_keys.get(_key(m.group(0)))
                if name:
                    out.append((m.start(), m.end(), name))
        return sorted(out)

    def find(self, text: str) -> dict[str, int]:
        """Return {canonical skill: number of mentions}."""
        found: dict[str, int] = {}
        spans: list[tuple[int, int]] = []
        if self._ci_re:
            for m in self._ci_re.finditer(text):
                name = self._ci.get(_key(m.group(0)))
                if name:
                    found[name] = found.get(name, 0) + 1
                    spans.append(m.span())
        if self._cs_re:
            cs_keys = {_key(k): v for k, v in self._cs.items()}
            for m in self._cs_re.finditer(text):
                a, b = m.span()
                # "BI" inside "Power BI" already counted as Power BI
                if any(a < e and s < b for s, e in spans):
                    continue
                name = self._cs.get(m.group(0)) or cs_keys.get(_key(m.group(0)))
                if name:
                    found[name] = found.get(name, 0) + 1
        return found

    def find_with_implied(self, text: str) -> dict[str, int]:
        found = self.find(text)
        for skill in list(found):
            for parent in IMPLIES.get(skill, []):
                found.setdefault(parent, 0)
        return found

    def category(self, name: str) -> str:
        s = self.skills.get(name)
        return s.category if s else "Other"
