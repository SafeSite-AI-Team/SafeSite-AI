# SafeSite AI — Phase 8.2.6 Local Infrastructure Readiness Audit

**Date:** 2026-12-24  
**Mode:** Strictly read-only inspection (**zero installs, zero service starts/stops, zero config changes, zero encrypted volumes created, zero downloads, zero access to `.env`/secrets, zero edits to `best.pt`, datasets, MongoDB, or application code**).

**Companion deliverables:**
- [PHASE_826_SETUP_PLAN.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_826_SETUP_PLAN.md)
- [PHASE_826_BLOCKER_REGISTER.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_826_BLOCKER_REGISTER.md)

---

## Executive Verdict: **`TECHNICALLY FEASIBLE — CONDITIONAL (RAM & SETUP GAPS)`**

Localhost-only self-hosted CVAT (`127.0.0.1`) is **technically feasible** on this machine's disk (`326.98 GB` free) and CPU (`12` logical processors), **but tight on RAM** (`15.69 GB` total, **`4.98 GB` free at 68% load** during audit). Execution is **currently blocked** because Docker daemon is unreachable/stopped, CVAT/FFmpeg/VeraCrypt are not installed, host encryption status is unverified, and the project workspace resides **inside OneDrive**.

---

## 1. Verified Facts vs. Sandbox-Inaccessible Items

| Category | Item | Observed Value | Evidence Status |
|---|---|---|---|
| **OS / Edition** | Windows Build & Edition | `NT 10.0.26300.0` (`DISPLAY_VER=26H2`, `BUILD=26300.10253`), `EDITION=CoreSingleLanguage` *(Windows Home Single Language; registry `ProductName` reports `"Windows 10 Home Single Language"`, standard on Win11 `26300`)* | **VERIFIED** (registry) |
| **CPU** | Logical Processors / Family | **`12`** logical processors; `Intel64 Family 6 Model 154 Stepping 4, GenuineIntel` | **VERIFIED** (`Environment` + env) |
| **CPU** | Exact Marketing Model / Physical Cores | CIM `Win32_Processor` blocked (`Access to a CIM resource was not available`) | **INACCESSIBLE IN SANDBOX** |
| **RAM** | Total / Available / Load | **`15.69 GB` total**, **`4.98 GB` available**, **`68%` load** *(Win32 `GlobalMemoryStatusEx`)* | **VERIFIED** (Win32 API) |
| **Disk (`C:\`)** | Capacity / Free / FS | **`475.27 GB` total**, **`326.98 GB` free**, **NTFS** *(`System.IO.DriveInfo`)* | **VERIFIED** (`DriveInfo`) |
| **Repo Work Dir** | Current `training/dataset_work/` | **`1,274.71 MB` (~`1.24 GB`)** | **VERIFIED** |
| **OneDrive Path** | Workspace Path | **`C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI`** (`IN_ONEDRIVE_PATH=True`, `$env:OneDrive` set, `C:\Users\vamsi\OneDrive` exists) | **VERIFIED** |
| **OneDrive Sync** | Active OneDrive Process / Sync State | `Get-Process OneDrive` returned empty *(could be stopped OR hidden by sandbox process isolation)* | **INACCESSIBLE IN SANDBOX** |
| **Non-OneDrive Root** | `C:\SafeSite_Local_Data` | `False` (does not exist yet) | **VERIFIED** |
| **Docker Desktop** | Per-User Install | **`C:\Users\vamsi\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe`** = **`True`** (`C:\Program Files\Docker\...` = `False`) | **VERIFIED** |
| **Docker CLI** | Version | **`Docker version 29.10.2, build 57d3ebd`**; standalone `docker-compose.exe` **`v5.8.1`** *(note `docker compose` subcommand failed only because `.docker\config.json` returned `Access is denied` in sandbox)* | **VERIFIED** (partial plugin check blocked) |
| **Docker WSL Store** | `AppData\Local\Docker\wsl` | **`True`** (WSL2 backend directory exists) | **VERIFIED** |
| **Docker Daemon** | Named Pipe `\\.\pipe\docker_engine` | **`False`** (daemon stopped OR pipe hidden from sandbox) | **UNVERIFIED / STOPPED** |
| **WSL2 Distros** | `wsl -l -v` | `Wsl/E_ACCESSDENIED` | **INACCESSIBLE IN SANDBOX** |
| **CVAT** | `C:\cvat`, `<repo>\cvat`, `cvat-cli` | All **`False` / `MISSING`** | **VERIFIED** (not found in standard paths) |
| **CVAT Containers** | Existing Docker Containers/Images | Unreadable while Docker daemon pipe is unavailable | **INACCESSIBLE IN SANDBOX** |
| **Other Annotators** | `label-studio` | `MISSING` from PATH | **VERIFIED** |
| **FFmpeg / FFprobe** | PATH + `C:\ffmpeg\bin`, `C:\Program Files\ffmpeg\bin` | Both **`MISSING`** | **VERIFIED** |
| **Encryption Tools** | `VeraCrypt`, `gpg`, `7-Zip` | All **`MISSING`** (`C:\Program Files\VeraCrypt\VeraCrypt.exe` = `False`) | **VERIFIED** |
| **BitLocker / Device Encryption** | `Get-BitLockerVolume` / `manage-bde -status C:` | `CIM unavailable` / `ERROR: An attempt to access a required resource was denied` (requires elevated admin host shell) | **INACCESSIBLE IN SANDBOX** |
| **Package Manager** | `winget` | **`True`** (available on PATH if future install is approved) | **VERIFIED** |
| **Model Integrity** | `backend/storage/models/best.pt` | **`5,450,629` bytes**, SHA-256 **`6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`** | **VERIFIED** (unchanged) |

---

## 2. Encrypted-Volume Options Analysis (Without Modifying Security Settings)

Because the OS reports **`CoreSingleLanguage` (Windows Home edition)**:
- **Full BitLocker Drive Encryption & BitLocker To Go** management UI/controls are **not included** in Windows Home editions (Home supports automatic **Device Encryption** only when TPM/UEFI/account conditions are met — status unreadable in sandbox and does not provide separate mountable vault containers).
- **Recommended option (after approval):** **`VeraCrypt`** (free, open-source, audited **AES-256** encrypted file container stored **outside `OneDrive\`**, e.g., `C:\SafeSite_Local_Data\pilot_vault.vc`), because:
  1. Works natively on Windows Home without Microsoft account/cloud key escrow;
  2. Separates raw consented video (`pilot_vault.vc`) from signed consent PDFs (`consents_vault.vc`);
  3. Provides clean **cryptographic erasure** (destroying header/volume key) on retention expiry or withdrawal, avoiding SSD wear-leveling recovery risks.
- **Secondary fallback check (host admin shell):** Check Windows Settings → *Privacy & security* → *Device encryption* (or run `manage-bde -status C:` as Administrator) to verify whether the OS drive itself is encrypted for Docker/CVAT volumes.

---

## 3. Localhost-Only Self-Hosted CVAT Feasibility

| Resource | CVAT Minimum (No Nuclio Auto-Label) | Measured on This Host | Verdict |
|---|---|---|---|
| **Disk** | `10–15 GB` (images + DB + cache) + pilot vault | **`326.98 GB` free** on `C:\` | **PASS** |
| **CPU** | `4+` logical cores | **`12`** logical processors | **PASS** |
| **RAM** | **`4–8 GB` free** *(Server, Worker, UI, Postgres, Redis, OPA, Traefik; ClickHouse/Vector if enabled)* | **`15.69 GB` total / `4.98 GB` available** *(68% in use)* | **CONDITIONAL (TIGHT)** |
| **Localhost binding** | Bind `CVAT_HOST=127.0.0.1` + ports `127.0.0.1:8080:8080` only | Supported natively by CVAT `docker-compose.yml` | **PASS** |
| **No-cloud isolation** | Omit `serverless`/Nuclio + disable external telemetry + firewall egress on CVAT Docker network | Supported | **PASS** |

**Key RAM note:** With `4.98 GB` currently free, starting Docker Desktop + CVAT *without* closing heavy apps/IDEs will push Windows into heavy paging. Closing browsers/IDE tabs before annotation sessions and setting a conservative `.wslconfig` cap (e.g., `memory=6GB`, `swap=2GB`) makes localhost-only CVAT workable — **or** consider a lightweight offline single-process annotator if host RAM stays tight.

---

## 4. Storage Requirements Estimate

### 4.1 Pilot Footage & Annotation Data (`V01`: 6–8 clips × 20–45 s = 3–6 min)
| Item | Formula / Assumption | Estimated Size |
|---|---|---:|
| Raw H.264 MP4 (`1080p`, 8–15 Mbps) | `3–6 min × 60–113 MB/min` *(or ~2× if 20–25 Mbps)* | **`0.2 – 0.7 GB`** *(~`1.0 GB` worst case)* |
| Metadata/audio-stripped working MP4s | Remux (`-an -map_metadata -1 -c:v copy`); remove raw SD copy after SHA-256 verify | **`0.2 – 0.7 GB`** *(transient `2×`)* |
| `1 fps` extracted keyframes (`180–360` imgs) | `0.5–3 MB/frame` (JPG high-Q vs. lossless PNG) | **`0.1 – 1.1 GB`** |
| CVAT XML + YOLO `.txt` + manifests | Text annotations | **`< 0.05 GB`** |
| Private post-eval error-inspection crops | Selective frames | **`0.1 – 0.3 GB`** |
| **Pilot encrypted vault subtotal** | — | **`~0.6 – 3.0 GB`** |
| **Recommended `pilot_vault.vc` allocation** | Comfortable headroom | **`10 – 15 GB`** *(fixed)* |
| **Full benchmark scale (25–40 clips, 20–45 min)** | Linear extrapolation + safety margin | **`~4 – 18 GB` data (`25 – 50 GB` vault)** |

### 4.2 Infrastructure & Tooling Disk Budget (Outside Vault)
| Component | Estimated Disk |
|---|---:|
| Self-hosted CVAT Docker images + DB/Redis/Traefik volumes (CPU-only, no Nuclio) | **`8 – 15 GB`** |
| WSL2 Docker Desktop VHD growth buffer | **`5 – 10 GB`** |
| `ffmpeg` + `ffprobe` static build | **`0.2 – 0.4 GB`** |
| `VeraCrypt` | **`0.05 GB`** |
| **Total disk budget (infra + `15 GB` pilot vault)** | **`~28 – 40 GB`** *(~`9–12%` of `326.98 GB` free)* |

---

## 5. Non-Modification Confirmation
- Zero software installed, uninstalled, started, stopped, or configured.
- Zero encrypted volumes created; zero registry/BitLocker/OneDrive settings modified.
- Zero footage downloaded; zero access to `backend/.env` or secrets.
- `best.pt`, `training/dataset_work/`, MongoDB, and application source code remain untouched.
