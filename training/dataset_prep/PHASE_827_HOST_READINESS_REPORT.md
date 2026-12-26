# SafeSite AI — Phase 8.2.7 Host Readiness Verification Report

**Date:** 2026-12-24  
**Mode:** Strictly read-only host readiness check (**zero installs, zero downloads, zero service starts/stops, zero folder/vault creations, zero settings changes, zero access to `.env`/secrets, datasets, MongoDB, application code, or `best.pt`; CVAT not launched**).  
**Companion deliverable:** [PHASE_827_BLOCKER_REGISTER.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_827_BLOCKER_REGISTER.md)

---

## 1. Check-by-Check Verdict Summary

| # | Host Readiness Check | Verdict | One-Line Summary |
|---:|---|:---:|---|
| 1 | Current RAM, memory pressure & `≥ 8 GB` reclaimability | **`CONDITIONAL`** | `15.69 GB` total, **`4.99 GB` free** (`68%` load), **`3.11 GB` commit free**; reclaiming `≥ 8 GB` is plausible but unverified (process list isolated in sandbox). |
| 2 | Windows virtualization support & hardware VT enabled | **`CONDITIONAL`** | `SLAT=True`, Hyper-V registry exists, WSL `3.0.5.0` & `1.54 GB` Docker WSL data present; `PF_VIRT_FIRMWARE_ENABLED=False` (expected under an active hypervisor) — confirm in Task Manager. |
| 3 | WSL availability, version & installed distributions | **`CONDITIONAL`** | WSL **`3.0.5.0`** / Kernel **`6.18.58.1-1`** / WSLg **`1.0.79`** verified; `wsl --status` & `wsl -l -v` return `Wsl/E_ACCESSDENIED` in sandbox. |
| 4 | Docker Desktop install health & daemon access | **`BLOCKED`** | Installed (`4.103.0.249122`, CLI `29.10.2`, Compose `v5.8.1`), but **daemon pipe `\\.\pipe\docker_engine` does not exist**; `.docker\config.json` denied in sandbox; `docker-users` group not listed. |
| 5 | OneDrive workspace path & sync status | **`BLOCKED`** | Workspace sits **inside `C:\Users\vamsi\OneDrive\...`** with **`Directory, ReparsePoint`** NTFS attributes (cloud-sync indicator). Never store raw consented footage inside this repo. |
| 6 | Permission to create `C:\SafeSite_Local_Data` | **`CONDITIONAL`** | Folder does not exist (`False`); `C:\` ACL grants `Authenticated Users` `AppendData` (`CreateDirectories`) on normal host shell, **not test-created** and current sandbox token is Low-IL (`S-1-16-4096`). |
| 7 | Whether `winget` installs require Administrator approval | **`CONDITIONAL`** | User (`lalitha\Lalli`) is a UAC-filtered Administrator (`IS_ADMIN_TOKEN=False`). `Gyan.FFmpeg` (user-scope) typically needs no UAC; **`VeraCrypt` (kernel driver) ALWAYS requires UAC/admin**; `winget` alias blocked in sandbox. |
| 8 | Reasonableness of `6 GB` WSL RAM / `2 GB` swap limits | **`CONDITIONAL`** | **Reasonable *only* when idle Windows uses `≤ 5–6 GB`** (`≥ 8–10 GB` free). **Unsafe at current `4.99 GB` free / `3.11 GB` commit free** (pagefile is only `~2.06 GB`!). |

---

## 2. Detailed Evidence (Verified Facts vs. Sandbox Limits)

### Check 1 — RAM & Memory Pressure (`CONDITIONAL`)
- **Verified (`Win32 GlobalMemoryStatusEx`):**
  - Physical RAM: **`15.69 GB` total** · **`10.71 GB` used (`68%` load)** · **`4.99 GB` available**.
  - Commit limit (`RAM + pagefile`): **`17.75 GB` total** · **`3.11 GB` available** → pagefile is only **`~2.06 GB`** (`17.75 − 15.69`), and **`~14.64 GB` is currently committed**.
- **Inaccessible in sandbox:** Only **`2` processes** are visible (`powershell` `98.4 MB`, `Idle` `0 MB`) — browser, IDE, and background-app working sets are isolated from the sandbox.
- **Reclaimability assessment:** On a typical Windows 11 Home `15.69 GB` host (`~4–5 GB` OS baseline), closing heavy browsers/IDEs/Electron apps **can plausibly yield `8–11 GB` free**, **but cannot be confirmed** until inspected in Task Manager on the host.

### Check 2 — Virtualization Support (`CONDITIONAL`)
- **Verified:**
  - `PF_SLAT_PRESENT = True` (Second Level Address Translation supported).
  - `HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Virtualization` exists (`True`).
  - `AppData\Local\Docker\wsl` exists with **`2` files totaling `1,573 MB` (~`1.54 GB`)**, consistent with prior WSL2 Docker initialization.
  - `PF_VIRT_FIRMWARE_ENABLED = False` — **do not misinterpret as BIOS disabled!** When Hyper-V / Virtual Machine Platform is active, Windows masks the firmware VT bit in root-partition `IsProcessorFeaturePresent(21)`.
- **Inaccessible in sandbox:** `systeminfo` Hyper-V lines returned no accessible output; CIM is blocked. Confirm *Virtualization: Enabled* manually in Task Manager → *Performance* → *CPU*.

### Check 3 — WSL Availability, Version & Distros (`CONDITIONAL`)
- **Verified (`wsl --version` succeeded):**
  - `WSL version: 3.0.5.0` · `Kernel version: 6.18.58.1-1` · `WSLg version: 1.0.79` · `MSRDC: 1.2.7391` · `Direct3D: 1.611.1` · `Windows: 10.0.26300.10253`.
  - `%USERPROFILE%\.wslconfig` exists: **`False`** (no custom memory cap configured yet).
- **Inaccessible in sandbox:** Both `wsl --status` and `wsl -l -v` returned **`Wsl/E_ACCESSDENIED`** under the Low-IL sandbox token — installed distributions cannot be listed here.

### Check 4 — Docker Desktop Health & Daemon Access (`BLOCKED`)
- **Verified:**
  - Per-user install present: `%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe` (**`4.103.0.249122`**).
  - `resources\bin\docker.exe` (**`29.10.2`**, API `1.57`, Go `1.27.5`) and standalone `docker-compose.exe` (**`v5.8.1`**, verified Phase 8.2.6) exist.
  - `AppData\Local\Docker\wsl` has `2` files (`1,573 MB`).
  - **`\\.\pipe\docker_engine` = `False`**; `docker version` fails to connect (`The system cannot find the file specified`).
- **Inaccessible / noted:** `C:\Users\vamsi\.docker\config.json` returned `Access is denied`. `whoami /groups` does **not** list `docker-users` (per-user Docker Desktop may still grant access to the installing user — verify on normal host shell once started). Existing containers cannot be inspected until the daemon is accessible.

### Check 5 — OneDrive Workspace & Sync Status (`BLOCKED`)
- **Verified:**
  - Workspace path: **`C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI`** (`$env:OneDrive` = `C:\Users\vamsi\OneDrive`).
  - NTFS attributes on workspace directory: **`Directory, ReparsePoint`** (typical indicator of OneDrive Files On-Demand / cloud-synced folder).
- **Inaccessible in sandbox:** `OneDrive` process visibility is isolated (`False`), and `HKCU:\Software\Microsoft\OneDrive\Accounts\Personal` returned `False` in sandbox.
- **Safety ruling:** Treat the workspace as **cloud-synced** until proven otherwise — **never** place raw consented construction-site footage inside it.

### Check 6 — Permission to Create `C:\SafeSite_Local_Data` (`CONDITIONAL`)
- **Verified (no folder created!):**
  - `C:\SafeSite_Local_Data` exists: **`False`**.
  - Current account: **`lalitha\Lalli`** (`IS_ADMIN_TOKEN = False`, `Mandatory Label\Low Mandatory Level` `S-1-16-4096`; `BUILTIN\Administrators` present as **deny-only**, i.e., standard UAC-filtered administrator).
  - `C:\` NTFS ACLs (`Get-Acl C:\`):
    - `NT AUTHORITY\Authenticated Users`: `Allow | AppendData | None` *(grants subdirectory creation on `C:\` root!)* and `-536805376` (`Modify` minus `DeleteSubdirectoriesAndFiles`) inherited by created subfolders.
    - `BUILTIN\Users`: `Allow | ReadAndExecute, Synchronize`.
- **Assessment:** In a **normal Medium-IL host shell**, `lalitha\Lalli` **should** be able to create `C:\SafeSite_Local_Data` without UAC elevation. Inside the **Low-IL sandbox**, creation would be denied. Untested by design (strictly read-only).

### Check 7 — `winget` Administrator Approval Requirement (`CONDITIONAL`)
- **Verified:** `winget.exe` App Execution Alias exists at `C:\Users\vamsi\AppData\Local\Microsoft\WindowsApps\winget.exe`, but executing it from the Low-IL sandbox failed (`The file cannot be accessed by the system`).
- **Expected elevation requirement:**
  - **`Gyan.FFmpeg` (portable user-scope archive):** Typically installs under `%LOCALAPPDATA%\Microsoft\WinGet\` **without** administrator prompt.
  - **`IDRIX.VeraCrypt` (disk encryption driver):** Installs a Windows kernel driver → **ALWAYS requires Administrator / UAC approval**.

### Check 8 — Reasonableness of `6 GB` WSL RAM / `2 GB` Swap (`CONDITIONAL`)
- **Math on this `15.69 GB` host:**
  - **Current state (`4.99 GB` RAM free, `3.11 GB` commit free, `~2.06 GB` pagefile):** Allocating `6 GB` to WSL2 **would exceed free physical RAM AND risk exhausting commit charge** → heavy paging, UI freezes, or OOM kills.
  - **After closing heavy apps (`~9–11 GB` RAM free, typical Win11 baseline `~4–5 GB`):** `6 GB` WSL2 cap leaves `~4.7–5.7 GB` for Windows + browser tab + UI (`CVAT`), with `2 GB` swap backed by `C:\` (`326.98 GB` free) — **workable for CPU-only CVAT** (even safer: start at `memory=5GB`, `swap=3GB` or `4GB` if testing without optional ClickHouse/Vector containers!).
  - **Recommendation:** Before writing `.wslconfig`, verify actual idle RAM in Task Manager and confirm Windows automatic pagefile sizing is healthy (only `~2.06 GB` currently allocated!).

---

## 3. Recommended Next Setup Step, Risks & Required Approvals

### Recommended Next Step (Smallest Safe Step): **User Host-Side Read-Only Verification (`Step 0` — Zero Installs)**
Before approving any software install or `.wslconfig` change, run these **3 read-only checks in your normal (non-sandboxed) Windows terminal / Task Manager**:
1. Close heavy unused apps → check **Task Manager → Performance → Memory** (confirm **≥ 8 GB available**) and **CPU** (confirm **Virtualization: Enabled**).
2. Run **`wsl -l -v`** and **`wsl --status`** in a normal PowerShell window to confirm WSL2 distros (expected `docker-desktop` / `docker-desktop-data`).
3. Check **Windows Settings → Privacy & security → Device encryption** (or elevated `manage-bde -status C:`) and verify whether OneDrive actively syncs `Desktop`.

**Once Step 0 confirms `≥ 8 GB` idle RAM and `Virtualization: Enabled`, the next executable approval step is:**
- **Step 1:** Approve UAC installation of **`VeraCrypt`** (via `winget` or official signed installer) + creating **`C:\SafeSite_Local_Data\`** + provisioning `pilot_vault.vc` (`15 GB`) and `consents_vault.vc` (`500 MB`) **outside `OneDrive\`**.

### Risks & Required Approvals
| Risk | Mitigation | Approval Required |
|---|---|---|
| **UAC / kernel driver risk (`VeraCrypt`)** | Verify official installer hash/signature; keep recovery passphrase offline (never in repo/chat). | Explicit approval + manual UAC click. |
| **RAM exhaustion / paging during CVAT** | Verify `≥ 8 GB` idle RAM first; tune `.wslconfig` conservatively (`memory=5GB–6GB`, `swap=2GB–4GB`); omit Nuclio. | Explicit approval to create `.wslconfig` and start Docker Desktop. |
| **Accidental OneDrive cloud sync** | Store **all** real consented media exclusively in `C:\SafeSite_Local_Data\` (mounted `V:\` / `W:\`), never inside `OneDrive\`. | Confirmed workflow rule. |
| **Legal / safety readiness still open** | Do **not** film or collect real worker footage until Phase 8.2.5 `G1`–`G2` (approved consent forms + safety checklist) are signed. | Separate approval gate before any collection. |

---

## 4. Non-Modification Statement
No software was installed, downloaded, started, stopped, or configured. No folders, vaults, or settings files were created or changed. `.env`, secrets, datasets, MongoDB, application code, and `best.pt` were **not** accessed or modified. CVAT was not launched.

**STOP GATE:** Awaiting your Step 0 host check results and explicit approval before proceeding with any setup step.
