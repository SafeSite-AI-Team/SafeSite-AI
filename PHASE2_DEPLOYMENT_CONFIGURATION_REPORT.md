# SafeSite AI — Phase 2: Deployment Configuration & Hardening Report

**Date:** 2026-12-26
**Target Stack:** Vercel (Frontend) · Render (Backend, Docker) · MongoDB Atlas (`safesite_ai`) · Groq API
**Repository:** `https://github.com/SafeSite-AI-Team/SafeSite-AI.git` (`main`, not pushed yet)
**Predecessor:** [PHASE1_DEPLOYMENT_READINESS_AUDIT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/PHASE1_DEPLOYMENT_READINESS_AUDIT.md)

---

## 1. Files Created or Modified

### Created
| File | Purpose |
|---|---|
| [frontend/vercel.json](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vercel.json) | React Router SPA fallback rewrite (`/index.html`), immutable caching on `/assets/*`, baseline security headers |
| [backend/Dockerfile](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/Dockerfile) | Pinned `python:3.11-slim`, CPU-only PyTorch wheels, opt-in `INSTALL_ULTRALYTICS=false` (AGPL-3.0 gate), non-root `appuser`, single-worker `uvicorn` binding `0.0.0.0:${PORT:-8000}` with proxy headers, stdlib `HEALTHCHECK` |
| [backend/.dockerignore](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.dockerignore) | Excludes `.venv/`, `.env*`, `storage/*` runtime media, `*.pt`, `*.faiss`, `tests/`, caches, docs, and `.git/` |
| [render.yaml](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/render.yaml) | Render Blueprint: Docker web service, `plan: standard`, `numInstances: 1`, Persistent Disk (`/var/data/safesite_ai`, `20 GB`), `healthCheckPath: /api/v1/health`, `autoDeploy: false`, all secrets marked `sync: false` |
| [backend/storage/documents/.gitkeep](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/storage/documents/.gitkeep) | Tracks the missing empty `documents/` storage directory |
| [docs/model_provisioning.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/model_provisioning.md) | Secure provisioning & SHA-256 verification procedure for `best.pt` without committing weights to Git |
| [backend/tests/test_deployment_config.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/tests/test_deployment_config.py) | 5 unit tests covering production security validators, hidden `/docs`, restricted CORS, and Vercel/Docker/Render config integrity |

### Modified
| File | Change Summary |
|---|---|
| [.gitignore](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/.gitignore) | Added `!.env.production.example` so the secret-free production template is tracked in Git |
| [backend/.gitignore](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.gitignore) | Added `!.env.production.example` to match root `.gitignore` |
| [backend/.env.production.example](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.env.production.example) | Aligned storage paths to Render Persistent Disk (`/var/data/safesite_ai`), added `HOST=0.0.0.0`, `FORWARDED_ALLOW_IPS`, `HF_HOME`, `YOLO_CONFIG_DIR`, and documented `VITE_API_BASE_URL` (placeholders only) |
| [backend/app/core/config.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/core/config.py) | Added `validate_production_security` model validator active **only** when `APP_ENV=production`: rejects wildcard `*` in `CORS_ORIGINS`, rejects non-empty `JWT_SECRET_KEY < 32` chars, and rejects invalid non-empty Fernet `CAMERA_ENCRYPTION_KEY` |
| [backend/app/main.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/main.py) | Disabled `/docs`, `/redoc`, `/openapi.json` when `APP_ENV=production` and `DEBUG=false`; tightened CORS `allow_methods` & `allow_headers` (no wildcards) and exposed `X-Request-ID`, `Retry-After`, `Content-Disposition` |
| [backend/app/schemas/health.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/app/schemas/health.py) | Changed `RootResponse.docs_url` to `str | None` so `GET /` truthfully returns `null` when docs are hidden in production |
| [frontend/vite.config.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vite.config.ts) | Added build-time validation: throws on `VERCEL=1` if `VITE_API_BASE_URL` is missing, non-HTTPS, or points to `localhost`/`127.0.0.1`; warns locally without breaking dev/test builds |

**Untouched (verified):**
- `backend/.env` (LastWriteTime `2026-12-24 15:13:05` — unmodified)
- `frontend/.env` (LastWriteTime `2026-12-23 19:19:50` — unmodified)
- `backend/storage/models/best.pt` (unmodified, gitignored)
- `backend/requirements.txt` (unmodified — see Dependency Compatibility below)
- All frontend UI pages, routes, auth logic, MongoDB records, and Git history (no commits/pushes)

---

## 2. Phase 1 Blockers Status

### Resolved in Repository Configuration (5 of 7)
- **B-01 (Vercel SPA fallback):** Resolved via [frontend/vercel.json](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vercel.json) + `VERCEL=1` HTTPS build guard in [frontend/vite.config.ts](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/frontend/vite.config.ts).
- **B-02 (Render config & Python 3.11 pin):** Resolved via [backend/Dockerfile](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/Dockerfile) (`FROM python:3.11-slim`, `0.0.0.0:${PORT:-8000}`, `--workers 1`, `--proxy-headers`), [backend/.dockerignore](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.dockerignore), and [render.yaml](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/render.yaml).
- **B-04 (Ephemeral disk config):** Resolved at the configuration level by defining a `20 GB` Render Persistent Disk at `/var/data/safesite_ai` in `render.yaml` and mapping all storage/cache env vars (`STORAGE_DIR`, `UPLOAD_DIR`, `EVIDENCE_DIR`, `REPORTS_DIR`, `DOCUMENTS_DIR`, `FAISS_DIR`, `MODELS_DIR`, `FAISS_INDEX_PATH`, `YOLO_MODEL_PATH`, `HF_HOME`, `YOLO_CONFIG_DIR`).
- **B-06 (CPU-only PyTorch & RAM sizing):** Resolved at the configuration level by pre-installing CPU-only wheels (`https://download.pytorch.org/whl/cpu`) in `Dockerfile` and sizing `render.yaml` to `plan: standard` (2 GB RAM) instead of 512 MB Free/Starter.
- *(Additional Warnings Resolved: `W-02` tracked `.env.production.example`, `W-03` `documents/.gitkeep`, `W-04` proxy headers in `Dockerfile` / `render.yaml`, `W-05` docs hidden in prod, `W-06` explicit CORS methods/headers & wildcard rejection in prod, `W-07` `>= 32`-char JWT check in prod, `W-10` Vercel build-time `VITE_API_BASE_URL` HTTPS guard.)*

### Remaining Until Hosting / Approval (2 Code/Ops + External Setup)
- **B-03 (`ultralytics` opt-in gate — awaiting licensing confirmation):** Intentionally kept **disabled by default** (`INSTALL_ULTRALYTICS=false` in `backend/Dockerfile` and commented in `backend/requirements.txt`) so AGPL-3.0 code is not enabled without explicit approval. Video PPE processing will return HTTP `503` on Render until you opt in via Docker build arg (`INSTALL_ULTRALYTICS=true`) after confirming academic/AGPL-3.0 or Ultralytics Enterprise compliance.
- **B-05 (`best.pt` delivery — Phase 3/4 runtime step):** Provisioning procedure documented in [docs/model_provisioning.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/model_provisioning.md), but actual upload to the Render Persistent Disk happens after the Render service is created.
- **B-07 (Cloud secrets & Atlas allowlist — Phase 3 runtime step):** Actual values for `MONGODB_URI`, `JWT_SECRET_KEY`, `CAMERA_ENCRYPTION_KEY`, `GROQ_API_KEY`, `GROQ_MODEL`, `CORS_ORIGINS`, `VITE_API_BASE_URL`, and MongoDB Atlas Network Access for Render outbound IPs must be entered in Vercel/Render/Atlas Dashboards during Phase 3.
- **Docker image build smoke test:** Local Docker Desktop daemon was not running (`open //./pipe/docker_engine`), so `docker build` was **not** executed locally; Linux container build + worker execution remain to be verified once Docker Desktop is started or during Render's first deploy.
- **Local `backend/.env` cleanup (`W-01`):** Duplicate `GROQ_API_KEY`/`GROQ_MODEL` lines were left untouched per Phase 2 strict rule ("do not change local secrets"). Clean them manually later if desired.

---

## 3. Security Verification

- **Git ignore verification (`git check-ignore`):** Confirmed `backend/.env`, `frontend/.env`, and `backend/storage/models/best.pt` remain **ignored**. Confirmed `backend/.env.production.example` and `backend/storage/documents/.gitkeep` are **trackable**.
- **Production fail-fast validators:** Verified by pytest — `APP_ENV=production` rejects wildcard `CORS_ORIGINS`, `JWT_SECRET_KEY < 32` chars, and malformed `CAMERA_ENCRYPTION_KEY` without breaking unconfigured initial `/api/v1/health` boot checks.
- **Production docs exposure:** `/docs`, `/redoc`, and `/openapi.json` return HTTP `404` when `APP_ENV=production` and `DEBUG=false`; `GET /` returns `docs_url: null`.
- **CORS tightening:** Explicit `allow_methods` (`GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD`), explicit `allow_headers` (`Authorization, Content-Type, Accept, X-Request-ID`), and `expose_headers` (`X-Request-ID, Retry-After, Content-Disposition`). Untrusted origins rejected (`400`, no `Access-Control-Allow-Origin`).
- **Frontend HTTPS guard:** Verified live — setting `VERCEL=1` with `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1` exited `1` with `Error: VITE_API_BASE_URL must use HTTPS on Vercel to avoid Mixed Content.`
- **OpenMP & secrets isolation:** `KMP_DUPLICATE_LIB_OK` is **never** set in `Dockerfile`, `render.yaml`, or runtime code; `backend/.dockerignore` keeps `.env*`, `*.pt`, and local media out of images; non-root `appuser` (UID `10001`) runs the server.
- **Upload limits:** Streaming `1 MiB` chunk checks (`200 MB` video / `25 MB` document), extension/MIME validation, UUID filenames, and path-containment helpers remain intact.

---

## 4. Dependency Compatibility & CPU-Only Strategy

No dependencies were blindly upgraded (`backend/requirements.txt` and `frontend/package-lock.json` preserved as verified):
- **PyTorch & Torchvision (CPU-only):** `Dockerfile` pre-installs `torch>=2.5.0,<3.0.0` and `torchvision>=0.20.0,<1.0.0` from `https://download.pytorch.org/whl/cpu` **before** `pip install -r requirements.txt`, preventing `sentence-transformers` from pulling multi-GB Linux CUDA wheels.
- **FAISS (`faiss-cpu>=1.9.0,<1.11.0`) + `libgomp1`:** Debian `python:3.11-slim` installs `libgomp1` for OpenMP runtime support alongside CPU `torch`. Worker subprocess isolation remains active.
- **OpenCV (`opencv-python-headless>=4.10.0,<5.0.0`):** Preserved headless (no GUI deps by default).
- **Ultralytics (`INSTALL_ULTRALYTICS=false` default):** Opt-in only due to **AGPL-3.0** licensing. When opted in (`true`), `Dockerfile` installs `libgl1` + `libglib2.0-0`, installs `ultralytics>=8.3.0,<9.0.0`, removes non-headless `opencv-python` if pulled, and force-reinstalls `opencv-python-headless` with `--no-deps`.
- **Groq (`groq>=0.13.0,<2.0.0`):** Lightweight HTTPS client; no extra native libs.
- **Known deprecation notice:** Existing `faiss/loader.py:49` `numpy.core._multiarray_umath` warning remains unchanged (non-blocking).

---

## 5. Build & Test Results

| Check | Command | Result |
|---|---|---|
| Backend lint | `backend\.venv\Scripts\ruff.exe check backend` | **PASS** — `All checks passed!` |
| Backend tests | `backend\.venv\Scripts\pytest.exe backend\tests --tb=short` | **PASS** — **`97 passed, 1 warning`** in `69.56s` (`92` existing + `5` new) |
| `render.yaml` & `vercel.json` parse | Python `yaml.safe_load` / `json.loads` | **PASS** — `safesite-ai-backend`, `plan=standard`, `disk=/var/data/safesite_ai`, `32` env entries; `vercel.json` keys `['rewrites', 'headers']` |
| Git ignore verification | `git check-ignore ...` | **PASS** — `.env` & `best.pt` ignored; `.env.production.example` & `documents/.gitkeep` trackable |
| Frontend lint | `npm --prefix frontend run lint` | **PASS** — `0 errors, 1 pre-existing warning` (`ThemeContext.tsx:97`) |
| Frontend tests | `npm --prefix frontend run test -- --maxWorkers=1` | **PASS** — `5/5` files, **`17/17` tests** in `16.83s` |
| Frontend production build | `npm --prefix frontend run build` | **PASS** — `tsc -b && vite build`, `2,162` modules, `5.58s` |
| Vercel HTTPS build guard | `VERCEL=1 VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1 vite build` | **PASS** (rejected as expected, exit `1`) |
| Local `docker build` | `docker info` | **NOT RUN** — Docker Desktop daemon is stopped locally |

*(Minor catch fixed during validation: `vite.config.ts` initially referenced `process`/`console` without `@types/node` in `tsconfig.node.json`; replaced with typed `globalThis` access so zero new npm packages were required.)*

---

## 6. Render Resource, Storage & Model Provisioning Summary

- **Recommended Render Plan:** **Standard (`2 GB RAM / 1 CPU`)**, `numInstances: 1`, Docker runtime (`backend/Dockerfile`). Free/Starter (`512 MB`) cannot safely hold FastAPI + lazy Embedding Worker + lazy Vision Worker simultaneously.
- **Persistent Disk:** `20 GB` mounted at `/var/data/safesite_ai` storing:
  - `uploads/` (videos), `evidence/` (JPEGs), `documents/` (manuals), `reports/` (JSON), `faiss/` (`index.faiss` + `.meta.json`), `models/` (`best.pt`), `hf_cache/` (`HF_HOME`), `yolo_config/` (`YOLO_CONFIG_DIR`).
  - Remember to back up MongoDB Atlas snapshots and persistent disk artifacts regularly; FAISS can be rebuilt from MongoDB `document_chunks` via `POST /api/v1/documents/knowledge-base/rebuild`.
- **Model Provisioning (`best.pt`):** Follow [docs/model_provisioning.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/model_provisioning.md) — upload directly to `/var/data/safesite_ai/models/best.pt` (never commit to GitHub) and verify SHA-256 `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863` before moving into place.

---

## 7. Production Environment Variable Reference (Names & Safe Placeholders Only)

| Variable | Where Set | Example / Safe Placeholder |
|---|---|---|
| `MONGODB_URI` | Render Dashboard (`sync: false`) | `mongodb+srv://<user>:<password>@<cluster>/?retryWrites=true&w=majority` |
| `JWT_SECRET_KEY` | Render Dashboard (`sync: false`) | Generate fresh `>= 32` chars (`secrets.token_urlsafe(48)`) |
| `CAMERA_ENCRYPTION_KEY` | Render Dashboard (`sync: false`) | Generate fresh Fernet key (`Fernet.generate_key().decode()`) |
| `GROQ_API_KEY` | Render Dashboard (`sync: false`) | `<groq-api-key>` |
| `GROQ_MODEL` | Render Dashboard (`sync: false`) | `openai/gpt-oss-120b` |
| `CORS_ORIGINS` | Render Dashboard (`sync: false`) | `https://<your-project>.vercel.app` |
| `STORAGE_DIR` | `render.yaml` | `/var/data/safesite_ai` (plus `UPLOAD_DIR`, `EVIDENCE_DIR`, `REPORTS_DIR`, `DOCUMENTS_DIR`, `FAISS_DIR`, `MODELS_DIR`, `FAISS_INDEX_PATH`, `YOLO_MODEL_PATH`, `HF_HOME`, `YOLO_CONFIG_DIR`) |
| `VITE_API_BASE_URL` | **Vercel** Project Env Vars (Production & Preview) | `https://<your-render-service>.onrender.com/api/v1` |

*(Full backend variable list maintained in [backend/.env.production.example](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/backend/.env.production.example).)*

---

## 8. Exact Next Steps for Phase 3 (Awaiting Your Approval)

1. **Review & approve Phase 2 changes**, and confirm whether to set `INSTALL_ULTRALYTICS=true` on Render (academic/AGPL-3.0 or Enterprise license).
2. **Optional local Docker smoke test:** Start Docker Desktop and run `docker build -t safesite-ai-backend ./backend` (plus `--build-arg INSTALL_ULTRALYTICS=true` if opting in).
3. **Commit & push approved changes to GitHub** (`origin/main` at `https://github.com/SafeSite-AI-Team/SafeSite-AI`).
4. **Provision Render Web Service (`render.yaml`):**
   - Select **Standard (2 GB RAM)** + `20 GB` Persistent Disk at `/var/data/safesite_ai`.
   - Enter all `sync: false` secrets in Render Dashboard.
   - Copy Render's regional **Outbound IP Addresses** and add them to **MongoDB Atlas Network Access**.
5. **Provision Vercel Project:**
   - Import the repo with **Root Directory: `frontend`**, Framework: **Vite**, Build: `npm run build`, Output: `dist`.
   - Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1` and deploy.
   - Update Render's `CORS_ORIGINS` with the exact final Vercel HTTPS domain.
6. **Provision `best.pt` on Render Persistent Disk** per [docs/model_provisioning.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/model_provisioning.md) and verify SHA-256.
7. **Post-deploy live verification:** Check `/api/v1/health`, `/api/v1/health/db`, live login/RBAC, `/api/v1/workers/status`, Groq chatbot, document indexing/FAISS rebuild, and (if opted in) video PPE processing.
