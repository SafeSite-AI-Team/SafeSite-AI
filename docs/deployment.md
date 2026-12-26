# SafeSite AI — Deployment & Operations Guide (Phase 7)

This guide covers safe deployment preparation, configuration, worker lifecycle, backups, monitoring, security checks, and licensing review obligations. **Do not expose development servers directly to the public internet.**

---

## 1. Deployment Architecture

```text
Internet / Site LAN (HTTPS)
   └── Reverse Proxy (Nginx / Caddy / Cloud Load Balancer — TLS, rate limit, upload cap)
         ├── Static SPA Bundle (frontend/dist/)
         └── FastAPI API Process (127.0.0.1:8000, uvicorn)
               ├── MongoDB Atlas (TLS + IP Allowlist + least-privilege DB user)
               ├── Groq Cloud API (HTTPS outbound)
               ├── Persistent Local Storage (uploads, evidence, documents, reports, faiss, models)
               ├── Subprocess: Vision Worker (app.workers.vision_worker — YOLO26n + ByteTrack)
               └── Subprocess: Embedding Worker (app.workers.embedding_worker — all-MiniLM-L6-v2)
```

---

## 2. Environment Configuration

1. Copy [backend/.env.production.example](../backend/.env.production.example) to your host's secret-managed `.env` (never commit `.env`).
2. Generate unique cryptographically strong secrets:
   - `JWT_SECRET_KEY`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
   - `CAMERA_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
3. Set `APP_ENV=production`, `DEBUG=false`, `LOG_FORMAT=json`, and explicit HTTPS `CORS_ORIGINS`.
4. **Never** set `KMP_DUPLICATE_LIB_OK=TRUE`. Keep FAISS inside the FastAPI process and PyTorch inside the isolated worker subprocesses.
5. Frontend build configuration (`frontend/.env.production`):
   - Set `VITE_API_BASE_URL=https://api.safesite.example.com/api/v1`.
   - **Never** place backend secrets in `VITE_*` variables (they are bundled into client JS).

---

## 3. Startup & Build Commands

### Backend (run from `backend/`)
```powershell
uv venv --python 3.11 .venv
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --workers 1
```
> **Note on `--workers`:** Run `--workers 1` when using the in-memory `SlidingWindowRateLimiter`, local FAISS sidecar files, and singleton `WorkerManager`. For horizontal scaling, move rate limiting to the reverse proxy/Redis, store media/models in object storage, and run vision/embedding workers as dedicated worker services or Linux/Docker containers.

### Worker Lifecycle
- Workers spawn **lazily** on first video-processing or embedding request (so API startup and health checks remain fast and never fail if ML models aren't loaded yet).
- Inspect live state via `GET /api/v1/workers/status` and `GET /api/v1/videos/model-status` (authenticated).
- FastAPI lifespan teardown automatically invokes `worker_manager.shutdown_all()` to stop both workers cleanly.

### Frontend Static Build (run from `frontend/`)
```powershell
npm ci
npm run build
```
Serve `frontend/dist/` behind Nginx/Caddy with SPA fallback (`try_files $uri /index.html;`) and HTTPS.

---

## 4. MongoDB Atlas Setup

1. Enable Atlas **Network Access** IP allowlisting strictly for the deployment host's static egress IP(s) — never `0.0.0.0/0` in production.
2. Use a dedicated least-privilege database user scoped to `safesite_ai`.
3. Startup automatically and idempotently initializes all `15` collections and `59` indexes (`users`, `cameras`, `zones`, `safety_rules`, `incidents`, `detections`, `evidence`, `notifications`, `reviews`, `documents`, `document_chunks`, `reports`, `revoked_tokens`, `videos`, `incident_explanations`).
4. Bootstrap the first `ADMIN` interactively via `python -m app.services.bootstrap_admin` (no default credentials exist).

---

## 5. Storage Directories & Permissions

Mount persistent, encrypted disk volumes with read/write access limited to the service account:
- `uploads/` — uploaded video clips (UUID names)
- `evidence/` — captured incident evidence JPEGs
- `documents/` — uploaded PDF/DOCX/TXT safety manuals
- `reports/` — generated daily/weekly JSON reports
- `faiss/` — `index.faiss` + atomic `.meta.json` sidecar (do **not** share across concurrent writers)
- `models/` — verified `best.pt` weights (SHA-256 `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`)

---

## 6. Logging & Monitoring

- Set `LOG_FORMAT=json` in production for structured ingestion (Splunk, Loki, CloudWatch, ELK).
- Every HTTP response carries `X-Request-ID` for end-to-end correlation.
- Monitor:
  - `GET /api/v1/health` (service & storage readiness)
  - `GET /api/v1/health/db` (live Atlas ping + latency)
  - `GET /api/v1/workers/status` (vision/embedding status, restart counts, `api_process_isolation.isolated`)
  - HTTP `429` spikes on `/auth/login`, HTTP `503` spikes on DB/Groq/workers, disk usage under `STORAGE_DIR`.

---

## 7. Backup & Recovery Procedures

1. **MongoDB Atlas:** Enable automated continuous cloud backups/snapshots; test point-in-time restore quarterly into an isolated staging DB.
2. **Storage volumes:** Back up `documents/`, `evidence/`, `uploads/`, `reports/`, and `models/` daily to encrypted off-host storage.
3. **FAISS index recovery:** If `index.faiss` and `.meta.json` become inconsistent or corrupted, call `POST /api/v1/documents/knowledge-base/rebuild` as `ADMIN` to regenerate vectors atomically from MongoDB `document_chunks` via the embedding worker.
4. **Secret rotation:**
   - Rotating `JWT_SECRET_KEY` invalidates active tokens (users re-authenticate).
   - Rotating `CAMERA_ENCRYPTION_KEY` requires decrypting/re-encrypting `stream_credentials_encrypted` in `cameras` using MultiFernet or a maintenance migration.

---

## 8. Pre-Deployment Security Checklist

- [ ] `DEBUG=false`, `APP_ENV=production`, `LOG_FORMAT=json`.
- [ ] TLS terminated at reverse proxy with HSTS enabled; `CORS_ORIGINS` restricted to exact HTTPS domains.
- [ ] Reverse proxy enforces max upload body size (`<= 200 MB` video / `<= 25 MB` doc) and shared auth rate limits.
- [ ] `JWT_SECRET_KEY` and `CAMERA_ENCRYPTION_KEY` freshly generated and stored in a secrets manager.
- [ ] MongoDB Atlas IP allowlist restricted; backup/restore tested.
- [ ] `.env`, `*.pt`, private media, and `storage/*` verified excluded from Git.
- [ ] `python -m pip check` / `uv pip check` reviewed (note intentional `opencv-python-headless` vs `opencv-python` metadata notice on Windows).
- [ ] Independent real-media PPE validation completed **before** enabling any operational alerting.

---

## 9. Licensing Obligations (Mandatory Commercial Review)

- **Ultralytics YOLO26n (`best.pt` & `ultralytics` package):** Default license is **AGPL-3.0**. Suitable for academic/research or fully open-sourced AGPL-3.0 projects. **Closed-source, proprietary, or commercial deployment requires purchasing an Ultralytics Enterprise License** (or replacing the detector behind `ObjectDetector` with a permissively licensed Apache-2.0 model).
- **Ultralytics Construction-PPE Dataset:** Licensed under **CC BY 4.0** — retain creator attribution, link to the CC BY 4.0 license, and document modifications.
- **Other dependencies:** Review notices for `sentence-transformers` / Hugging Face model cards (`all-MiniLM-L6-v2`), `faiss-cpu`, `PyTorch`, `OpenCV`, and `Groq Cloud` Terms of Service.

---

## 10. Known Limitations

1. **Real-media PPE validation pending:** No raw construction images or real CCTV clips have been evaluated; `independent_test_metrics` is `not_run`. Colab `val` recall on `no_helmet` (`0.5970`) and `no_vest` (`0.6615`) is unsuitable for unsupervised safety-critical enforcement.
2. **Camera diagnostics:** `POST /api/v1/cameras/{camera_id}/probe` performs TCP reachability only — live RTSP authentication, frame decoding, reconnection loops, and continuous streaming are **not** implemented.
3. **In-memory rate limiter:** Per-process only (use Nginx/Redis when horizontally scaling).
4. **No dedicated push-notification API / WebSockets / `DELETE /reports/{id}` endpoint:** Header alerts derive transparently from `GET /api/v1/incidents?status=OPEN`.
5. **Cold embedding worker start:** First RAG embed request incurs ~11–12s model load time on CPU.
6. **Playwright E2E tests:** Not installed in the current environment; automated UI checks run via Vitest + Testing Library.
