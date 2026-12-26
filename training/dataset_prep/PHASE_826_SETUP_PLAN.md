# SafeSite AI — Phase 8.2.6 Privacy-Preserving Local Annotation Setup Plan

> [!IMPORTANT]
> **PLAN ONLY — DO NOT EXECUTE ANY STEP** until explicitly approved by the user and after legal/consent/safety blockers (`G1`–`G2`) are cleared where applicable.

**Target architecture:** Non-OneDrive **VeraCrypt AES-256** vaults + **Docker Desktop (WSL2)** + **localhost-only (`127.0.0.1`) self-hosted CVAT** (no Nuclio/cloud auto-labeling) + **`ffmpeg` / `ffprobe`** for audio/metadata stripping and keyframe extraction.

---

## Step-by-Step Dependency & Setup Sequence

### Step 0 — Host Pre-Checks (User Runs Manually in Normal/Admin Host Shell)
*Prerequisites: none. Unlocks sandbox-blind items.*
1. Check Windows **Device Encryption** status: `manage-bde -status C:` (elevated PowerShell) or Windows Settings → *Privacy & security* → *Device encryption*.
2. Check **OneDrive** sync exclusion status and confirm `C:\SafeSite_Local_Data` is **outside** `OneDrive`.
3. Inspect WSL2 and existing Docker state (after approval to check Docker Desktop): `wsl -l -v` and verify whether any existing containers/volumes live inside `AppData\Local\Docker\wsl`.
4. Confirm exact free RAM when idle (`Task Manager` → *Performance* → *Memory*; target **`≥ 8 GB` free** before starting CVAT).

### Step 1 — Provision Non-OneDrive Encrypted Storage (`VeraCrypt`)
*Depends on: Step 0 + explicit approval to install `VeraCrypt`.*
1. Install **`VeraCrypt`** (verify official hash/signature or via approved `winget` package).
2. Create **non-OneDrive root directory**: `C:\SafeSite_Local_Data\`.
3. Create **two separate AES-256 encrypted file containers** (strong passphrase stored offline in password manager — never in `.env`/Git/chat!):
   - `C:\SafeSite_Local_Data\pilot_vault.vc` (**`15 GB`** fixed) → mounts e.g. `V:\` for raw/stripped pilot clips, `1 fps` keyframes, CVAT XML/YOLO exports, and private error crops.
   - `C:\SafeSite_Local_Data\consents_vault.vc` (**`500 MB`** fixed) → mounts e.g. `W:\` **separately** for signed site authorizations, worker consent forms, safety checklists, and withdrawal log.
4. Confirm OneDrive **cannot** see or sync `C:\SafeSite_Local_Data\`, `V:\`, or `W:\`.
5. Test unmount/remount cycle **before** placing any real data inside.

### Step 2 — Install `ffmpeg` and `ffprobe`
*Depends on: explicit approval to install.*
1. Install static `ffmpeg` build (e.g., via approved `winget` Gyan.FFmpeg release) and verify `ffmpeg -version` + `ffprobe -version`.
2. Dry-run metadata stripping on a **harmless dummy/synthetic test clip** (NOT real worker video):
   - Strip audio & metadata: `ffmpeg -i in.mp4 -an -map_metadata -1 -c:v copy out.mp4`
   - Verify with `ffprobe -show_format -show_streams out.mp4` (confirm zero audio stream, zero GPS/EXIF/encoder tags).
   - Extract `1 fps` keyframes: `ffmpeg -i out.mp4 -vf fps=1 keyframes/%06d.jpg`.

### Step 3 — Configure WSL2 Memory Cap & Start Docker Desktop
*Depends on: Step 0 (`≥ 8 GB` free idle RAM recommended) + explicit approval to configure `.wslconfig` and start Docker Desktop.*
1. Create/review `%USERPROFILE%\.wslconfig` capping VM resources so the 15.69 GB host stays responsive:
   - `memory=6GB`, `swap=2GB`, `processors=6` (adjust downward to `5GB` if needed once measured).
2. Start Docker Desktop manually and verify `docker info`, `docker compose version` (or standalone `docker-compose version`), and existing containers/images (`docker ps -a`, `docker images`).
3. Ensure **zero** unintended exposure of Docker daemon TCP port (`2375`).

### Step 4 — Deploy Localhost-Only Self-Hosted CVAT (`127.0.0.1:8080`)
*Depends on: Steps 1 & 3 + explicit approval to download CVAT Docker images (`~8–15 GB`).*
1. Clone official `cvat-ai/cvat` at a pinned release tag into `C:\SafeSite_Local_Data\cvat\` (outside `OneDrive\`, outside SafeSite repo!).
2. Configure CVAT Docker Compose overrides **strictly for offline privacy**:
   - Bind HTTP strictly to **`127.0.0.1:8080`** (never `0.0.0.0:8080`!).
   - **Omit** `serverless` / Nuclio auto-annotation overlays and any external AI/cloud connectors.
   - Disable telemetry/analytics egress (or drop optional `clickhouse`/`vector` analytics services if supported by the pinned release to save RAM!).
   - Configure host firewall rule blocking outbound internet access from CVAT backend/worker containers after initial image pull.
   - Create an opaque local admin account (`evaluator_local` / `local@invalid.local`) so exported CVAT XML `<meta><job><owner>` contains **zero PII**.
   - **Privacy note for CVAT media volume:** When annotating real consented footage, **either** ensure OS full-disk encryption (Device Encryption) is active **or** bind CVAT's media/data directory inside the mounted encrypted volume `V:\cvat_data\` (and purge Docker volumes via `docker compose down -v` at retention expiry!).

### Step 5 — Offline Smoke Test (Harmless Synthetic Video Only!)
*Depends on: Steps 1–4.*
1. Create a short synthetic 5-second test clip (no real people).
2. Upload locally to `http://127.0.0.1:8080`, verify:
   - Task creation using the dual-mode schema ([PHASE_825_LOCAL_ANNOTATION_SCHEMA.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_LOCAL_ANNOTATION_SCHEMA.md)).
   - Export `CVAT for video 1.1` XML (verify zero real email/name in `<owner>`).
   - Export `YOLO 1.1` `.txt` labels and pass `validate_yolo_label_file()`.
   - Confirm peak RAM usage stays within host budget and zero outbound cloud traffic occurs.
3. Delete the smoke-test task cleanly.

### Step 6 — Legal / Safety / Consent Gate (Separate From Tech Setup!)
*Must complete **before** any real construction-site recording begins:*
- Legal counsel / IRB approves final forms derived from [PHASE_825_CONSENT_TEMPLATES.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_CONSENT_TEMPLATES.md).
- Site-owner authorization, worker consent, and Safety-Supervisor Checklist signed and placed into `consents_vault.vc` (`W:\`).

---

## Dependency Graph

```text
Step 0 (Host admin checks: Device Encryption, WSL2, idle RAM, OneDrive)
  ├── Step 1 (VeraCrypt + C:\SafeSite_Local_Data\ + pilot_vault.vc / consents_vault.vc)
  ├── Step 2 (ffmpeg + ffprobe install & dummy test)
  └── Step 3 (.wslconfig cap + start Docker Desktop)
        └── Step 4 (Localhost-only CVAT pinned release, no Nuclio, PII-free owner)
              └── Step 5 (Synthetic-only offline smoke test)
                    └── Step 6 (Legal/Consent/Safety sign-off -> ready for pilot!)
```
