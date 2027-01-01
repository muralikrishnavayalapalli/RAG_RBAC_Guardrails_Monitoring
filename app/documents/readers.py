"""Reads text files directly, and PDF and Word files in a separate process with limits."""
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

TEXT_TYPES = (".md", ".txt")
COMPLEX_TYPES = (".pdf", ".docx")
FILE_TYPES = TEXT_TYPES + COMPLEX_TYPES
SECONDS = 30
MEMORY_MB = int(os.getenv("READER_MEMORY_MB", "150"))
EXTRACTOR = Path(__file__).with_name("extract.py")
_one_at_a_time = threading.Lock()  # the free server has little memory


class UnreadableFile(Exception):
    """The message is shown to the user."""


def read_file(name: str, data: bytes) -> str:
    kind = Path(name).suffix.lower()
    if kind in TEXT_TYPES:
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise UnreadableFile("This file is not plain text. Save it as UTF-8 text and try again.") from error
    if kind not in COMPLEX_TYPES:
        raise UnreadableFile(f"Please choose a file of this type: {', '.join(FILE_TYPES)}.")
    # The first letters must fit the name. A renamed program stops here.
    if not data.lstrip()[:5].startswith(b"%PDF-" if kind == ".pdf" else b"PK\x03\x04"):
        raise UnreadableFile(f"This is not a real {kind} file.")

    with _one_at_a_time, tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"file{kind}"
        path.write_bytes(data)
        try:
            done = subprocess.run(
                [sys.executable, "-I", str(EXTRACTOR), str(path), str(MEMORY_MB)], capture_output=True, timeout=SECONDS, cwd=folder,
                env={name: value for name, value in os.environ.items() if name in {"PATH", "SYSTEMROOT", "LANG"}},  # no keys
            )
            result = json.loads(done.stdout)
        except subprocess.TimeoutExpired as error:
            raise UnreadableFile("Reading this file took too long. Please upload a simpler one.") from error
        except ValueError as error:  # the process stopped, for example at the memory limit
            raise UnreadableFile("This file could not be read. Please save it again or upload the text.") from error
    if "error" in result:
        raise UnreadableFile(result["error"])
    return result["text"]
