"""Document and dataset loading primitives (real extraction; no mocks)."""
from __future__ import annotations

from pathlib import Path

from app.services.processing.text import count_tokens, normalise_whitespace


class ExtractionError(RuntimeError):
    pass


def extract_pypdf(path: Path) -> tuple[str, dict]:
    if path.suffix.lower() != ".pdf":
        raise ExtractionError("pypdf extractor only handles PDF files")
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [p.extract_text() or "" for p in reader.pages]
    text = normalise_whitespace("\n\n".join(pages))
    if len(text) < 20:
        raise ExtractionError("pypdf produced no usable text (scanned PDF or unsupported encoding)")
    return text, {"pages": len(pages)}


def extract_pdfium(path: Path) -> tuple[str, dict]:
    if path.suffix.lower() != ".pdf":
        raise ExtractionError("PDFium extractor only handles PDF files")
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    pages = []
    for i in range(len(pdf)):
        page = pdf[i]
        tp = page.get_textpage()
        pages.append(tp.get_text_range())
        tp.close()
        page.close()
    pdf.close()
    text = normalise_whitespace("\n\n".join(pages))
    if len(text) < 20:
        raise ExtractionError("PDFium produced no usable text")
    return text, {"pages": len(pages)}


def extract_raw(path: Path) -> tuple[str, dict]:
    if path.suffix.lower() == ".pdf":
        raise ExtractionError("raw decoder cannot read PDF binary content")
    data = path.read_bytes()
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - latin-1 never fails
        raise ExtractionError("could not decode file")
    text = normalise_whitespace(text)
    if not text:
        raise ExtractionError("file is empty")
    return text, {"encoding": enc}


EXTRACTORS = {
    "local/pypdf-extractor": extract_pypdf,
    "local/pdfium-extractor": extract_pdfium,
    "local/raw-text-decoder": extract_raw,
}


def quick_token_count(path: Path, kind: str) -> int:
    """Used at understanding time to size estimates. Best effort; returns 0 on failure."""
    try:
        if kind == "pdf":
            text, _ = extract_pypdf(path)
        else:
            text = path.read_text(encoding="utf-8", errors="ignore")
        return count_tokens(text)
    except Exception:
        return 0


def load_csv(path: Path):
    import pandas as pd

    try:
        df = pd.read_csv(path)
    except Exception as e:
        raise ExtractionError(f"CSV parse failed: {e}") from e
    if df.empty:
        raise ExtractionError("CSV has no rows")
    return df
