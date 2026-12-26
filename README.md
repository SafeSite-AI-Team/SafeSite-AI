# SafeSite AI

Intelligent construction-site safety monitoring and incident management system combining computer vision, safety rule validation, Generative AI, and Retrieval-Augmented Generation (RAG).

## Project Status

- **Phase 1 — Backend Foundation:** Completed & verified (FastAPI, Pydantic Settings, live MongoDB Atlas connection via PyMongo, health checks, CORS, structured logging, error handlers).
- **Phase 2 — Authentication, RBAC & Safety Configuration:** Completed & verified (Argon2id hashing, JWT bearer auth with logout revocation, ADMIN/SUPERVISOR RBAC, encrypted camera stream credentials, polygon safety zones, safety rules configuration APIs, live ADMIN account created).
- **Phase 3 — Computer Vision, Video Processing & Safety Detection:** Completed (OpenCV streaming video upload & processing, capability-aware YOLO + ByteTrack detector interface, PPE association, polygon zone evaluation, temporal validation & incident deduplication, protected JPEG evidence storage). *Note: Real YOLO PPE inference requires installing `ultralytics` and supplying a custom-trained PPE `.pt` model via `YOLO_MODEL_PATH`.*
- **Phase 4 — Generative AI, RAG, Safety Chatbot & Intelligent Reporting:** Completed & verified (Groq Cloud integration using `openai/gpt-oss-120b`, PDF/DOCX/TXT ingestion with scanned-PDF `OCR_REQUIRED` detection, LangChain chunking, `FAISS CPU` cosine-similarity index with atomic persistence, real `sentence-transformers` `all-MiniLM-L6-v2` verification, RBAC-scoped grounded chatbot with prompt-injection defenses, cached AI incident explanations, deterministic daily/weekly safety reports).
- **Phase 5 — Frontend Dashboard (React + TypeScript + Vite):** Implemented in [frontend/](frontend/README.md) with dark navy, white, and safety-orange industrial UI, JWT auth & RBAC navigation, camera/zone/rule/video/incident/document/report/chatbot/user/profile modules wired exclusively to existing FastAPI endpoints.
- **Phase 6 — Extended Integrations (Notifications, WebSockets, Live Streams):** Planned after Phase 5 approval.

## Repository Structure

```text
SafeSite_AI/
├── backend/            # FastAPI backend service
│   ├── app/            # Application packages (core, api, schemas, models, services, vision, safety, ai, rag, utils)
│   ├── storage/        # Runtime directories (uploads, evidence, reports, faiss)
│   ├── tests/          # Automated Pytest suite
│   ├── .env.example    # Environment configuration template
│   ├── pyproject.toml  # Pytest & Ruff configuration
│   ├── requirements.txt
│   └── README.md
├── frontend/           # React + TypeScript + Vite frontend (Phase 5)
│   ├── src/            # API clients, AuthContext, layout, UI components, pages, tests
│   ├── .env.example    # Frontend environment template (VITE_API_BASE_URL)
│   ├── package.json
│   └── README.md
├── docs/
│   └── architecture.md # System architecture and phased roadmap
├── .gitignore
└── README.md
```

## Quick Start (Frontend)

See [frontend/README.md](frontend/README.md) for full configuration and test commands.

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Frontend runs at `http://127.0.0.1:5173` (matching the backend's default CORS origins).

## Quick Start (Backend)

See [backend/README.md](backend/README.md) for full setup, MongoDB Atlas configuration, testing, and startup commands.

```powershell
cd backend
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Interactive API documentation is available at:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Backend Guide](backend/README.md)
