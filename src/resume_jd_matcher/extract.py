"""Get plain text out of resumes: .txt, .md, .docx and .pdf (with pypdf)."""

from __future__ import annotations

import os
import re
import zipfile
from xml.etree import ElementTree as ET

SUPPORTED = (".txt", ".md", ".docx", ".pdf")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ExtractError(Exception):
    pass


def read_text_file(path: str) -> str:
    with open(path, "rb") as fh:
        data = fh.read()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            if enc == "utf-16" and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_docx(path: str) -> str:
    """Paragraphs and table cells from word/document.xml, no python-docx needed."""
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ExtractError(f"{path}: not a valid .docx file") from exc
    root = ET.fromstring(xml)
    lines = []
    for p in root.iter(_W + "p"):
        parts = []
        for node in p.iter():
            if node.tag == _W + "t" and node.text:
                parts.append(node.text)
            elif node.tag in (_W + "tab",):
                parts.append("\t")
            elif node.tag in (_W + "br", _W + "cr"):
                parts.append("\n")
        line = "".join(parts).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def read_pdf(path: str) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ExtractError("reading PDF needs pypdf: pip install 'resume-jd-matcher[pdf]'") from exc
    try:
        reader = PdfReader(path)
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # pypdf raises many different errors on broken files
        raise ExtractError(f"{path}: could not read PDF ({exc})") from exc
    if not text.strip():
        raise ExtractError(f"{path}: PDF has no text layer (scanned image?), OCR it first")
    return text


def extract(path: str) -> str:
    if not os.path.isfile(path):
        raise ExtractError(f"file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".txt", ".md"):
        text = read_text_file(path)
    elif ext == ".docx":
        text = read_docx(path)
    elif ext == ".pdf":
        text = read_pdf(path)
    elif ext == ".doc":
        raise ExtractError(f"{path}: old .doc format, save it as .docx or .pdf")
    else:
        raise ExtractError(f"{path}: unsupported file type {ext}")
    # PDFs often break words with hyphen + newline, and use odd spaces
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = text.replace(" ", " ").replace("–", "-").replace("—", "-")
    return text


def find_resumes(folder: str) -> list[str]:
    if os.path.isfile(folder):
        return [folder]
    if not os.path.isdir(folder):
        raise ExtractError(f"not found: {folder}")
    out = []
    for name in sorted(os.listdir(folder)):
        if name.startswith((".", "~$")):
            continue
        if os.path.splitext(name)[1].lower() in SUPPORTED + (".doc",):
            out.append(os.path.join(folder, name))
    return out
