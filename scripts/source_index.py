"""Index and locate paper evidence. Python 3.8+."""
import argparse
import bisect
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata

NUMBER = re.compile(
    r"(?<![a-zA-Z0-9_.])(?P<value>[+−-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?)"
    r"(?P<magnitude>(?-i:[kKMB]))?[ \t]*(?P<scale>%|个百分点|percentage points?)?(?![a-zA-Z0-9_]|\.\d)",
    re.IGNORECASE,
)
WORD = re.compile(r"\S+")
MAGNITUDE = {"k": 1_000, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalized(text):
    text = unicodedata.normalize("NFC", text).replace("\u00ad", "")
    return " ".join(text.split())


def text_of(path, raw):
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return raw.decode("utf-8-sig"), "utf8"
    if suffix != ".pdf":
        raise ValueError("index expects a PDF, TXT or Markdown file")
    error = ""
    if shutil.which("pdftotext"):
        result = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", str(path.resolve()), "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
        )
        if result.returncode == 0:
            return result.stdout, "poppler"
        error = result.stderr.strip()[:400]
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError as exc:
            raise ValueError(error or "PDF indexing needs Poppler or PyMuPDF; use verified TXT fallback") from exc
    with pymupdf.open(str(path)) as doc:
        if doc.needs_pass:
            raise ValueError("PDF requires a password; request an authorized readable source")
        return "\f".join(page.get_text() for page in doc), "pymupdf"


def build_index(path, source_id):
    raw = path.read_bytes()
    text, engine = text_of(path, raw)
    if engine == "poppler" and text.endswith("\f"):
        text = text[:-1]
    pages = [chunk.splitlines() for chunk in text.split("\f")]
    label = "pdf_page" if path.suffix.lower() == ".pdf" else "text_part"
    return {
        "source_id": source_id, "file": path.name, "sha256": hashlib.sha256(raw).hexdigest(),
        "locator_type": label, "engine": engine,
        "pages": [
            {
                "number": i, "lines": lines,
                "needs_visual_review": sum(c.isalnum() for line in lines for c in line) < 30,
            }
            for i, lines in enumerate(pages, start=1)
        ],
    }


def line_hits(lines, phrase):
    # Map positions in a whitespace-normalized page back to original line numbers.
    parts, offsets, numbers = [], [], []
    offset = 0
    for i, line in enumerate(lines, start=1):
        part = normalized(line)
        if part:
            offsets.append(offset)
            numbers.append(i)
            parts.append(part)
            offset += len(part) + 1
    joined = " ".join(parts)
    for hit in re.finditer(re.escape(normalized(phrase)), joined, flags=re.IGNORECASE):
        start = numbers[bisect.bisect_right(offsets, hit.start()) - 1]
        end = numbers[bisect.bisect_right(offsets, hit.end() - 1) - 1]
        yield start, end


def numbers_in(text):
    values = {}
    for match in NUMBER.finditer(normalized(text)):
        value = match["value"].replace(",", "").replace("−", "-")
        scale = (match["scale"] or "").lower()
        scale = scale if scale in {"", "%"} else "pp"
        value = Decimal(value) * MAGNITUDE.get(match["magnitude"], 1)
        values[(value, scale)] = match[0].strip()
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    index_cli = commands.add_parser("index")
    index_cli.add_argument("paper")
    index_cli.add_argument("output")
    index_cli.add_argument("--id", required=True, dest="source_id")
    view_cli = commands.add_parser("view")
    view_cli.add_argument("index")
    view_cli.add_argument("page", type=int)
    find_cli = commands.add_parser("find")
    find_cli.add_argument("index")
    find_cli.add_argument("phrase")
    args = parser.parse_args()
    try:
        if args.action == "index":
            data = build_index(Path(args.paper), args.source_id)
            write_json(args.output, data)
            low = [page["number"] for page in data["pages"] if page["needs_visual_review"]]
            print(json.dumps({"pages": len(data["pages"]), "engine": data["engine"], "review_pages": low}))
        elif args.action == "view":
            pages = read_json(args.index)["pages"]
            if not 1 <= args.page <= len(pages):
                raise ValueError("page is outside index")
            for number, line in enumerate(pages[args.page - 1]["lines"], start=1):
                print(f"{number:>4} {line}")
        elif args.action == "find":
            if not normalized(args.phrase):
                raise ValueError("phrase must be nonempty")
            data = read_json(args.index)
            for page in data["pages"]:
                for start, end in line_hits(page["lines"], args.phrase):
                    quote = " ".join(page["lines"][start - 1:end]).strip()
                    print(json.dumps({
                        "source": data["source_id"], "page": page["number"],
                        "start": start, "end": end, "quote": quote,
                    }, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"evidence: {exc}\n")


if __name__ == "__main__":
    main()
