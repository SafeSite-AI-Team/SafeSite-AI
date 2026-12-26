# SafeSite AI — Phase 8.2.7 Host Readiness Blocker Register

**Date:** 2026-12-24  
**Scope:** Blockers & conditional risks surfaced during strictly read-only Phase 8.2.7 host verification.

---

| ID | Check Ref | Verdict | Severity | Issue / Verified Evidence | Resolution / Approval Gate |
|---|---|---|:---:|---|---|
| **HR-01** | Check 5 (OneDrive) | **`BLOCKED`** | **BLOCKER** | Workspace `C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI` sits inside `OneDrive` with `Directory, ReparsePoint` attributes. Process/registry sync state inaccessible in sandbox. | Never place consented raw footage under this repo. Provision `C:\SafeSite_Local_Data\` outside `OneDrive\` (requires approval). |
| **HR-02** | Check 4 (Docker Daemon) | **`BLOCKED`** | **HIGH** | Docker Desktop `4.103.0.249122` installed (`docker.exe` `29.10.2`, `docker-compose.exe` `v5.8.1`, `1,573 MB` WSL data), **but** `\\.\pipe\docker_engine` does not exist and `.docker\config.json` denied in sandbox; `docker-users` not in `whoami /groups`. | Confirm WSL distros first, then explicitly approve starting Docker Desktop and inspecting `docker ps -a` / daemon access. |
| **HR-03** | Check 1 & 8 (RAM & Swap) | **`CONDITIONAL`** | **HIGH** | `15.69 GB` total, **`4.99 GB` free (`68%` load)**, **`3.11 GB` commit free** (`~2.06 GB` pagefile). Sandbox hides other processes. Allocating `6 GB` WSL RAM right now risks severe paging/OOM. | User checks Task Manager after closing heavy apps to verify `≥ 8 GB` free RAM; then approve `.wslconfig` (`memory=5GB–6GB`, `swap=2GB–4GB`). |
| **HR-04** | Check 2 (Virtualization) | **`CONDITIONAL`** | **MEDIUM-HIGH** | `SLAT=True`, Hyper-V reg exists, WSL `3.0.5.0` & `1.54 GB` Docker WSL data present, but `PF_VIRT_FIRMWARE_ENABLED=False` (often masked by active Hyper-V) and `systeminfo`/CIM blocked in sandbox. | User confirms *Virtualization: Enabled* in Task Manager → *Performance* → *CPU*. |
| **HR-05** | Check 3 (WSL Status/Distros) | **`CONDITIONAL`** | **MEDIUM** | `wsl --version` verified (`3.0.5.0`, kernel `6.18.58.1-1`, WSLg `1.0.79`); `wsl --status` & `wsl -l -v` return `Wsl/E_ACCESSDENIED` in Low-IL sandbox. `.wslconfig` does not exist yet. | User runs `wsl --status` and `wsl -l -v` in normal host PowerShell. |
| **HR-06** | Check 6 (`C:\SafeSite_Local_Data`) | **`CONDITIONAL`** | **LOW-MEDIUM** | Folder absent. `C:\` ACL grants `Authenticated Users` `AppendData` (`CreateDirectories`), so normal Medium-IL host shell should succeed without UAC; untested (strictly read-only) and sandbox is Low-IL. | Create folder only when Step 1 is explicitly approved. |
| **HR-07** | Check 7 (`winget` Elevation) | **`CONDITIONAL`** | **MEDIUM** | `lalitha\Lalli` is UAC-filtered admin (`IS_ADMIN_TOKEN=False`); `winget` alias blocked in Low-IL sandbox. `Gyan.FFmpeg` typically user-scope; **`VeraCrypt` kernel driver requires UAC/admin**. | Run approved installs in normal host terminal; user approves UAC prompt for `VeraCrypt`. |
| **HR-08** | Carry-over (`G1`, `G2`, `G6`, `G7`) | **`BLOCKED`** *(for filming)* | **BLOCKER** | Draft consent/authorization forms not legally approved (`G1`), no signed safety-supervisor checklist (`G2`), academic vs. commercial scope open (`G6`), zero sites recruited (`G7`). | Complete independently before recording any real worker or site. |

---

**STOP GATE:** Zero modifications made. Awaiting user Step 0 host verification results and explicit approval before proceeding.
