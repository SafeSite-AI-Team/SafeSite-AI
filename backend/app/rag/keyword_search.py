"""Lightweight stdlib BM25 lexical retrieval over MongoDB ``document_chunks``.

Used strictly as a transparent fallback when optional semantic-embedding
dependencies (``sentence-transformers`` / ``faiss-cpu``) are unavailable, such
as on Render Free (512 MB RAM). Uses zero third-party packages and minimal RAM.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from app.schemas.ai import SourceReference

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

_STOPWORDS = frozenset(
    {
        "about",
        "after",
        "also",
        "and",
        "any",
        "are",
        "but",
        "can",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "into",
        "its",
        "may",
        "must",
        "not",
        "our",
        "should",
        "that",
        "the",
        "their",
        "there",
        "these",
        "this",
        "those",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)


def tokenize_for_search(text: str) -> list[str]:
    """Extract lowercase alphanumeric search terms while dropping common stopwords."""
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def rank_chunks_bm25(
    chunks: list[dict[str, Any]],
    *,
    query_text: str,
    top_k: int = 5,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[SourceReference]:
    """Rank authorized MongoDB chunk documents against ``query_text`` using BM25."""
    query_tokens = list(dict.fromkeys(tokenize_for_search(query_text)))
    if not chunks or not query_tokens or top_k <= 0:
        return []

    doc_term_freqs: list[Counter[str]] = []
    doc_lengths: list[int] = []
    doc_freq: Counter[str] = Counter()

    for chunk in chunks:
        tokens = tokenize_for_search(str(chunk.get("text", "")))
        tf = Counter(tokens)
        doc_term_freqs.append(tf)
        doc_lengths.append(len(tokens))
        for term in set(query_tokens):
            if tf.get(term, 0) > 0:
                doc_freq[term] += 1

    n_docs = len(chunks)
    avgdl = (sum(doc_lengths) / n_docs) if n_docs > 0 else 1.0
    if avgdl <= 0.0:
        avgdl = 1.0

    scored: list[tuple[float, dict[str, Any]]] = []
    for chunk, tf, dl in zip(chunks, doc_term_freqs, doc_lengths, strict=True):
        if dl == 0:
            continue
        raw_score = 0.0
        for term in query_tokens:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            df = doc_freq[term]
            # Standard BM25 IDF smoothed to stay strictly positive on small corpora.
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / avgdl))
            raw_score += idf * (freq * (k1 + 1.0)) / denom
        if raw_score > 0.0:
            scored.append((raw_score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    sources: list[SourceReference] = []
    for raw_score, chunk in scored[:top_k]:
        # Bounded (0, 1] monotonic score for clear citation display.
        norm_score = round(min(1.0, raw_score / (raw_score + 2.0)), 4)
        sources.append(
            SourceReference(
                document_id=str(chunk["document_id"]),
                document_title=str(chunk.get("document_title", "Untitled")),
                chunk_id=str(chunk["chunk_id"]),
                chunk_index=int(chunk.get("chunk_index", 0)),
                page_number=chunk.get("page_number"),
                score=norm_score,
                snippet=str(chunk.get("text", ""))[:600],
            )
        )
    return sources
