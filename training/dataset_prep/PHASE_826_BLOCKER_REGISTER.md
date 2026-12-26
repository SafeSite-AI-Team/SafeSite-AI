# SafeSite AI — Phase 8.2.6 Infrastructure Blocker Register

**Date:** 2026-12-24  
**Scope:** Infrastructure & privacy blockers identified during strictly read-only Phase 8.2.6 audit. *(Cross-references legal/safety gaps `G1`, `G2`, `G6`, `G7` from [PHASE_825_PILOT_READINESS_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_PILOT_READINESS_REPORT.md).)*

---

| Blocker ID | Area | Issue / Exact Finding | Severity | Visibility Status | Unblocking Action (Requires Approval) |
|---|---|---|---|---|---|
| **INF-01** | **OneDrive Sync Risk** | Active workspace is inside **`C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI\`** (`$env:OneDrive` set; `C:\Users\vamsi\OneDrive` exists). Any raw consented footage saved under the repo risks automatic cloud sync. | **BLOCKER** | **VERIFIED** *(sync process state inaccessible in sandbox)* | Create `C:\SafeSite_Local_Data\` **outside `OneDrive\`** for encrypted vaults and local CVAT files. Never store raw consented videos inside the repo. |
| **INF-02** | **No Encrypted Vault / Home OS Edition** | OS is **`CoreSingleLanguage`** (Windows Home Single Language `26H2`, build `26300.10253`) — lacks full BitLocker management UI. `VeraCrypt`, `gpg`, and `7-Zip` are **not installed**. Device Encryption status (`manage-bde -status C:`) requires admin host shell. | **BLOCKER** | **VERIFIED** (edition/missing tools) · **INACCESSIBLE** (Device Encryption state) | Check Device Encryption in host admin shell; approve installing **VeraCrypt** and creating `pilot_vault.vc` (`15 GB`) + `consents_vault.vc` (`500 MB`) outside `OneDrive\`. |
| **INF-03** | **Docker Daemon Unavailable** | Docker Desktop is installed per-user (`%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe`), CLI `29.10.2`, Compose `v5.8.1`, WSL2 dir exists — but **`\\.\pipe\docker_engine` does not exist** and `wsl -l -v` returns `Wsl/E_ACCESSDENIED`. Existing containers cannot be inspected. | **HIGH** | **VERIFIED** (binary/pipe) · **INACCESSIBLE** (`.docker\config.json`, WSL distros, containers) | User verifies `wsl -l -v` in normal host shell; approve starting Docker Desktop and checking existing containers/images. |
| **INF-04** | **CVAT Not Installed** | `C:\cvat` = `False`, `<repo>\cvat` = `False`, `cvat-cli` = `MISSING`, `label-studio` = `MISSING`. | **HIGH** | **VERIFIED** (standard paths) · **INACCESSIBLE** (running containers) | After `INF-03`, approve deploying pinned self-hosted CVAT bound strictly to `127.0.0.1:8080` (no Nuclio/cloud connectors). |
| **INF-05** | **Tight Available RAM** | `15.69 GB` total RAM, **`4.98 GB` available (`68%` load)** at audit time. Full CVAT + WSL2 stack needs `4–8 GB` free RAM. | **MEDIUM-HIGH** | **VERIFIED** (Win32 `GlobalMemoryStatusEx`) | Close heavy apps/browsers/IDEs during annotation, cap WSL2 RAM via `.wslconfig` (`memory=6GB`, `swap=2GB`), and omit optional Nuclio/heavy analytics containers. Confirm idle RAM on host. |
| **INF-06** | **FFmpeg / FFprobe Missing** | Both `ffmpeg` and `ffprobe` are `MISSING` from PATH and common folders. | **MEDIUM** | **VERIFIED** | Approve installing `ffmpeg` + `ffprobe` (e.g., via `winget`, already available) for lossless `-an -map_metadata -1` stripping and `1 fps` keyframe extraction. |
| **INF-07** | **Non-Infrastructure Pilot Gaps (Carry-Over)** | Legal review of draft consent forms (`G1`), signed safety-supervisor checklist (`G2`), academic vs. commercial scope freeze (`G6`), and partner site recruitment (`G7`). | **BLOCKER** *(for real filming)* | Carried from Phase 8.2.5 | Resolve independently **before** recording any real construction worker or site. |

---

## Items That Are **NOT** Blockers (Verified Ready)
- **Disk space (`C:\`):** **`326.98 GB` free** out of `475.27 GB` (NTFS) — easily covers `~28–40 GB` total infra + `15 GB` pilot vault budget.
- **CPU:** **`12` logical processors** (`Intel64 Family 6 Model 154 Stepping 4, GenuineIntel`).
- **Package manager:** `winget` is available (`True`) for approved installations.
- **Model & baseline integrity:** `backend/storage/models/best.pt` (`5,450,629` B, SHA-256 `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`) unchanged.

---

**STOP GATE:** Zero changes were made. Approve which setup step(s) (e.g., Step 0 host check, Step 1 `VeraCrypt`, Step 2 `ffmpeg`, Steps 3–4 localhost-only CVAT) you want authorized next.
