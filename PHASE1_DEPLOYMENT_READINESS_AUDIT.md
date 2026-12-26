# SafeSite AI — Phase 1: Deployment Readiness Audit

**Audit Date:** 2026-12-26
**Mode:** Strictly Read-Only (no application code, `.env`, MongoDB, dependencies, Git commits, or deployments modified)
**Target Stack:**
- **Frontend:** Vercel (`frontend/` monorepo root)
- **Backend:** Render (`backend/` monorepo root)
- **Database:** MongoDB Atlas (`safesite_ai`)
- **AI Provider:** Groq Cloud API (`openai/gpt-oss-120b`)
- **Source Repository:** `https://github.com/SafeSite-AI-Team/SafeSite-AI.git` (`main` @ `64154e7`)

> **Verification Policy:** Every `PASS`, `WARNING`, and `BLOCKER` below reflects direct inspection of files, Git metadata, Python/Node environments, or previously recorded verification outputs explicitly noted. No secret values are printed or stored in this report.

---

## 1. Executive Summary

SafeSite AI has a well-structured, security-conscious codebase with clean separation between the React/Vite SPA, the FastAPI API server, pooled MongoDB Atlas initialization, Groq Cloud client integration, and isolated ML worker subprocesses. **Zero secrets or runtime artifacts are tracked in Git** (`263` tracked files scanned).

However, the repository is **NOT yet ready to deploy directly to Vercel + Render** because **`7` deployment blockers** remain: missing `frontend/vercel.json` (SPA fallback), missing Render deployment definitions (`Dockerfile` / `render.yaml` / pinned Python `3.11`), `ultralytics` commented out in `backend/requirements.txt`, ephemeral Render filesystem with no persistent storage strategy, gitignored `best.pt` weights without a provisioning mechanism, heavy PyTorch/ML RAM & CUDA-wheel footprint exceeding Render Free/Starter 512 MB plans, and unprovisioned production env vars / Atlas IP allowlisting.

| Classification | Count | Summary |
|---|---:|---|
| **PASS** | **14** | Solid frontend build, FastAPI lifecycle, health checks, security headers, Argon2id/JWT/Fernet, idempotent DB init, isolated worker design, streaming uploads, clean Git |
| **WARNING** | **15** | Proxy IP rate limiting, duplicate `.env` keys, untracked `.env.production.example`, public `/docs`, wildcard CORS methods/headers, 16-char JWT check, AGPL-3.0 licensing, unvalidated real-media PPE metrics, etc. |
| **BLOCKER** | **7** | Vercel SPA rewrite, Render IaC/Dockerfile/Python pin, commented `ultralytics`, ephemeral disk, `best.pt` delivery, PyTorch RAM/wheel bloat, production env/Atlas allowlist |
| **Total** | **36** | **Verdict: NO-GO for immediate deploy — Ready for Phase 2 Remediation** |

---

## 2. Frontend Readiness (Vercel)

Inspected: [frontend/package.json](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/package.json), [frontend/vite.config.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vite.config.ts), [frontend/tsconfig.app.json](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/tsconfig.app.json), [frontend/index.html](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/index.html), [frontend/src/lib/config.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/src/lib/config.ts), [frontend/src/lib/apiClient.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/src/lib/apiClient.ts), [frontend/src/App.tsx](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/src/App.tsx), [frontend/.env.example](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/.env.example), and `git ls-files`.

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-01** | **PASS** | **React/Vite/TypeScript configuration & lockfile tracked:** `package.json` defines `react@^19.1.0`, `react-router-dom@^7.6.0`, `axios@^1.8.4`, `recharts@^2.15.3`, `vite@^6.3.5`, `typescript@^5.8.3`, and `build: "tsc -b && vite build"`. `tsconfig.app.json` enables `strict: true`. `vite.config.ts` splits vendor chunks (`vendor-react`, `vendor-charts`, `vendor-icons`, `vendor-http`). `frontend/package-lock.json` is tracked in Git. Local runtime: Node `v24.18.0`, npm `11.16.0`. |
| **P-02** | **PASS** | **Single clean frontend environment variable:** Only `frontend/src/lib/config.ts:1` reads `import.meta.env` (`VITE_API_BASE_URL`). No backend secrets or private keys exist anywhere in `frontend/`. `frontend/.env` is excluded from Git. |
| **P-03** | **PASS** | **Latest frontend verification green:** Executed earlier in this session after the login-page redesign: `tsc -b --noEmit` (exit `0`), `eslint .` (`0 errors, 1 warning`), `vitest run --maxWorkers=1` (`5/5` files, `17/17` tests), `vite build` (`2,162` modules, `6.17s`, `dist/assets/login-bg-a6Srl-Eh.jpg` bundled). |
| **B-01** | **BLOCKER** | **Missing Vercel SPA fallback (`frontend/vercel.json`):** `App.tsx` uses `<BrowserRouter>` with client-side routes (`/login`, `/register`, `/incidents/:incidentId`, `/notifications`, `/cameras`, `/zones`, `/safety-rules`, `/videos`, `/documents`, `/chat`, `/reports`, `/users`, `/profile`). Neither `vercel.json` nor `frontend/vercel.json` exists in Git, so direct page loads or browser refreshes on any non-root route will return **HTTP 404** on Vercel. |
| **W-10** | **WARNING** | **Silent localhost fallback in `config.ts`:** `frontend/src/lib/config.ts:3` falls back to `http://127.0.0.1:8000/api/v1` if `VITE_API_BASE_URL` is unset at build time. On Vercel (HTTPS), forgetting this env var causes silent failed requests (or Mixed Content errors) instead of a clear build failure. Note: Vite inlines `VITE_*` at build time, so changing `VITE_API_BASE_URL` on Vercel requires a **redeploy**. |
| **W-11** | **WARNING** | **External Google Fonts & minor lint warning:** `frontend/index.html:24-28` fetches `Inter` and `JetBrains Mono` from Google Fonts (fine in production browsers, causes `ERR_NAME_NOT_RESOLVED` in offline sandboxes). `ThemeContext.tsx:97` emits `1` non-blocking ESLint warning (`react-refresh/only-export-components`). |

---

## 3. Backend Readiness (Render)

Inspected: [backend/app/main.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/main.py), [backend/app/core/config.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/core/config.py), [backend/app/api/v1/health.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/api/v1/health.py), [backend/app/api/v1/router.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/api/v1/router.py), [backend/requirements.txt](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/requirements.txt), [backend/pyproject.toml](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/pyproject.toml), [backend/app/workers/manager.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/workers/manager.py), [backend/app/workers/clients.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/workers/clients.py), [backend/app/workers/protocol.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/workers/protocol.py), and local `.venv` packages.

**Installed local Python runtime & key packages (verified via `importlib.metadata`):**
- Python: `3.11.16`
- `fastapi: 0.168.4`, `uvicorn: 0.58.0`, `pydantic: 2.14.4`, `pydantic-settings: 2.16.4`, `python-dotenv: 1.2.4`, `python-multipart: 0.0.37`
- `pymongo: 4.20.3`, `dnspython: 2.9.2`, `pwdlib: 0.4.2`, `pyjwt: 2.15.1`, `cryptography: 46.0.7`, `email-validator: 2.4.0`
- `opencv-python-headless: 4.14.0.94` (`opencv-python: None`), `numpy: 2.4.6`, `lap: 0.5.14`
- `ultralytics: 8.4.254` (**NOT** active in `requirements.txt`), `torch: 2.16.0`, `torchvision: 0.29.2+cpu`
- `groq: 1.7.0`, `pypdf: 6.21.4`, `python-docx: 1.2.0`, `langchain-text-splitters: 1.2.0`
- `faiss-cpu: 1.10.0`, `sentence-transformers: 6.3.0`, `transformers: 5.27.1`, `huggingface-hub: 2.8.0`
- Dev tools: `pytest: 8.4.2`, `ruff: 0.17.8`

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-04** | **PASS** | **FastAPI entrypoint & clean lifecycle:** `app.main:app` (`create_app()`) mounts 12 domain routers under `/api/v1` (`health`, `auth`, `users`, `cameras`, `zones`, `safety_rules`, `videos`, `workers`, `incidents`, `ai`, `documents`, `reports`). Lifespan initializes storage and DB indexes safely and calls `worker_manager.shutdown_all()` + `db_manager.close()` on teardown. |
| **P-05** | **PASS** | **Render-ready health-check endpoints:** `GET /health` and `GET /api/v1/health` are fast, non-blocking liveness checks (ideal for Render `healthCheckPath: /api/v1/health`); `GET /api/v1/health/db` runs a live MongoDB `ping` returning HTTP `200` or `503`. |
| **P-09** | **PASS** | **Isolated subprocess worker lifecycle & Linux-safe env allowlist:** `WorkerManager` spawns `vision_worker` and `embedding_worker` lazily over JSON-Lines stdio with timeouts, `max_restarts`, path containment (`validate_contained_path`), and `_ALLOWED_ENV_KEYS` excluding all app secrets and rejecting `KMP_DUPLICATE_LIB_OK`. Includes POSIX keys (`HOME`, `PATH`, `HF_HOME`, `HF_HUB_CACHE`, `YOLO_CONFIG_DIR`, `TMP`, `OMP_NUM_THREADS`). |
| **P-10** | **PASS** | **Streaming uploads & path safety:** `video_service.py` streams uploads in `1 MiB` chunks with MIME/extension checks, configurable caps (`200 MB` video / `25 MB` document), SHA-256 hashing, UUID filenames, and `resolve_safe_*_path()` containment checks. |
| **B-02** | **BLOCKER** | **Missing Render deployment config & Python version pin:** Zero files among `render.yaml`, `Dockerfile`, `Procfile`, `runtime.txt`, or `.python-version` exist in the repository. `config.py:41` defaults `host` to `127.0.0.1` instead of `0.0.0.0` (Render requires `--host 0.0.0.0 --port $PORT`). Without pinning Python `3.11`, Render may select a different minor version where `faiss-cpu<1.11.0`, `torch`, or `numpy` wheels behave differently. |
| **B-06** | **BLOCKER** | **RAM & wheel-size constraint on Render:** Installing `sentence-transformers>=3.3.0,<7.0.0` (active in `requirements.txt`) on Linux via default PyPI pulls CUDA-enabled `torch` (~2–2.5 GB wheels!), risking build timeouts/slug limits unless installed with the CPU-only PyTorch index in a `Dockerfile` or custom build script. Runtime RAM: FastAPI (~250–450 MB) + lazy Embedding Worker (~500–800 MB) + lazy Vision Worker (~600–1,200 MB) ≈ **1.5–2.5+ GB peak**, which will **OOM-kill Render Free/Starter (512 MB RAM)** when ML features run. |
| **W-04** | **WARNING** | **Proxy IP rate limiting & single-worker constraint:** `main.py:124` reads `request.client.host` without guaranteed `--proxy-headers` / `--forwarded-allow-ips` handling. Behind Render's reverse proxy, all users may share one IP bucket and trigger HTTP `429` together. `SlidingWindowRateLimiter` is also in-memory only (`--workers 1` required; resets on restart). |
| **W-05** | **WARNING** | **API docs exposed in production:** `main.py:86-88` leaves `/docs`, `/redoc`, and `/openapi.json` enabled even when `APP_ENV=production` / `DEBUG=false`. |
| **W-09** | **WARNING** | **Long synchronous video requests:** `POST /api/v1/videos/{video_id}/process` runs synchronously (frontend Axios timeout = `300s`; `VIDEO_MAX_UPLOAD_MB=200`). CPU-only video inference on large clips risks Render HTTP timeouts and poor UX; background task queuing is recommended for production scale. |
| **W-13** | **WARNING** | **Linux worker verification pending:** Isolated OpenMP subprocess execution was verified on Windows CPU; Linux container execution (including `cv2`, `faiss-cpu`, `torch`, and `ultralytics`) has not yet been tested. |

---

## 4. Database Readiness (MongoDB Atlas)

Inspected: [backend/app/core/database.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/core/database.py), [backend/app/services/db_init.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/services/db_init.py), [backend/app/services/bootstrap_admin.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/services/bootstrap_admin.py), and [docs/deployment.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/deployment.md). **No database records were accessed or modified.**

- **Env variables:** `MONGODB_URI` (`SecretStr`, validated to start with `mongodb://` or `mongodb+srv://`), `DATABASE_NAME` (alias `MONGODB_DB_NAME`, defaults to `safesite_ai`).
- **Schema counts (verified directly by importing `db_init.py`):** **`15` collections** (`12` required + `revoked_tokens`, `videos`, `incident_explanations`) and **`44` custom named indexes** (`44` custom + `15` default `_id` indexes = `59` total).
- **Network access requirement:** Render outbound egress IPs (region-specific ranges listed under Render Dashboard → Connect → Outbound) must be added to MongoDB Atlas Network Access. Avoid `0.0.0.0/0` in production if feasible; note that Render Free/Starter shared egress uses a small set of CIDR blocks.

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-08** | **PASS** | **Idempotent init & pooled client:** `MongoDBManager` uses a single pooled `MongoClient` (`maxPoolSize=50`, `minPoolSize=5`, `retryWrites=True`, `tz_aware=True`) with URI/password redaction in `sanitize_error_message()`. `initialize_database`, `ensure_auth_indexes`, `ensure_vision_indexes`, and `ensure_ai_rag_indexes` run idempotently on startup with zero fake seed data. |
| **B-07** | **BLOCKER** | **Production env vars & Atlas allowlist not provisioned:** Production secrets/config are not yet set on Vercel or Render, and Render's regional outbound IPs are not yet allowlisted in Atlas Network Access. (See also local Atlas note in `W-15`.) |
| **W-15** | **WARNING** | **Live Atlas / Groq / E2E auth not re-verified in this read-only phase:** Per Phase 1 rules, no live DB calls were executed. The most recent recorded Atlas diagnostic (`2026-12-24`) reported `TLSV1_ALERT_INTERNAL_ERROR` after the local public IP rotated to `103.174.160.18` (confirmation pending). |

---

## 5. AI and ML Readiness

Inspected: [backend/app/ai/groq_client.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/ai/groq_client.py), [backend/app/services/ai_service.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/services/ai_service.py), [backend/app/vision/detector.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/vision/detector.py), [backend/app/workers/vision_worker.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/workers/vision_worker.py), [backend/app/workers/embedding_worker.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/workers/embedding_worker.py), and `backend/storage/models/best.pt`.

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-11** | **PASS** | **Groq Cloud client ready:** `GroqService` lazily wraps the official `groq` SDK (`1.7.0` installed, `>=0.13.0,<2.0.0` in `requirements.txt`) with configurable timeout (`30s`), retries (`2`), max tokens (`1024`), temperature (`0.2`), and secret-safe error mapping (`429` / `503`). `GROQ_MODEL=openai/gpt-oss-120b` is configured locally. |
| **P-12** | **PASS** | **Verified local `best.pt` weights & Git exclusion:** `backend/storage/models/best.pt` exists locally (`5,450,629` bytes, SHA-256 `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`), matching the expected hash. Excluded cleanly from Git (`*.pt`, `backend/storage/models/*`). |
| **B-03** | **BLOCKER** | **`ultralytics` commented out in `backend/requirements.txt`:** Line 36 contains `# ultralytics>=8.3.0,<9.0.0`. Installing on Render from `requirements.txt` leaves YOLO uninstalled, returning HTTP `503` on video processing. Also note `ultralytics` depends on `opencv-python` (non-headless), which requires `libgl1` + `libglib2.0-0` on slim Linux images unless explicitly installed as headless/`--no-deps`. |
| **B-05** | **BLOCKER** | **No cloud hosting / provisioning for `best.pt`:** Because `best.pt` is correctly gitignored, Render builds from GitHub will **not** contain `best.pt`. You must host it in private object storage (e.g., Cloudflare R2 / AWS S3 / Hugging Face private repo) or upload it directly to a Render Persistent Disk and verify SHA-256 before starting the Vision Worker. |
| **W-08** | **WARNING** | **FAISS index currently empty:** `backend/storage/faiss/` contains only `.gitkeep` (`0` index files). After deploying, safety documents must be uploaded/indexed on persistent storage (or rebuilt via `POST /api/v1/documents/knowledge-base/rebuild` as `ADMIN`). |
| **W-12** | **WARNING** | **Licensing & real-media validation obligations:** Ultralytics YOLO26n (`ultralytics` + `best.pt`) is **AGPL-3.0** (closed-source/commercial SaaS requires an Ultralytics Enterprise license or detector replacement). Independent real-media PPE evaluation remains `not_run`; do not enable unsupervised safety-critical enforcement. |

---

## 6. Persistent Storage Readiness

Measured local `backend/storage/` footprint (read-only):

| Directory | Files (incl. `.gitkeep`) | Size (MB) | Risk on Render Ephemeral Disk |
|---|---:|---:|---|
| `uploads/` | 4 | `74.22 MB` | **HIGH** — uploaded videos wiped on deploy/restart/sleep; DB metadata becomes orphaned |
| `evidence/` | 25 | `7.80 MB` | **HIGH** — incident JPEG evidence wiped; evidence viewer returns 404 |
| `models/` | 2 (`best.pt` + `.gitkeep`) | `5.20 MB` | **HIGH** — absent from Git; must live on Persistent Disk or be fetched on boot |
| `reports/` | 4 | `0.01 MB` | **MEDIUM** — downloadable JSON report files wiped |
| `documents/` | 0 (no `.gitkeep`) | `0.00 MB` | **HIGH** — uploaded PDF/DOCX/TXT manuals wiped |
| `faiss/` | 1 (`.gitkeep` only) | `0.00 MB` | **MEDIUM** — rebuildable from MongoDB `document_chunks`, but cold rebuild costs CPU/RAM |

| ID | Status | Finding & Evidence |
|---|---|---|
| **B-04** | **BLOCKER** | **Ephemeral Render filesystem incompatible with local storage defaults:** `config.py:71-78` and `123` store all runtime media, documents, reports, FAISS indexes, and YOLO weights on local disk. Without attaching a paid **Render Persistent Disk** (e.g., mount at `/var/data/safesite_ai` and set `STORAGE_DIR`, `UPLOAD_DIR`, `EVIDENCE_DIR`, `REPORTS_DIR`, `DOCUMENTS_DIR`, `FAISS_DIR`, `MODELS_DIR`, `FAISS_INDEX_PATH`, `YOLO_MODEL_PATH`) — or migrating media to S3/R2/MongoDB GridFS — data loss occurs on **every redeploy or restart**. Note: Render Persistent Disks are unavailable on Free tier and bind the service to **1 instance (`--workers 1`)**. |
| **W-03** | **WARNING** | **Missing `backend/storage/documents/.gitkeep`:** Tracked `.gitkeep` files exist for `evidence`, `faiss`, `models`, `reports`, and `uploads`, but not `documents` (`ensure_storage_dirs()` creates it at runtime). |

---

## 7. Security Readiness

Inspected: [`.gitignore`](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/.gitignore), [`backend/.gitignore`](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.gitignore), [`frontend/.gitignore`](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/.gitignore), [`backend/app/core/security.py`](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/core/security.py), [`backend/app/main.py`](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/main.py), key-only inspection of `backend/.env` and `frontend/.env`, and regex scan of all `263` tracked Git files.

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-06** | **PASS** | **HTTP security headers & secret sanitization:** `main.py` applies `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Cache-Control: no-store` on `/api/v1/*`. `config.py` masks secrets via `SecretStr` + `hide_input_in_errors=True`. |
| **P-07** | **PASS** | **Auth, revocation & camera encryption:** Argon2id hashing (`pwdlib[argon2]`), HS256 JWT with `jti` + MongoDB TTL `revoked_tokens`, Fernet encryption for camera credentials, URL userinfo redaction, and interactive `bootstrap_admin` (zero default passwords). |
| **P-13** | **PASS** | **Local secret lengths & scheme verified (values never displayed):** `backend/.env` has `JWT_SECRET_KEY` (`len=64`), `CAMERA_ENCRYPTION_KEY` (`len=44`, Fernet format), `MONGODB_URI` (`mongodb+srv`), and `GROQ_API_KEY` set at L66. Regex scan across `263` tracked files returned zero real secrets (only synthetic `cluster.example.net` / `gsk_test_secret` test mocks). |
| **W-01** | **WARNING** | **Duplicate keys & omitted explicit keys in local `backend/.env`:** `GROQ_API_KEY` appears twice (`L60` empty, `L66` set) and `GROQ_MODEL` appears twice (`L61`, `L67`). `DATABASE_NAME` and `DOCUMENTS_DIR` rely on code defaults. Clean up locally (and never upload local `.env` to Render). |
| **W-02** | **WARNING** | **`backend/.env.production.example` is untracked in Git:** Root `.gitignore` has `.env.*` + `!.env.example` without `!.env.production.example`, so the production template exists locally only. |
| **W-06** | **WARNING** | **Permissive CORS methods/headers:** `main.py:92-97` sets `allow_methods=["*"]` and `allow_headers=["*"]` alongside `allow_credentials=True` (origins are restricted properly when `*` is absent, and `cors_allow_credentials` turns `False` if `*` is passed). Tightening methods/headers in production is recommended. |
| **W-07** | **WARNING** | **`JWT_SECRET_KEY` length check allows 16 chars:** `config.py:308` and `security.py:45` reject `< 16` chars, which is weak for HS256 in production. Always generate ≥ 32–48 random bytes (`secrets.token_urlsafe(48)` → 64 chars) and consider enforcing `>= 32` when `APP_ENV=production`. |
| **W-14** | **WARNING** | **Local workspace inside synced OneDrive:** `frontend/node_modules` contains `6,790` OneDrive cloud-only (`0x400000`) files. Does not affect Vercel/Render cloud builds, but slows/breaks sandboxed local Node runs. |

*Note on HTTPS:* Vercel and Render both provide automatic managed TLS (`https://*.vercel.app` and `https://*.onrender.com`). Mixed Content is prevented once `VITE_API_BASE_URL` uses `https://`.

---

## 8. GitHub & Deployment Configuration

| ID | Status | Finding & Evidence |
|---|---|---|
| **P-14** | **PASS** | **Repository & documentation baseline:** Remote `origin` is `https://github.com/SafeSite-AI-Team/SafeSite-AI.git` (`main` @ `64154e7`, clean working tree). `docs/architecture.md`, `docs/deployment.md`, `backend/pyproject.toml` (`requires-python = ">=3.11"`), `backend/requirements.txt`, and `frontend/package-lock.json` are tracked. |

### Required Vercel Settings (Frontend)
- **Framework Preset:** Vite
- **Root Directory:** `frontend`
- **Build Command:** `npm run build` (`tsc -b && vite build`)
- **Output Directory:** `dist`
- **Install Command:** `npm ci`
- **Environment Variable (Production & Preview):** `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`
- **Required File (currently missing):** `frontend/vercel.json` with SPA rewrite `/(.*) -> /index.html`

### Required Render Settings (Backend)
- **Service Type:** Web Service (**Docker** strongly recommended over native Python runtime to install CPU-only PyTorch, `libgl1`, `libglib2.0-0`, `ultralytics`, and pin Python `3.11`)
- **Root Directory:** `backend`
- **Minimum Plan:** **Standard (2 GB RAM / 1 CPU)** if running Embedding + Vision workers on Render; **Starter/Free (512 MB RAM)** will OOM-kill ML workers
- **Persistent Disk:** Mount e.g. `/var/data/safesite_ai` (10–25 GB starting size; paid plans only; requires single instance `--workers 1`)
- **Health Check Path:** `/api/v1/health`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"` (only on Render behind its trusted proxy!)
- **Required Env Vars:** `APP_ENV=production`, `DEBUG=false`, `LOG_FORMAT=json`, `HOST=0.0.0.0`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`, `MONGODB_URI`, `DATABASE_NAME=safesite_ai`, `JWT_SECRET_KEY` (64 chars), `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30`, `CAMERA_ENCRYPTION_KEY` (fresh Fernet key — or preserve existing if migrating encrypted cameras), `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `AUTH_RATE_LIMIT_MAX_REQUESTS=10`, storage paths under `/var/data/safesite_ai/...`, `YOLO_MODEL_PATH=/var/data/safesite_ai/models/best.pt`, `HF_HOME=/var/data/safesite_ai/hf_cache` (so Sentence Transformers weights don't re-download on every restart!)
- **Important:** Do **NOT** set `KMP_DUPLICATE_LIB_OK`.

### Missing Configuration Files
1. `frontend/vercel.json` (SPA fallback + optional security headers)
2. `backend/Dockerfile` (Python 3.11-slim, `libgl1`, `libglib2.0-0`, CPU-only PyTorch, `ultralytics`, `requirements.txt`, non-root user)
3. `backend/.dockerignore` (exclude `.venv`, `.env`, `storage/*`, `__pycache__`, `tests`)
4. `render.yaml` (optional Blueprint IaC referencing `backend/Dockerfile`, health check `/api/v1/health`, and Persistent Disk)
5. `backend/storage/documents/.gitkeep` and `!.env.production.example` in `.gitignore`
6. `backend/requirements.txt` update (enable `ultralytics` carefully or split `requirements-ml.txt` + CPU PyTorch index)

---

## 9. Deployment Blockers & Recommended Solutions

| Blocker | Impact | Recommended Solution (Phase 2) |
|---|---|---|
| **B-01** No `frontend/vercel.json` | 404 on deep routes / refreshes | Add `frontend/vercel.json` with SPA rewrite to `/index.html`. |
| **B-02** No Render `Dockerfile` / `render.yaml` / Python pin | Wrong Python version, wrong bind host (`127.0.0.1`), brittle build | Add `backend/Dockerfile` (`python:3.11-slim`), `backend/.dockerignore`, and optional `render.yaml` binding `0.0.0.0:$PORT` with `--workers 1`. |
| **B-03** `ultralytics` commented out | HTTP `503` on video PPE processing | Install `torch`/`torchvision` CPU wheels first, then `ultralytics` (`--no-deps` or with `libgl1` + `libglib2.0-0` + headless OpenCV) in `Dockerfile` and keep `requirements.txt` aligned. |
| **B-04** Ephemeral Render disk | Loss of videos, evidence, docs, reports, FAISS, `best.pt` | Attach a **Render Persistent Disk** at `/var/data/safesite_ai` (minimum paid plan), point all `*_DIR` / `FAISS_INDEX_PATH` / `YOLO_MODEL_PATH` / `HF_HOME` there; plan S3/R2 migration later if horizontal scaling is needed. |
| **B-05** Gitignored `best.pt` has no delivery step | Vision worker fails to find weights | Upload `best.pt` securely to the Render Persistent Disk (`/var/data/safesite_ai/models/best.pt`) or private S3/R2 bucket and verify SHA-256 `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`. |
| **B-06** Heavy PyTorch / CUDA wheel & 512 MB RAM OOM | Build failure or runtime crash | Use CPU-only PyTorch wheels (`https://download.pytorch.org/whl/cpu`) in `Dockerfile`, set `HF_HOME` on disk, and deploy on **Render Standard (2 GB RAM)** minimum (or run a lean API-only Starter tier temporarily with ML disabled if strictly zero-cost demo). |
| **B-07** Prod env vars & Atlas allowlist pending | API/DB/CORS/Groq failures on launch | Provision all secrets in Render Dashboard and `VITE_API_BASE_URL` in Vercel Dashboard; allowlist Render regional outbound IPs in MongoDB Atlas. |

> **Cost / Architecture Decision for You:** If you want **full live YOLO + Sentence Transformers RAG** on Render, choose **Render Standard (2 GB RAM) + Persistent Disk**. If you want to test **Render Free tier (512 MB RAM, no disk)** first, you must **disable local ML workers** (omit `torch`/`sentence-transformers`/`ultralytics` from a lean `requirements-lite.txt`) because 512 MB cannot hold PyTorch + FAISS + FastAPI.

---

## 10. Exact Commands for Later Phases (Do NOT Run in Phase 1)

**Phase 2 — Local validation of Docker / config before pushing:**
```bash
# Build & smoke-test the backend Docker image locally (after creating Dockerfile in Phase 2)
docker build -t safesite-ai-backend ./backend
docker run --rm -p 8000:8000 --env-file backend/.env safesite-ai-backend

# Verify frontend production build with Vercel target URL
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run test -- --maxWorkers=1
npm --prefix frontend run build
```

**Phase 3 — Generate fresh production secrets (run locally, paste into Render Dashboard only):**
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Phase 4 — Post-deploy verification (Render Shell + external checks):**
```bash
# Verify best.pt SHA-256 on Render Persistent Disk
sha256sum /var/data/safesite_ai/models/best.pt
# Expected: 6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863

# Bootstrap initial ADMIN interactively ONLY if deploying against a brand-new empty DB
python -m app.services.bootstrap_admin

# Smoke-check live endpoints
curl -sf https://<render-service>.onrender.com/api/v1/health
curl -sf https://<render-service>.onrender.com/api/v1/health/db
```

*(Push to GitHub `origin/main` only after explicit approval and secret review.)*

---

## 11. Final Summary & Phase 2 Readiness

- **Total `PASS` findings:** **14**
- **Total `WARNING` findings:** **15**
- **Total `BLOCKER` findings:** **7**
- **Overall Verdict:** **NO-GO for direct deployment today** — **READY for Phase 2 (Deployment Configuration & Hardening Preparation)** once you approve the decisions below.

### Actions Requiring Your Approval Before Phase 2
1. **Render Plan Tier:** Confirm **Standard (2 GB RAM) + Persistent Disk** (full live YOLO + RAG + uploads) vs **Starter/Free (512 MB RAM)** (API + Groq + Atlas only, ML deferred).
2. **`best.pt` Delivery Method:** Confirm whether to upload `best.pt` manually to the Render Persistent Disk or host it in a private S3/R2/Hugging Face bucket for startup download + SHA-256 verification.
3. **Production Hardening Edits (optional in Phase 2):** Approve adding `frontend/vercel.json`, `backend/Dockerfile`, `backend/.dockerignore`, `render.yaml`, `backend/storage/documents/.gitkeep`, updating `.gitignore` to track `backend/.env.production.example`, cleaning duplicate keys in local `backend/.env`, gating `/docs` & `/redoc` behind `DEBUG`, tightening CORS methods/headers, raising `JWT_SECRET_KEY` minimum check to 32 chars in production, and failing/warning when `VITE_API_BASE_URL` is missing in production builds.
4. **MongoDB Atlas Allowlist:** Confirm whether to allowlist Render's regional outbound IPs and confirm your current local IP (`103.174.160.18` last observed) if live local testing is needed.
5. **Licensing Sign-off:** Confirm deployment is academic/non-commercial (or AGPL-3.0 compliant) before hosting Ultralytics YOLO26n publicly.
6. **Production Domains:** Provide the exact Vercel URL (and custom domain, if any) so `CORS_ORIGINS` and `VITE_API_BASE_URL` can be configured accurately.
