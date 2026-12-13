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

    def category(self, name: str) -> str:
        s = self.skills.get(name)
        return s.category if s else "Other"
