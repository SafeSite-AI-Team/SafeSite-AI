# SafeSite AI — Backend

FastAPI backend service for SafeSite AI. Implements **Phase 1 (Backend Foundation)**, **Phase 2 (Authentication, User Management, RBAC & Safety Configuration)**, **Phase 3 (Computer Vision, Video Processing & Safety Detection)**, and **Phase 4 (Generative AI, RAG, Safety Chatbot & Intelligent Reporting)**.

> **Scope note:** The React + Vite frontend is not implemented yet. Real PPE inference requires installing `ultralytics` and configuring `YOLO_MODEL_PATH`. Real local semantic embeddings require installing `sentence-transformers` (`all-MiniLM-L6-v2`). Groq Cloud (`openai/gpt-oss-120b`) is configured and verified via `backend/.env`.

## Features Implemented

### Phase 1 — Backend Foundation
- Application factory (`app/main.py`) with lifespan startup/shutdown hooks.
- Pydantic Settings (`app/core/config.py`) with masked `SecretStr` values and `hide_input_in_errors=True`.
- Thread-safe pooled MongoDB Atlas manager (`app/core/database.py`) with credential-safe error redaction.
- Structured logging (`console` / `json`) with `X-Request-ID` correlation IDs.
- Centralized exception handling (`app/core/exceptions.py`).
- Health endpoints: `GET /`, `GET /health`, `GET /api/v1/health`, `GET /api/v1/health/db`.

### Phase 2 — Auth, RBAC & Safety Configuration
- **Authentication (`/api/v1/auth`):**
  - Argon2id password hashing (`pwdlib[argon2]`).
  - Signed JWT access tokens (`PyJWT`) with `jti`, expiration, and revocation on logout via `revoked_tokens` (TTL index).
  - Public registration strictly assigns `SUPERVISOR` (role field rejected on public registration and self-service profile updates).
- **RBAC (`app/core/dependencies.py`):**
  - `ADMIN`: full user, camera, zone, and safety rule management.
  - `SUPERVISOR`: views assigned cameras, zones belonging to assigned cameras, enabled safety rules, and manages own profile/password.
- **Users (`/api/v1/users`):** supervisor creation, paginated listing, profile self-service, role changes, activation/deactivation, safe delete (guards against self-lockout and removing the last active admin).
- **Cameras (`/api/v1/cameras`):** CRUD, supervisor assignment, status updates (defaults to `UNKNOWN`), URL credential redaction, and Fernet symmetric encryption for stream credentials (`CAMERA_ENCRYPTION_KEY`).
- **Safety Zones (`/api/v1/zones`):** polygon zone definitions (`RESTRICTED`, `DANGER`, `SAFE`, `MACHINERY`) with vertex validation (≥ 3 distinct finite non-negative points) linked to existing cameras.
- **Safety Rules (`/api/v1/safety-rules`):** rule configuration (`HELMET_COMPLIANCE`, `REFLECTIVE_JACKET_COMPLIANCE`, `RESTRICTED_AREA_ENTRY`, `DANGER_ZONE_ENTRY`, `MISSING_PPE`, `CUSTOM`) with severities (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) and reference validation.
- **Admin Bootstrap CLI (`app/services/bootstrap_admin.py`):** reads `ADMIN_BOOTSTRAP_*` env vars or prompts interactively; zero hardcoded default credentials.

### Phase 3 — Computer Vision, Video Processing & Safety Detection
- **Video Upload & Management (`/api/v1/videos`):** chunked streaming uploads (`python-multipart`), extension/MIME/size validation, path-traversal protection, UUID-based disk filenames under `storage/uploads/`, OpenCV metadata probing (`width`, `height`, `fps`, `frame_count`, `duration_seconds`), corrupt-file rejection, and RBAC camera scoping.
- **Streaming Frame Processing (`app/vision/`):**
  - `video_reader.py` — streams frames at `VIDEO_FRAME_INTERVAL` without loading whole videos into memory.
  - `detector.py` — lazy-loading `UltralyticsYOLODetector` behind the `ObjectDetector` protocol, with explicit `ModelCapabilities` inspection (`person`, `helmet`/`no-helmet`, `vest`/`no-vest`) so generic COCO weights are **never** assumed to detect PPE.
  - `tracker.py` — `TrackStateManager` managing temporary ByteTrack IDs and occlusion pruning (track IDs are not verified employee identities).
  - `evidence_store.py` — saves annotated JPEG frames to `storage/evidence/` with UUID filenames and path-containment checks (no binary blobs stored in MongoDB).
- **Safety Engine (`app/safety/`):**
  - `ppe_validator.py` — head/torso bounding-box containment heuristics; reports `unsupported` whenever the loaded model lacks helmet/vest classes.
  - `zone_geometry.py` — deterministic ray-casting point-in-polygon checks (supports normalized `[0..1]` or pixel coords) scoped strictly to `camera_id` and ignoring `SAFE` / disabled zones.
  - `rule_engine.py` — matches findings to active `safety_rules` in MongoDB, applies `TemporalIncidentValidator` (`PPE_TEMPORAL_WINDOW_FRAMES`), and deduplicates continuous violations (`INCIDENT_DEDUP_COOLDOWN_SECONDS`).
- **Incidents & Protected Evidence (`/api/v1/incidents`):** filterable paginated incident list, workflow status updates (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `DISMISSED`), evidence metadata listing, and RBAC-protected image download.

#### Phase 3 Environment Variables

```env
YOLO_MODEL_PATH=                       # Path to a trained YOLO .pt weights file
YOLO_CONFIDENCE_THRESHOLD=0.35
YOLO_IOU_THRESHOLD=0.45
YOLO_TRACKER=bytetrack.yaml
VIDEO_MAX_UPLOAD_MB=200
VIDEO_ALLOWED_EXTENSIONS=.mp4,.avi,.mov,.mkv,.webm
VIDEO_FRAME_INTERVAL=5
PPE_TEMPORAL_WINDOW_FRAMES=3
INCIDENT_DEDUP_COOLDOWN_SECONDS=30
TRACKER_MAX_MISSING_FRAMES=15
```

#### Configuring a Real YOLO PPE Model

1. Generic pretrained COCO weights (e.g., `yolov8n.pt`) only detect `person` and **do not** detect helmets or reflective vests. Train or obtain a PPE-specific `.pt` model exposing classes such as `person`/`worker`, `helmet`/`hardhat`/`no-helmet`, and `vest`/`safety vest`/`no-vest`.
2. Install Ultralytics (and PyTorch) in `backend/.venv`:
   ```powershell
   uv pip install --python backend\.venv\Scripts\python.exe ultralytics
   ```
3. Place the `.pt` weights outside Git (ignored by `.gitignore`) and set `YOLO_MODEL_PATH` in `backend/.env`.
4. Confirm readiness via `GET /api/v1/videos/model-status` (reports `unconfigured`, `weights_missing`, `dependency_missing`, or `ready`).

### Phase 4 — Generative AI, RAG, Safety Chatbot & Intelligent Reporting
- **Groq Cloud Integration (`app/ai/groq_client.py`):** lazy-initialized `GroqService` behind the `LLMProvider` protocol using `GROQ_API_KEY` and `GROQ_MODEL` (`openai/gpt-oss-120b`), with timeouts, controlled exponential retries for rate limits/transient failures, secret-safe logging, and truthful readiness via `GET /api/v1/ai/status`.
- **Safety Document Ingestion (`app/rag/document_loader.py`, `chunker.py`, `app/services/document_service.py`):**
  - Supports PDF (`pypdf`), DOCX (`python-docx`), and TXT with extension/MIME/size checks, filename sanitization, and UUID storage under `storage/documents/`.
  - Detects image-only/scanned PDFs explicitly with status `OCR_REQUIRED` (never silently indexes empty text).
  - Overlapping text splitting via `langchain-text-splitters` preserving `document_id`, `document_title`, `page_number`, and `chunk_index`.
  - Respects `access_scope` (`ALL_AUTHENTICATED` vs `ADMIN_ONLY`).
- **Embeddings & FAISS CPU (`app/rag/embeddings.py`, `vector_store.py`):**
  - `SentenceTransformerEmbedder` (`all-MiniLM-L6-v2`) with L2 normalization (cosine similarity via `IndexIDMap2(IndexFlatIP)`).
  - Atomic temp-file-and-replace persistence at `storage/faiss/index.faiss` and `index.meta.json`, duplicate chunk prevention, document deletion, corruption detection, and full rebuild from MongoDB `document_chunks`.
  - If `sentence-transformers` is not installed yet, uploaded documents are stored truthfully as `EXTRACTED_ONLY` with an explicit warning.
- **Safety Chatbot & Incident Explanations (`app/ai/prompts.py`, `app/services/ai_service.py`):**
  - Wraps retrieved chunks in `<untrusted_document_context>` delimiters and neutralizes spoofed control tags to defend against prompt injection.
  - Enforces `CHAT_MAX_HISTORY_MESSAGES`, RBAC document scoping, source attribution, and honest insufficient-information notices.
  - Caches grounded AI incident explanations in `incident_explanations` (supports `force_regenerate`), never guessing worker names from temporary `track_id` values.
- **Deterministic Daily & Weekly Reports (`app/services/report_service.py`):**
  - Computes verified UTC `[start, end)` incident statistics directly from MongoDB (`by_event_type`, `by_severity`, `by_camera`, `by_status`, `repeated_patterns`).
  - Passes only verified statistics JSON to Groq for optional narrative text; degrades gracefully when Groq is unavailable.

#### Phase 4 Environment Variables

```env
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
GROQ_TIMEOUT_SECONDS=30
GROQ_MAX_RETRIES=2
GROQ_MAX_COMPLETION_TOKENS=1024
GROQ_TEMPERATURE=0.2

DOCUMENTS_DIR=storage/documents
DOCUMENT_MAX_UPLOAD_MB=25
DOCUMENT_ALLOWED_EXTENSIONS=.pdf,.docx,.txt
DOCUMENT_MAX_EXTRACTED_CHARS=500000
RAG_CHUNK_SIZE=800
RAG_CHUNK_OVERLAP=150
RAG_TOP_K=5
RAG_MIN_SCORE=0.25
CHAT_MAX_HISTORY_MESSAGES=6
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
FAISS_INDEX_PATH=storage/faiss/index.faiss
```

#### Installing Optional Local Embeddings (`all-MiniLM-L6-v2`)

```powershell
uv pip install --python backend\.venv\Scripts\python.exe sentence-transformers
```

## Environment Variables

Copy `backend/.env.example` to `backend/.env` and configure (never commit `.env`):

```env
MONGODB_URI=mongodb+srv://<username>:<password>@<cluster-url>/
DATABASE_NAME=safesite_ai

# Generate JWT secret: python -c "import secrets; print(secrets.token_urlsafe(48))"
JWT_SECRET_KEY=
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60

# Generate Fernet key: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
CAMERA_ENCRYPTION_KEY=

# Optional CLI-only initial admin bootstrap
ADMIN_BOOTSTRAP_EMAIL=
ADMIN_BOOTSTRAP_PASSWORD=
ADMIN_BOOTSTRAP_FULL_NAME=System Administrator
```

Future-phase placeholders (`GROQ_API_KEY`, `GROQ_MODEL`, `EMBEDDING_MODEL`, `FAISS_INDEX_PATH`, `YOLO_MODEL_PATH`) are also included in `.env.example`.

## Setup, Bootstrap & Run (Windows PowerShell)

```powershell
cd backend
uv venv --python 3.11 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt

# Optional: create the initial ADMIN account securely
.\.venv\Scripts\python.exe -m app.services.bootstrap_admin

# Start FastAPI
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Interactive documentation:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## API Endpoints (`/api/v1`)

| Group | Method & Path | Access | Description |
| --- | --- | --- | --- |
| Health | `GET /`, `GET /health`, `GET /api/v1/health` | Public | Service liveness & storage state |
| Health | `GET /api/v1/health/db` | Public | Live MongoDB Atlas `ping` check |
| Auth | `POST /api/v1/auth/register` | Public | Register a `SUPERVISOR` account |
| Auth | `POST /api/v1/auth/login` | Public | Obtain JWT bearer token |
| Auth | `POST /api/v1/auth/logout` | Authenticated | Revoke active JWT token (`jti` TTL) |
| Auth | `GET /api/v1/auth/me` | Authenticated | Current user profile |
| Auth | `POST /api/v1/auth/change-password` | Authenticated | Update own password |
| Users | `GET /api/v1/users/me`, `PATCH /api/v1/users/me` | Authenticated | Read/update own profile |
| Users | `POST /api/v1/users/supervisors` | Admin | Create supervisor account |
| Users | `GET /api/v1/users`, `GET /api/v1/users/{id}` | Admin | Paginated user listing / fetch |
| Users | `PATCH /api/v1/users/{id}`, `/role`, `/status`, `DELETE /{id}` | Admin | Manage user details, role, status, deletion |
| Cameras | `POST /api/v1/cameras`, `PATCH /{id}`, `PUT /{id}/supervisors`, `PATCH /{id}/status`, `DELETE /{id}` | Admin | Register & manage cameras (encrypted creds) |
| Cameras | `GET /api/v1/cameras`, `GET /api/v1/cameras/{id}` | Admin / Assigned Supervisor | List / view authorized cameras |
| Zones | `POST /api/v1/zones`, `PATCH /{id}`, `PATCH /{id}/status`, `DELETE /{id}` | Admin | Create & manage polygon safety zones |
| Zones | `GET /api/v1/zones`, `GET /api/v1/zones/{id}` | Admin / Assigned Supervisor | List / view zones for authorized cameras |
| Safety Rules | `POST /api/v1/safety-rules`, `PATCH /{id}`, `PATCH /{id}/status`, `DELETE /{id}` | Admin | Create & manage safety rules |
| Safety Rules | `GET /api/v1/safety-rules`, `GET /api/v1/safety-rules/{id}` | Admin / Supervisor (enabled only) | List / view safety rules |
| Videos | `GET /api/v1/videos/model-status` | Admin / Supervisor | Truthful YOLO weights & dependency readiness |
| Videos | `POST /api/v1/videos/upload` | Admin / Assigned Supervisor | Upload, validate, probe, and store video |
| Videos | `GET /api/v1/videos`, `GET /api/v1/videos/{video_id}` | Admin / Assigned Supervisor | List / inspect uploaded videos & status |
| Videos | `POST /api/v1/videos/{video_id}/process` | Admin / Assigned Supervisor | Stream frames, run YOLO/ByteTrack, generate incidents |
| Incidents | `GET /api/v1/incidents`, `GET /api/v1/incidents/{incident_id}` | Admin / Assigned Supervisor | List / inspect validated safety incidents |
| Incidents | `PATCH /api/v1/incidents/{incident_id}/status` | Admin / Assigned Supervisor | Update incident workflow status |
| Evidence | `GET /api/v1/incidents/{id}/evidence`, `GET .../evidence/{ev_id}/file` | Admin / Assigned Supervisor | Metadata & protected JPEG evidence download |
| AI | `GET /api/v1/ai/status` | Admin / Supervisor | Truthful Groq SDK & config status (no secrets) |
| AI | `POST /api/v1/ai/chat` | Admin / Supervisor | RAG-grounded construction safety chatbot |
| Incidents AI | `POST /api/v1/incidents/{id}/explain`, `GET .../explanation` | Admin / Assigned Supervisor | Cached grounded AI explanation for verified incidents |
| Documents | `POST /api/v1/documents/upload`, `DELETE /{doc_id}` | Admin | Upload/ingest PDF/DOCX/TXT or delete w/ chunks & vectors |
| Documents | `GET /api/v1/documents`, `GET /api/v1/documents/{doc_id}` | Admin / Supervisor (scoped) | List / inspect uploaded safety documents |
| RAG KB | `GET /api/v1/documents/knowledge-base/status` | Admin / Supervisor | FAISS index & DB chunk consistency inspection |
| RAG KB | `POST /api/v1/documents/knowledge-base/rebuild` | Admin | Atomically rebuild FAISS index from MongoDB chunks |
| Reports | `POST /api/v1/reports/daily`, `POST /api/v1/reports/weekly` | Admin / Supervisor (scoped) | Generate verified deterministic + AI safety report |
| Reports | `GET /api/v1/reports`, `GET /{id}`, `GET /{id}/download` | Admin / Owner | List, retrieve, and download authorized reports |

## Example Auth Flow

```powershell
# 1. Login
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/login `
  -ContentType "application/json" `
  -Body '{"email":"admin@example.com","password":"YOUR_PASSWORD"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }

# 2. Fetch current user
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/auth/me -Headers $headers

# 3. Logout (revokes token)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/logout -Headers $headers
```

## Run Tests & Linting

```powershell
cd backend
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check app tests
```
