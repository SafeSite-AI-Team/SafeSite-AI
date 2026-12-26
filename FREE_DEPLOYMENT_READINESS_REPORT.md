# SafeSite AI — Free Deployment Readiness Report (\$0/Month Target)

**Date:** 2026-12-26
**Baseline Commit:** `96321705bad60383f3ef062c66edeeebf82de063` (`origin/main`)
**Target Cost:** **\$0/month** (Zero hosting expenditure)
**Mandatory Free Stack:**
- **Frontend:** Vercel Hobby (Free — non-commercial / academic use only)
- **Backend:** Render Free Web Service (`512 MB RAM`, `0.1 CPU`, ephemeral disk)
- **Database:** MongoDB Atlas M0 Free (`512 MB` storage incl. indexes)
- **AI Provider:** Groq Cloud API Free Tier (`openai/gpt-oss-120b`, subject to free rate limits)
- **Recommended Durable Media Storage (optional free add-on):** Cloudflare R2 Free (`10 GB` storage, \$0 egress, `1M` Class A writes / `10M` Class B reads per month)

> **Status:** Read-only audit complete. **Zero existing application or config files were modified.** Awaiting Step 6 approval before creating the separate free-tier Render files.

---

## 1. Free Deployment Architecture

```text
User Browser (HTTPS)
   └── Vercel Hobby (Free, 100 GB bandwidth/mo, non-commercial)
         └── React 19 + Vite SPA (frontend/dist, vercel.json SPA rewrites)
               │ HTTPS REST (VITE_API_BASE_URL)
               ▼
         Render Free Web Service (512 MB RAM, 0.1 CPU, 750 hrs/mo, sleeps after 15 min idle)
           ├── Lean FastAPI (backend/Dockerfile.free + requirements-free.txt, --workers 1)
           ├── NO PyTorch / NO Ultralytics / NO Sentence Transformers / NO FAISS / NO OpenCV
           ├── MongoDB Atlas M0 Free (TLS + IP allowlist, 512 MB storage)
           ├── Groq Cloud API Free Tier (HTTPS outbound — chatbot, explanations, report narratives)
           └── Storage: Ephemeral disk ONLY until Cloudflare R2 (10 GB free) adapter is approved
```

---

## 2. Step 1 Audit — Why the Current Paid Config Cannot Run on Render Free

| Component | Current `render.yaml` / `backend/Dockerfile` | Free-Tier Conflict |
|---|---|---|
| Render Plan | `plan: standard` (`2 GB RAM`, `~\$25/mo`) | Paid only; Free is **`512 MB RAM / 0.1 CPU`** |
| Persistent Disk | `disk: safesite-storage` (`20 GB`, `~\$5/mo`) | Paid only; **cannot** be attached to Render Free |
| PyTorch + Sentence Transformers | Active in `requirements.txt` (`~500–800 MB RSS` lazy) | Exceeds `512 MB RAM` with FastAPI; large image & slow cold start |
| FAISS (`faiss-cpu`) | Active in `requirements.txt` | Needs local persistent index + extra RAM; useless without embeddings |
| Ultralytics YOLO26n | `INSTALL_ULTRALYTICS=false` (commented out) | Exceeds `512 MB RAM` (`~600–1,200 MB` lazy) + AGPL-3.0 licensing gate |
| OpenCV (`opencv-python-headless`) | Active in `requirements.txt` | Adds native size/deps; only needed for video probing/evidence frame encoding |
| Startup Imports | **Verified CLEAN** (`create_app()` loads `0` ML modules!) | Safe for lean Free container (`torch`, `faiss`, `cv2`, `ultralytics`, `sentence_transformers` are ALL lazy) |
| Background Workers | Lazy subprocesses (`WorkerManager`) | Neither spawns on boot; both stay `stopped` safely |
| MongoDB Atlas | Pooled `PyMongo` client (`maxPoolSize=50`) | Compatible with M0 (`500` max connections, `100` ops/sec); recommended `maxPoolSize=10`, `minPoolSize=1` on free tier |
| Groq API | Lightweight `groq` HTTPS client | **Fully compatible** on `512 MB RAM` (subject to Groq free rate/token limits) |

---

## 3. Feature Availability Matrix (Free Hosting vs Full Paid/Local)

| Feature | Render Free (`512 MB`, Lean) | Notes / Exact Behavior |
|---|:---:|---|
| Login, Register, Logout, JWT Revocation, RBAC | **AVAILABLE** | Argon2id + PyJWT + MongoDB TTL `revoked_tokens` |
| Admin & Supervisor Dashboards | **AVAILABLE** | Live Atlas stats & Recharts |
| User Management & Profile | **AVAILABLE** | Admin CRUD + self-profile |
| Camera, Zone & Safety Rule CRUD | **AVAILABLE** | Fernet credential encryption preserved |
| Incident Listing, Details, Status Workflow & Notifications | **AVAILABLE** | Reads/updates MongoDB Atlas records |
| Groq AI Safety Chatbot (`POST /api/v1/ai/chat`) | **AVAILABLE (No RAG)** | Verified in `document_service.py:502` — catches missing embeddings/FAISS and answers via Groq with `grounded_in_documents: false`, `retrieval_status: "unavailable"` |
| AI Incident Explanations (`POST /api/v1/incidents/{id}/explain`) | **AVAILABLE (No RAG)** | Cached in MongoDB Atlas; ungrounded when RAG disabled |
| Daily/Weekly Report Generation & History | **AVAILABLE** | Stored permanently in MongoDB `reports` collection; optional Groq narrative works |
| Report JSON Download (`GET /reports/{id}/download`) | **DEGRADED** | Disk file wiped after 15-min idle sleep/restart; optional tiny patch can serve JSON directly from MongoDB |
| Document Upload Text Extraction (`PDF`/`DOCX`/`TXT`) | **DEGRADED** | `pypdf`/`python-docx` work, but **file on disk is ephemeral** and **no FAISS vector indexing** occurs (`embedding_unavailable`) |
| FAISS Semantic Search & Knowledge Base Rebuild | **UNAVAILABLE** | `sentence-transformers` + `faiss-cpu` omitted to stay under `512 MB RAM` |
| Video Upload & OpenCV Probing (`POST /videos/upload`) | **UNAVAILABLE** | `opencv-python-headless` omitted + ephemeral disk wipes video files (`video_service.py` calls `probe_video_metadata` → `VideoReadError` / `400`) |
| Video YOLO26n PPE Inference (`POST /videos/{id}/process`) | **UNAVAILABLE** | `ultralytics` disabled (`INSTALL_ULTRALYTICS=false`), `best.pt` not mounted, RAM exceeds `512 MB` |
| Existing Incident Evidence JPEG Viewer (`GET .../evidence/.../file`) | **UNAVAILABLE (unless R2/S3)** | Metadata stays in Atlas, but JPEG bytes live on local disk (not on Render Free) |

> **Full ML/CV capability remains preserved locally** via the existing `backend/requirements.txt` and `backend/Dockerfile` (or can be upgraded to Render Standard + Persistent Disk / Cloudflare R2 later).

---

## 4. Free-Tier Platform Limits & Constraints

| Platform | Hard Limits to Expect |
|---|---|
| **Render Free Web Service** | `512 MB RAM`, `0.1 CPU`, `750 free instance hours/month` (1 service 24/7 ≈ `720 hrs`), **sleeps after 15 min idle** (`~30–60s` cold-start wake latency), **ephemeral disk** (wiped on sleep/restart/redeploy), `5 GB/mo` outbound bandwidth, no Persistent Disk. **Important:** Render Free outbound IPs are shared regional ranges — check Render Dashboard → Connect → Outbound before configuring Atlas Network Access. |
| **Vercel Hobby** | **Strict non-commercial / personal / academic use only** (commercial/revenue projects require Pro), `100 GB/mo` Fast Data Transfer, pauses project if exceeded (no surprise bills). |
| **MongoDB Atlas M0 Free** | `512 MB` total storage (data + indexes), `1` free cluster/project, `500` concurrent connections, `100` ops/sec, auto-pauses after `30 days` with no connections. |
| **Groq Free API** | Subject to Groq's current per-minute/per-day request and token rate limits (returns HTTP `429` cleanly when exceeded — handled by `groq_client.py`). |
| **Cloudflare R2 Free *(optional)*** | `10 GB` Standard storage, **\$0 egress**, `1M` Class A writes/mo, `10M` Class B reads/mo (requires Cloudflare account; S3-compatible). |

---

## 5. Storage Strategy (Free-Compatible)

- **Do NOT** store important uploads, evidence JPEGs, documents, or reports solely on Render Free's ephemeral disk.
- **Keep in MongoDB Atlas M0 (`512 MB` max):** Structured metadata, users, cameras, zones, rules, incidents, reviews, explanations, `reports` documents (JSON stats + narratives). Do **not** store raw videos in Atlas M0 (3 sample videos already total `74.22 MB` locally!).
- **Recommended Durable Object Storage (`\$0/mo`):** **Cloudflare R2** (`10 GB` free, zero egress) behind a small storage adapter for `uploads/`, `evidence/`, `documents/`, and `reports/`. Implementing R2 requires explicit approval as a separate small phase — **do not** store real user uploads on Render Free until R2 (or another free object store) is added.
- **Short-term zero-code option for report downloads:** Add a small MongoDB fallback in `report_service.py` (only if approved) so `GET /api/v1/reports/{id}/download` regenerates JSON bytes from the Atlas `reports` record when the ephemeral disk file is missing.

---

## 6. Frontend (Vercel Hobby) Verification

No frontend code changes are required:
- **Build:** `npm run build` (`tsc -b && vite build`, `2,162` modules, `5.58s`, verified on commit `9632170`).
- **SPA Routing:** [frontend/vercel.json](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vercel.json) rewrites all non-asset routes to `/index.html` and sets baseline security headers.
- **API URL & HTTPS:** [frontend/vite.config.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vite.config.ts) enforces `https://` and rejects `localhost`/`127.0.0.1` whenever `VERCEL=1`.
- **Vercel Env Var:** Set `VITE_API_BASE_URL=https://<render-free-service>.onrender.com/api/v1` in Vercel Project Settings (Production & Preview). Never add backend secrets to `VITE_*`.
- **UX Note:** Expect a ~30–60s first-request delay when Render Free wakes from 15-min idle sleep (`apiClient` timeout is `60,000 ms`, so wakeups fit right near the limit — consider keeping an eye on cold-start timeouts).

---

## 7. Step 5 Verification & Testing Results

| Check | Result | Notes |
|---|---|---|
| ML-blocked FastAPI startup simulation (`torch`, `torchvision`, `ultralytics`, `sentence_transformers`, `transformers`, `faiss`, `cv2`, `lap` blocked) | **PASS** | `create_app()` booted cleanly: `GET /` → `200` (`docs_url: null` in prod), `GET /api/v1/health` → `200 healthy`, `GET /api/v1/health/db` → `503` (no DB URI passed), **`LOADED_BLOCKED: []`** |
| Graceful status inspection (code audit) | **PASS** | `FAISSVectorStore.status()` catches `ImportError` (`faiss_installed: False`); `inspect_embedding_status()` & `inspect_model_status()` use `find_spec` (no Torch import); `retrieve_relevant_chunks()` catches missing embedding/FAISS and lets Groq answer ungrounded |
| Backend Ruff *(verified on commit `9632170`)* | **PASS** | `All checks passed!` |
| Backend pytest *(verified on commit `9632170`)* | **PASS** | `97 passed, 1 warning` (`69.56s`), incl. `test_deployment_config.py` (`5/5` re-verified after `Dockerfile`/`render.yaml` edit in `0.48s`) |
| Frontend TypeScript / Build *(verified on commit `9632170`)* | **PASS** | `tsc -b && vite build`, `2,162` modules (`5.58s`); `VERCEL=1` non-HTTPS guard rejected exit `1` |
| Frontend ESLint *(verified on commit `9632170`)* | **PASS** | `0 errors, 1 pre-existing warning` (`ThemeContext.tsx:97`) |
| Frontend Vitest *(verified on commit `9632170`)* | **PASS** | `5/5` files, `17/17` tests (`16.83s`) |
| Real Linux `512 MB` container RSS & cold-start test | **NOT RUN** | Docker Desktop daemon is stopped locally; will verify live on Render Free once deployed |

*(Zero code files changed since `9632170`, so commit-baseline test suites remain current; re-run full `ruff` + `pytest` + frontend checks after Step 6 edits are applied.)*

---

## 8. Step 6 — Exact Proposed Changes (Awaiting Approval Before Editing)

**Existing files to keep UNTOUCHED:** `backend/Dockerfile`, `backend/requirements.txt`, `render.yaml` (paid reference), `frontend/*`, `backend/.env`, `frontend/.env`, MongoDB data.

**Exact new/changed files proposed for the free-tier config:**
1. **`backend/requirements-free.txt` *(NEW)*** — Lean runtime dependencies only (exact existing constraints from `requirements.txt`):
   - `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-dotenv`, `pymongo`, `dnspython`, `pwdlib[argon2]`, `PyJWT`, `cryptography`, `email-validator`, `python-multipart`, `groq`, `pypdf`, `python-docx`, `langchain-text-splitters`, `numpy`
   - Omits: `torch`, `torchvision`, `sentence-transformers`, `transformers`, `ultralytics`, `faiss-cpu`, `opencv-python-headless`, `lap`
   - *(Note: excludes `pytest`/`ruff` dev tools to keep Render Free image minimal and build fast!)*
2. **`backend/Dockerfile.free` *(NEW)*** — `python:3.11-slim`, installs `requirements-free.txt` ONLY (no CUDA/CPU PyTorch, no OpenGL/OpenMP bloat), non-root `appuser`, quoted `--port "${PORT:-8000}"` & `--forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"`, `--workers 1`, `HEALTHCHECK` against `/api/v1/health`.
3. **`render.free.yaml` *(NEW)*** — Separate free Blueprint (`plan: free`, NO `disk` block, `dockerfilePath: ./Dockerfile.free`, `dockerContext: .`, `rootDir: backend`, `healthCheckPath: /api/v1/health`, `autoDeploy: false`, `MONGODB_MAX_POOL_SIZE=10`, `MONGODB_MIN_POOL_SIZE=1`, `INSTALL_ULTRALYTICS=false`, all `6` secrets `sync: false`).
   - *Note:* Render auto-detects `render.yaml` (not `render.free.yaml`) for Blueprints, so on Render Free you create a **Free Web Service manually** in the Render Dashboard selecting `Docker`, `Root Directory: backend`, `Dockerfile Path: ./Dockerfile.free`, **Plan: Free** (or confirm if you prefer replacing `render.yaml` instead!).
4. **`backend/tests/test_free_deployment_config.py` *(NEW)*** — Unit tests verifying `requirements-free.txt` excludes heavy ML libs, `Dockerfile.free` pins Python 3.11 with quoted `CMD` and zero `KMP_DUPLICATE_LIB_OK`, and `render.free.yaml` sets `plan: free` with **no** `disk` block.
5. ***(Optional — ask before touching app code)*** Small MongoDB fallback in `backend/app/services/report_service.py` so `GET /api/v1/reports/{id}/download` still downloads JSON after Render Free wipes ephemeral disk.

---

## 9. Deployment Instructions (After Step 6 Approval & Push)

1. **Render Free Web Service (Dashboard — \$0/mo, no disk):**
   - **New + → Web Service** → connect `SafeSite-AI-Team/SafeSite-AI` (`main`).
   - Runtime: **Docker** · Root Directory: `backend` · Dockerfile Path: `./Dockerfile.free` · Instance Type: **Free (\$0/month)**.
   - Health Check Path: `/api/v1/health` · Auto-Deploy: **Off**.
   - Env vars (`APP_ENV=production`, `DEBUG=false`, `HOST=0.0.0.0`, `LOG_FORMAT=json`, `DATABASE_NAME=safesite_ai`, `MONGODB_MAX_POOL_SIZE=10`, `MONGODB_MIN_POOL_SIZE=1`, `FORWARDED_ALLOW_IPS=*`, `JWT_ALGORITHM=HS256`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30`, `AUTH_RATE_LIMIT_ENABLED=true`, `AUTH_RATE_LIMIT_MAX_REQUESTS=10`, `AUTH_RATE_LIMIT_WINDOW_SECONDS=60`, `INSTALL_ULTRALYTICS=false`) + manual secrets (`MONGODB_URI`, `JWT_SECRET_KEY`, `CAMERA_ENCRYPTION_KEY`, `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `CORS_ORIGINS=https://pending.vercel.app`).
2. **MongoDB Atlas Network Access:** Add Render's regional outbound IPs (Render Dashboard → Connect → Outbound).
3. **Vercel Hobby (Free — \$0/mo, non-commercial):**
   - Import `SafeSite-AI-Team/SafeSite-AI` · Framework: **Vite** · Root Directory: `frontend` · Build: `npm run build` · Output: `dist`.
   - Env var: `VITE_API_BASE_URL=https://<render-free-service>.onrender.com/api/v1`.
4. **Update Render `CORS_ORIGINS`** to the exact Vercel HTTPS URL (and redeploy Render once).
5. **Post-deploy verify:** `/api/v1/health` (`200`), `/api/v1/health/db` (`200`), login/RBAC, cameras/zones/rules, incidents, Groq chatbot (confirm ungrounded status honest), and zero secret leaks in logs.

---

## 10. Remaining Blockers for Free Launch

1. **Step 6 Approval** to create `requirements-free.txt`, `Dockerfile.free`, `render.free.yaml`, and `test_free_deployment_config.py` (plus optional report-download MongoDB fallback), then commit/push to GitHub.
2. **Durable File Storage Decision:** Accept ephemeral-disk limits for demo-only docs/reports, or approve a follow-up **Cloudflare R2 (`10 GB` free)** adapter for uploads, evidence JPEGs, documents, and reports.
3. **User Acceptance of ML Scope on Free Tier:** Confirm video PPE inference (YOLO26n), OpenCV video probing, and FAISS local embeddings stay **local-only / deferred** while hosted on Render Free (`512 MB RAM`).
4. **Live Atlas Network Access & Vercel Non-Commercial Terms:** Allowlist Render outbound IPs in Atlas and confirm deployment is non-commercial/academic (Vercel Hobby rule).
