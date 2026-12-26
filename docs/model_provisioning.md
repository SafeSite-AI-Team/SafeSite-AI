# SafeSite AI — Secure YOLO Model Provisioning Guide

The trained YOLO26n PPE detection weights (`best.pt`) are intentionally **excluded from Git** (`*.pt`, `backend/storage/models/*`) and **excluded from Docker images** (`backend/.dockerignore`). Never commit model weights to GitHub.

## 1. Verified Artifact Identity

- **Filename:** `best.pt`
- **Architecture:** YOLO26n (`640` imgsz)
- **Expected size:** `5,450,629` bytes (~5.20 MiB)
- **Expected SHA-256:**
  ```text
  6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863
  ```
- **Target path on Render Persistent Disk:** `/var/data/safesite_ai/models/best.pt`
- **Environment variable:** `YOLO_MODEL_PATH=/var/data/safesite_ai/models/best.pt`

## 2. Licensing Gate (Read Before Provisioning)

- Ultralytics (`ultralytics` package and YOLO26n weights trained with Ultralytics) defaults to **AGPL-3.0**.
- `backend/Dockerfile` defaults `INSTALL_ULTRALYTICS=false`.
- Enable `INSTALL_ULTRALYTICS=true` **only** if your deployment complies with AGPL-3.0 (e.g., academic/research or open-source release) or holds a valid **Ultralytics Enterprise License**.
- Real-media independent PPE validation remains `not_run`; do **not** enable unsupervised safety-critical enforcement.

## 3. Recommended Provisioning Option A — Direct Upload to Render Persistent Disk

1. Ensure the Render Web Service has the Persistent Disk mounted at `/var/data/safesite_ai`.
2. Upload `best.pt` directly to the disk via SSH/SCP (using Render's SSH key configuration) or from a temporary **short-lived private pre-signed URL** inside the Render Shell:
   ```bash
   mkdir -p /var/data/safesite_ai/models
   # Option A1 (from your workstation via Render SSH):
   # scp backend/storage/models/best.pt <render-ssh-target>:/var/data/safesite_ai/models/best.pt

   # Option A2 (inside Render Shell using a short-lived private pre-signed URL):
   curl -fSL "<PRIVATE_PRESIGNED_URL>" -o /var/data/safesite_ai/models/best.pt.tmp
   chmod 600 /var/data/safesite_ai/models/best.pt.tmp
   ```
3. Verify the **exact** SHA-256 checksum **before** moving into place:
   ```bash
   echo "6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863  /var/data/safesite_ai/models/best.pt.tmp" | sha256sum -c -
   mv /var/data/safesite_ai/models/best.pt.tmp /var/data/safesite_ai/models/best.pt
   ```
4. If the checksum fails, **delete** the `.tmp` file immediately and stop — do not start inference with unverified weights.

## 4. Alternative Option B — Private Object Storage (AWS S3 / Cloudflare R2 / Private HF)

1. Store `best.pt` inside a **private** bucket (block public read access).
2. Grant read-only, single-object IAM access to the deployment runner or download manually via short-lived pre-signed URL during initial disk bootstrap.
3. Always enforce the SHA-256 check in step 3 above before exposing the file to `YOLO_MODEL_PATH`.

## 5. Post-Provisioning Verification

1. Verify `GET /api/v1/videos/model-status` (authenticated) reports `weights_exist: true` (and `ultralytics_installed: true` only when opted in).
2. Confirm `GET /api/v1/workers/status` reports `api_process_isolation.isolated: true` (`torch`/`ultralytics` never loaded inside the FastAPI process).
3. Record provisioning date, operator, and verified SHA-256 in your deployment log.
