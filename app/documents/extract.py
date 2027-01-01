"""Turns a PDF or Word file into text. It runs as a separate program with its own limits (see readers.py).

A damaged or hostile file can only stop this small process, never the API.
    python -I extract.py file.pdf 150     -> JSON {"text": ...} or {"error": ...}
"""
import json
import re
import sys
import zipfile
from xml.etree import ElementTree

MAX_PAGES = 100
MAX_XML = 20 * 1024 * 1024  # a small .docx can become gigabytes when it is unpacked
MAX_TEXT = 1_000_000
MAX_SECONDS = 30
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class CannotRead(Exception):
    pass


def read_pdf(path: str) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise CannotRead("This PDF has a password. Please save it without one.")
        if len(reader.pages) > MAX_PAGES:
            raise CannotRead(f"This PDF has {len(reader.pages)} pages. The limit is {MAX_PAGES}.")
        pages, size = [], 0
        for page in reader.pages:
            pages.append((page.extract_text() or "").strip())
            size += len(pages[-1])
            if size > MAX_TEXT:
                break
    except PyPdfError as error:
        raise CannotRead("This PDF is damaged and cannot be read.") from error
    text = "\n\n".join(filter(None, pages))
    text = re.sub(r"(?m)^\s*[\uf0b7\u2022\u25aa]\s*", "- ", text)  # list points
    if len(re.findall(r"\w", text)) < 20:
        raise CannotRead("This PDF contains only pictures, for example a scan. Please upload a PDF with real text.")
    return text


def _text_of(element) -> str:
    parts = []
    for item in element.iter():
        if item.tag == f"{WORD}t":
            parts.append(item.text or "")
        elif item.tag == f"{WORD}tab":
            parts.append(" ")
        elif item.tag == f"{WORD}br":
            parts.append("\n")
    return "".join(parts).strip()


def _paragraph(element) -> str:
    text = _text_of(element)
    style = element.find(f"{WORD}pPr/{WORD}pStyle")
    name = style.get(f"{WORD}val", "").lower() if style is not None else ""
    heading = re.fullmatch(r"(?:heading|berschrift)(\d)", name)
    if text and (heading or name == "title"):
        return f"{'#' * (int(heading[1]) if heading else 1)} {' '.join(text.split())}"
    return f"- {text}" if text and element.find(f"{WORD}pPr/{WORD}numPr") is not None else text


def _table(element) -> str:
    rows = [
        [" ".join(_text_of(cell).split()).replace("|", "/") for cell in row.findall(f"{WORD}tc")]
        for row in element.findall(f"{WORD}tr")
    ]
    lines = [f"| {' | '.join(row)} |" for row in rows if row]
    if lines:
        lines.insert(1, "|" + "---|" * len(rows[0]))
    return "\n".join(lines)


def read_docx(path: str) -> str:
    try:
        with zipfile.ZipFile(path) as archive, archive.open("word/document.xml") as part:
            xml = part.read(MAX_XML + 1)
        if len(xml) > MAX_XML:
            raise CannotRead("This Word file is too large.")
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
            raise CannotRead("This Word file contains something unusual and cannot be read.")
        body = ElementTree.fromstring(xml).find(f"{WORD}body")
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError, NotImplementedError) as error:
        raise CannotRead("This is not a readable Word file (.docx). It may be damaged or have a password.") from error
    blocks, pending = [], list(body if body is not None else [])
    while pending:
        item = pending.pop(0)
        if item.tag == f"{WORD}p":
            blocks.append(_paragraph(item))
        elif item.tag == f"{WORD}tbl":
            blocks.append(_table(item))
        elif item.tag == f"{WORD}sdt":  # a content control, for example a form field
            pending = list(item.find(f"{WORD}sdtContent") or []) + pending
    text = "\n\n".join(filter(None, blocks))
    text = re.sub(r"(?m)^(- .*)\n\n(?=- )", r"\1\n", text)
    if not text:
        raise CannotRead("This Word file contains no text.")
    return text


def _limit_this_process(megabytes: int) -> None:
    """Linux only. On Windows the time limit in readers.py still works."""
    try:
        import resource

        with open("/proc/self/oom_score_adj", "w") as file:
            file.write("1000")  # if the server has no memory left, Linux stops this process and not the API
        resource.setrlimit(resource.RLIMIT_AS, (megabytes * 1024 * 1024, megabytes * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (MAX_SECONDS, MAX_SECONDS))
    except (ImportError, ValueError, OSError):
        pass


def main() -> None:
    _limit_this_process(int(sys.argv[2]))
    path = sys.argv[1]
    try:
        text = read_pdf(path) if path.lower().endswith(".pdf") else read_docx(path)
        result = {"text": text[:MAX_TEXT]}
    except CannotRead as error:
        result = {"error": str(error)}
    except MemoryError:
        result = {"error": "This file needs too much memory. Please upload a simpler one, or the text."}
    sys.stdout.buffer.write(json.dumps(result).encode("ascii"))


if __name__ == "__main__":
    main()
