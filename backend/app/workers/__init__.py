"""Isolated subprocess workers for PyTorch-backed YOLO vision and embeddings.

Keeping ``ultralytics``/``torch`` and ``sentence-transformers``/``torch`` in
separate OS processes prevents Windows OpenMP conflicts with ``faiss-cpu`` in
the main FastAPI process without resorting to unsafe ``KMP_DUPLICATE_LIB_OK``.
"""
