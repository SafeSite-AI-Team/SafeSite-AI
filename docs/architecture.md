# SafeSite AI — Architecture Overview (Phases 1–7)

## High-Level 3-Process Runtime Architecture

```mermaid
flowchart LR
    UI["React 19 + Vite + TS Frontend (frontend/)"] --> API["Process A: FastAPI Main Server (app/main.py)"]
    API --> Core["Security Headers, Auth Rate Limit, CORS, Logging, JWT/RBAC"]
    API --> Mongo["MongoDB Atlas (15 collections, 59 indexes)"]
    API --> Groq["Groq Cloud API (openai/gpt-oss-120b)"]
    API --> FAISS["FAISS CPU Vector Store (in-process, no Torch!)"]
    API -->|"JSON-Lines IPC (stdin/stdout)"| Vis["Process B: Vision Worker (app.workers.vision_worker)"]
    API -->|"JSON-Lines IPC (stdin/stdout)"| Emb["Process C: Embedding Worker (app.workers.embedding_worker)"]
    Vis --> YOLO["YOLO26n best.pt + ByteTrack (no FAISS, no DB)"]
    Emb --> ST["all-MiniLM-L6-v2 (384-d L2-norm, no FAISS, no DB)"]
    API --> Safety["Deterministic Safety Engine (PPE, Zones, Rules, Dedup)"]
    API --> Store["Local Storage (uploads, evidence, documents, reports, faiss, models)"]
```

> **OpenMP Process Isolation:** On Windows, `faiss-cpu` loads MSVC OpenMP (`libomp140.x86_64.dll`) while `torch` (`ultralytics` and `sentence-transformers`) loads Intel OpenMP (`libiomp5md.dll`). Running PyTorch-backed ML inside dedicated OS subprocess workers permanently eliminates `OMP: Error #15` without using unsafe `KMP_DUPLICATE_LIB_OK=TRUE` overrides.

## Module Responsibilities

| Module | Path | Responsibility |
| --- | --- | --- |
| Core | `backend/app/core/` | Pydantic Settings, PyMongo pool manager, structured logging & request correlation IDs, exception envelopes, Argon2id/JWT/Fernet security, RBAC dependencies, sliding-window auth rate limiter. |
| API v1 | `backend/app/api/v1/` | Routers: `health`, `auth`, `users`, `cameras` (incl. TCP `probe`), `zones`, `safety-rules`, `videos`, `workers`, `incidents`, `ai`, `documents`, `reports`. |
| Workers | `backend/app/workers/` | Versioned JSON-Lines protocol (`protocol.py`), isolated `vision_worker.py` & `embedding_worker.py`, timeout/restart-bounded clients (`clients.py`), singleton `worker_manager` (`manager.py`). |
| Vision | `backend/app/vision/` | OpenCV streaming reader (`video_reader.py`), capability-aware `UltralyticsYOLODetector` (`detector.py`), `TrackStateManager` (`tracker.py`), safe JPEG evidence store (`evidence_store.py`). |
| Safety | `backend/app/safety/` | Head/torso PPE association (`ppe_validator.py`), camera-scoped ray-casting polygon zones (`zone_geometry.py`), rule matching + temporal confirmation + cooldown deduplication (`rule_engine.py`). |
| AI | `backend/app/ai/` | `GroqService` with timeouts/retries, prompt-injection delimiters (`<untrusted_document_context>`), grounded chatbot & incident explanation prompts. |
| RAG | `backend/app/rag/` | PDF/DOCX/TXT extraction (`OCR_REQUIRED` detection), LangChain chunking, `WorkerEmbeddingProvider`, atomic `FAISSVectorStore` (`IndexIDMap2` + `.meta.json`). |
| Frontend | `frontend/src/` | React 19 + TypeScript + Vite SPA with `ErrorBoundary`, JWT `AuthContext`, RBAC navigation, Recharts dashboards, chunk-split production build, Vitest/RTL suite. |
| Training | `training/` | Google Colab GPU training notebook (`YOLO26n` on `Construction-PPE`), licensing notes, and independent test-set guide. |

## Security & Trust Boundaries

1. **Authentication & RBAC:** Argon2id password hashing, signed HS256 JWTs with unique `jti`, MongoDB TTL `revoked_tokens`, server-side role enforcement (`ADMIN` vs. `SUPERVISOR`), `extra="forbid"` on mutations to block privilege escalation.
2. **Camera Credentials:** Stream userinfo redacted in API responses/logs and encrypted at rest using Fernet (`CAMERA_ENCRYPTION_KEY`). `POST /api/v1/cameras/{camera_id}/probe` performs TCP reachability only (never logs URLs/credentials, never claims RTSP authentication or frame decode success).
3. **Worker Isolation:** Subprocesses receive a strict allowlist of OS environment variables (no `MONGODB_URI`, `JWT_SECRET_KEY`, `CAMERA_ENCRYPTION_KEY`, `GROQ_API_KEY`, or `KMP_DUPLICATE_LIB_OK`), enforce `validate_contained_path()` against approved storage directories, use no shell interpolation, cap messages at `16 MiB`, and serialize requests with bounded restart limits.
4. **LLM Guardrails:** Groq never decides safety violations or computes report statistics. Retrieved documents are delimited as untrusted reference text.
5. **HTTP Hardening:** Security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/v1/*`) and sliding-window rate limiting on `/auth/login` and `/auth/register`.

## Phased Delivery Status

- **Phase 1–4 (Complete):** Foundation, Atlas, Auth/RBAC, Cameras/Zones/Rules, Vision/Safety Pipeline, Groq AI, RAG/FAISS, Daily/Weekly Reporting.
- **Phase 5 (Complete):** React + TypeScript + Vite frontend dashboard.
- **Phase 6.1–6.8 (Complete; 6.8 awaiting real media):** Live Atlas smoke test & cleanup, YOLO26n Colab training & compatibility validation, isolated Vision + Embedding worker architecture solving Windows `OMP: Error #15`, readiness UI. *(Real raw construction image & CCTV accuracy evaluation remains blocked pending genuine licensed media.)*
- **Phase 7 (Complete):** Security headers, auth rate limiting, safe camera TCP probe, frontend `ErrorBoundary` & Vite manual chunk splitting, failure-mode tests, and deployment/operations documentation.
