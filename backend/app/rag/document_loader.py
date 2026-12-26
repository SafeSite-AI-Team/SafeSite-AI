"""Safe text extraction for PDF, DOCX, and TXT construction safety documents.

Explicitly detects scanned / image-only PDFs and reports ``OCR_REQUIRED`` rather
than silently indexing empty text. Enforces maximum extracted character bounds.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class DocumentExtractionError(RuntimeError):
    """Raised when a document cannot be parsed or exceeds extraction limits."""


@dataclass(frozen=True, slots=True)
class ExtractedSegment:
    """Single extracted text segment (page for PDF, logical body for DOCX/TXT)."""

    text: str
    page_number: int | None = None


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Result of extracting readable text from a safety document."""

    segments: list[ExtractedSegment]
    page_count: int | None
    char_count: int
    ocr_required: bool = False
    truncated: bool = False


def extract_document_text(
    file_path: Path,
    *,
    extension: str,
    max_chars: int = 500_000,
) -> ExtractionResult:
    """Extract normalized readable text segments from a PDF, DOCX, or TXT file."""
    if not file_path.is_file():
        raise DocumentExtractionError(f"Document file not found: {file_path.name}")

    ext = extension.lower()
    if ext == ".pdf":
        return _extract_pdf(file_path, max_chars=max_chars)
    if ext == ".docx":
        return _extract_docx(file_path, max_chars=max_chars)
    if ext == ".txt":
        return _extract_txt(file_path, max_chars=max_chars)
    raise DocumentExtractionError(f"Unsupported document format: '{ext}'.")


def _extract_pdf(file_path: Path, *, max_chars: int) -> ExtractionResult:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise DocumentExtractionError("The 'pypdf' package is not installed.") from exc

    try:
        reader = PdfReader(str(file_path))
        if getattr(reader, "is_encrypted", False):
            raise DocumentExtractionError("Encrypted PDF documents are not supported.")
        pages = list(reader.pages)
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError(f"Failed to read PDF document: {type(exc).__name__}") from exc

    if not pages:
        return ExtractionResult(
            segments=[],
            page_count=0,
            char_count=0,
            ocr_required=True,
        )

    segments: list[ExtractedSegment] = []
    total_chars = 0
    truncated = False

    for page_idx, page in enumerate(pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception:
            raw_text = ""
        cleaned = "\n".join(line.strip() for line in raw_text.splitlines() if line.strip()).strip()
        if not cleaned:
            continue

        remaining = max_chars - total_chars
        if remaining <= 0:
            truncated = True
            break
        if len(cleaned) > remaining:
            cleaned = cleaned[:remaining]
            truncated = True

        segments.append(ExtractedSegment(text=cleaned, page_number=page_idx))
        total_chars += len(cleaned)
        if truncated:
            break

    if total_chars == 0:
        return ExtractionResult(
            segments=[],
            page_count=len(pages),
            char_count=0,
            ocr_required=True,
        )

    return ExtractionResult(
        segments=segments,
        page_count=len(pages),
        char_count=total_chars,
        ocr_required=False,
        truncated=truncated,
    )


def _extract_docx(file_path: Path, *, max_chars: int) -> ExtractionResult:
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentExtractionError("The 'python-docx' package is not installed.") from exc

    try:
        doc = Document(str(file_path))
    except Exception as exc:
        raise DocumentExtractionError(
            f"Failed to read DOCX document: {type(exc).__name__}"
        ) from exc

    parts: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    joined = "\n".join(parts).strip()
    if not joined:
        raise DocumentExtractionError("DOCX document contains no readable text.")

    truncated = False
    if len(joined) > max_chars:
        joined = joined[:max_chars]
        truncated = True

    return ExtractionResult(
        segments=[ExtractedSegment(text=joined, page_number=None)],
        page_count=None,
        char_count=len(joined),
        ocr_required=False,
        truncated=truncated,
    )


def _extract_txt(file_path: Path, *, max_chars: int) -> ExtractionResult:
    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        raise DocumentExtractionError(f"Failed to read TXT document: {type(exc).__name__}") from exc

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1", errors="replace")

    cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()
    if not cleaned:
        raise DocumentExtractionError("TXT document contains no readable text.")

    truncated = False
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
        truncated = True

    return ExtractionResult(
        segments=[ExtractedSegment(text=cleaned, page_number=None)],
        page_count=None,
        char_count=len(cleaned),
        ocr_required=False,
        truncated=truncated,
    )
