"""Text, CSV, JSON and HTML reports."""

from __future__ import annotations

import csv
import html
import io
import json

from .jd import JobDescription
from .ranker import Result


def render_text(jd: JobDescription, results: list[Result], top: int | None = None, details: int = 3) -> str:
    out = []
    req = [r.label for r in jd.requirements if r.section == "required"]
    nice = [r.label for r in jd.requirements if r.section != "required"]
    out.append(f"Job asks for {len(req)} required and {len(nice)} other skill groups"
               + (f", {jd.min_years:g}+ years of experience." if jd.min_years else "."))
    out.append("")
    out.append(f"{'#':>2}  {'score':>5}  {'skills':>6}  {'text':>5}  {'years':>5}  resume")
    shown = [r for r in results if not r.error][: top or None]
    for i, r in enumerate(shown, 1):
        out.append(f"{i:>2}  {r.score:>5.1f}  {r.skill_score * 100:>5.0f}%  {r.text_score:>5.2f}  {r.years:>5.1f}  {r.name}")
    for r in results:
        if r.error:
            out.append(f" -      -       -      -      -  {r.name}  (skipped: {r.error})")
    for i, r in enumerate(shown[:details], 1):
        out.append("")
        out.append(f"#{i} {r.name}")
        out.append(f"   has:     {', '.join(r.matched) or '-'}")
        out.append(f"   missing: {', '.join(r.missing_required) or 'none of the required skills'}")
        if r.missing_other:
            out.append(f"   also not found: {', '.join(r.missing_other)}")
    return "\n".join(out)


def render_csv(results: list[Result]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "file", "score", "skill_match", "text_similarity", "years", "matched",
                "missing_required", "missing_other", "error"])
    rank = 0
    for r in results:
        if not r.error:
            rank += 1
        w.writerow([rank if not r.error else "", r.file, r.score, r.skill_score, r.text_score, r.years,
                    "; ".join(r.matched), "; ".join(r.missing_required), "; ".join(r.missing_other), r.error or ""])
    return buf.getvalue()


def render_json(jd: JobDescription, results: list[Result]) -> str:
    return json.dumps({
        "job": {
            "min_years": jd.min_years,
            "requirements": [{"skills": r.members, "section": r.section, "weight": r.weight} for r in jd.requirements],
        },
        "results": [r.to_dict() for r in results],
    }, indent=2)


def render_html(jd: JobDescription, results: list[Result], title: str = "Resume ranking") -> str:
    e = html.escape
    rows = []
    for i, r in enumerate([r for r in results if not r.error], 1):
        pct = max(0, min(100, r.score))
        chips = "".join(f'<span class="chip ok">{e(s)}</span>' for s in r.matched)
        miss = "".join(f'<span class="chip miss">{e(s)}</span>' for s in r.missing_required)
        other = "".join(f'<span class="chip opt">{e(s)}</span>' for s in r.missing_other)
        rows.append(f"""<tr><td class="n">{i}</td><td><b>{e(r.name)}</b></td>
<td class="n"><div class="bar"><span style="width:{pct}%"></span></div>{r.score:.1f}</td>
<td class="n">{r.skill_score * 100:.0f}%</td><td class="n">{r.text_score:.2f}</td><td class="n">{r.years:g}</td>
<td>{chips}{miss}{other}</td></tr>""")
    skipped = "".join(f"<li>{e(r.name)}: {e(r.error)}</li>" for r in results if r.error)
    reqs = "".join(f'<li><b>{e(r.label)}</b> <small>{r.section}, weight {r.weight:g}</small></li>' for r in jd.requirements)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)}</title>
<style>
body{{font-family:system-ui,Segoe UI,Roboto,sans-serif;margin:24px;color:#1b1f24;max-width:1200px}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#57606a;margin:0 0 18px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{border-bottom:1px solid #e5e7eb;padding:8px;vertical-align:top;text-align:left}}
th{{background:#f6f8fa;font-size:12px;color:#57606a;text-transform:uppercase;letter-spacing:.04em}}
td.n{{white-space:nowrap;font-variant-numeric:tabular-nums}} td b{{white-space:nowrap}}
.bar{{display:inline-block;width:70px;height:8px;background:#eef1f4;border-radius:4px;margin-right:8px;vertical-align:middle;overflow:hidden}}
.bar span{{display:block;height:100%;background:#2563eb}}
.chip{{display:inline-block;padding:1px 7px;margin:2px;border-radius:10px;font-size:12px}}
.ok{{background:#dcfce7;color:#14532d}} .miss{{background:#fee2e2;color:#7f1d1d}} .opt{{background:#f3f4f6;color:#6b7280}}
details{{margin:14px 0}} small{{color:#6b7280}}
</style></head><body>
<h1>{e(title)}</h1>
<p class="sub">{len([r for r in results if not r.error])} resumes ranked. Green: skills found. Red: required skills not found. Grey: nice-to-have not found.{f" Job asks for {jd.min_years:g}+ years." if jd.min_years else ""}</p>
<table><thead><tr><th>#</th><th>Resume</th><th>Score</th><th>Skills</th><th>Text</th><th>Years</th><th>Skills</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>
<details><summary>What the job description asks for</summary><ul>{reqs}</ul></details>
{f"<details open><summary>Skipped files</summary><ul>{skipped}</ul></details>" if skipped else ""}
</body></html>"""
