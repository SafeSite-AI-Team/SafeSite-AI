"""Overlapping text chunking using LangChain text splitters."""

from __future__ import annotations

from dataclasses import dataclass

from app.rag.document_loader import ExtractedSegment


@dataclass(frozen=True, slots=True)
class TextChunk:
    """Single overlapping chunk preserving source document and page metadata."""

    chunk_id: str
    document_id: str
    document_title: str
    chunk_index: int
    page_number: int | None
    text: str
    char_count: int


def chunk_segments(
    segments: list[ExtractedSegment],
    *,
    document_id: str,
    document_title: str,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[TextChunk]:
    """Split extracted segments into overlapping chunks with deterministic chunk IDs."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )

    chunks: list[TextChunk] = []
    chunk_index = 0
    for segment in segments:
        if not segment.text.strip():
            continue
        pieces = splitter.split_text(segment.text)
        for piece in pieces:
            cleaned = piece.strip()
            if not cleaned:
                continue
            chunk_id = f"{document_id}_c{chunk_index:04d}"
            chunks.append(
                TextChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    document_title=document_title,
                    chunk_index=chunk_index,
                    page_number=segment.page_number,
                    text=cleaned,
                    char_count=len(cleaned),
                )
            )
            chunk_index += 1

    return chunks
