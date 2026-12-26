# SafeSite AI — Phase 8.2.8 Step 0 Host Readiness Confirmation Report

**Date:** 2026-12-24  
**Execution context:** Normal Windows host context (non-sandboxed, unelevated `IS_ELEVATED_ADMIN=False`).  
**Mode:** Strictly read-only (**zero installs, zero downloads, zero folder/vault creations, zero service starts/stops, zero settings changes; `.env`, secrets, datasets, MongoDB, application code, and `best.pt` were NOT accessed or modified**).  
**Companion deliverable:** [PHASE_828_BLOCKER_REGISTER.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_828_BLOCKER_REGISTER.md)

---

## 1. Check-by-Check Verdict Summary

| # | Step 0 Check | Verdict | Exact Observed Host Result |
|---:|---|:---:|---|
| 1 | Available RAM & commit headroom | **`CONDITIONAL`** | `15.69 GB` total, **`5.02 GB` free (`68%` load)**, **`3.07 GB` commit free** (`C:\pagefile.sys` = `2,109 MB`). Closing Chrome/Edge/WhatsApp/IDE tabs can reclaim **`~2.5–4.6+ GB`** → reaching **`≥ 8 GB` free**. |
| 2 | CPU hardware virtualization status | **`PASS`** | **`12th Gen Intel(R) Core(TM) i5-1235U`** (`10` cores / `12` logical); **`HYPERVISOR_PRESENT=True`** (root-partition hypervisor active — explains masked WMI `VT_FIRMWARE=False` / `SLAT=False` flags). |
| 3 | `wsl --status` and `wsl -l -v` | **`PASS`** | Default distro: **`docker-desktop`** · Default version: **`2`** · State: **`Stopped`** · WSL 1 not supported (WSL 2 only — matches Docker Desktop/CVAT). |
| 4 | Docker Desktop daemon accessibility | **`BLOCKED`** | `DOCKER_PROC_COUNT=0`, **`\\.\pipe\docker_engine` = `False`** (daemon stopped; not started per read-only rule). `docker-users` group membership = **`False`** (verify access once started). |
| 5 | OneDrive sync status for `SafeSite_AI` | **`BLOCKED`** | **`ONEDRIVE_RUNNING=True`**, **`ONEDRIVE_PERSONAL_CONFIGURED=True`**, **`WORKSPACE_UNDER_USERFOLDER=True`**, `WORKSPACE_ATTRS=Directory, ReparsePoint`. **Confirmed actively inside a synced OneDrive Personal folder.** |
| 6 | Windows Device Encryption / BitLocker status | **`CONDITIONAL`** | `Get-BitLockerVolume` → **`Access denied`**; `manage-bde -status C:` → **requires administrative rights**; `PreventDeviceEncryption` registry = **`NOT_SET`**. Must verify via elevated shell or Windows *Settings*. |

---

## 2. Detailed Measured Evidence

### Check 1 — RAM, Commit Headroom & Top Memory Consumers (`CONDITIONAL`)
- **Physical RAM:** `15.69 GB` total · `10.67 GB` used (`68%`) · **`5.02 GB` free**.
- **Commit charge:** `17.75 GB` limit · `14.68 GB` used · **`3.07 GB` free**.
- **Pagefile:** `C:\pagefile.sys` — `AllocMB=2109` (`~2.06 GB`), `CurrMB=70`, `PeakMB=168` (minimal active paging).
- **Top process groups by Working Set** *(process names + WS only; zero command lines read)*:

| Process | Instances | Working Set | Reclaimable for CVAT Session? |
|---|---:|---:|---|
| `Antigravity IDE` | 13 | **`2,127.0 MB` (~`2.08 GB`)** | Yes *(close/minimize extra windows when annotating)* |
| `chrome` | 19 | **`1,907.1 MB` (~`1.86 GB`)** | Yes *(keep only 1 browser tab for `127.0.0.1:8080`)* |
| `svchost` | 97 | `1,860.3 MB` (~`1.82 GB`) | No (OS services) |
| `Memory Compression` | 1 | `1,239.5 MB` (~`1.21 GB`) | Partial *(shrinks automatically once apps close)* |
| `msedgewebview2` | 19 | `542.0 MB` | Partial |
| `msedge` | 8 | **`429.5 MB` (~`0.42 GB`)** | Yes |
| `agy` | 1 | `339.7 MB` | Partial |
| `powershell` | 5 | `327.3 MB` | Partial |
| `explorer` | 1 | `275.8 MB` | No |
| `MsMpEng` | 1 | `275.1 MB` | No (Defender) |
| `RuntimeBroker` | 9 | `224.6 MB` | No |
| `WhatsApp.Root` | 1 | **`220.5 MB` (~`0.22 GB`)** | Yes |

- **Sizing conclusion:** Closing `chrome` (most tabs) + `msedge` + `WhatsApp` + heavy `Antigravity IDE` windows frees **`~2.5–4.6+ GB`** (plus compressed pages), raising available RAM from **`5.02 GB` to `~8–9.5+ GB`**. That confirms a **`memory=5GB` (or `6GB` with apps closed) / `swap=2GB–4GB`** WSL2 cap is workable for localhost-only CPU CVAT — **but NOT while all current apps remain open**.

### Check 2 — CPU & Hardware Virtualization (`PASS`)
- **`CPU_NAME`:** `12th Gen Intel(R) Core(TM) i5-1235U` (`10` physical cores / `12` logical processors).
- **`HYPERVISOR_PRESENT`:** **`True`** (active hypervisor confirmed; Windows intentionally masks `VirtualizationFirmwareEnabled`, `SLAT`, and `VMMonitorModeExtensions` inside root-partition `Win32_Processor` queries when Hyper-V is running). Corroborated by healthy WSL 2 registration in Check 3.

### Check 3 — WSL Status & Distributions (`PASS`)
- `wsl --status`: `Default Distribution: docker-desktop` · `Default Version: 2` *(WSL 1 not supported — expected; Docker/CVAT require WSL 2)*.
- `wsl -l -v`: `* docker-desktop | Stopped | 2`.

### Check 4 — Docker Desktop Daemon Accessibility (`BLOCKED`)
- `DOCKER_PROC_COUNT = 0`, `DOCKER_PIPE_EXISTS = False` — Docker Desktop is stopped (not started per read-only rule).
- `WHOAMI_GROUPS_DOCKER = False` — note: per-user Docker Desktop (`4.103.0.249122`, Phase 8.2.7) typically configures access for the installing user, **but daemon access & existing container list remain unverified until started**.

### Check 5 — OneDrive Sync Status (`BLOCKED`)
- **`ONEDRIVE_RUNNING = True` (`1` instance)**
- **`ONEDRIVE_PERSONAL_CONFIGURED = True`**
- **`WORKSPACE_UNDER_USERFOLDER = True`** *(checked boolean only — no account email/ID read or printed)*
- **`WORKSPACE_ATTRS = Directory, ReparsePoint`**
- **Conclusion:** Confirmed **actively synced**. **Never** store raw consented construction-site footage, unblurred frames, or signed consent PDFs inside `C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI\`.

### Check 6 — Device Encryption / BitLocker Status (`CONDITIONAL`)
- Both `Get-BitLockerVolume -MountPoint C:` and `manage-bde -status C:` require **elevated Administrator rights** (this host check ran unelevated: `IS_ELEVATED_ADMIN=False`).
- `HKLM:\SYSTEM\CurrentControlSet\Control\BitLocker\PreventDeviceEncryption` is `NOT_SET`.
- **Action needed:** Check visually in Windows *Settings → Privacy & security → Device encryption* (or run `manage-bde -status C:` in an elevated PowerShell window). Regardless, `CoreSingleLanguage` (Windows Home) lacks full BitLocker management UI, making a separate **`VeraCrypt` AES-256 container outside `OneDrive\`** the preferred control for pilot media & consents.

---

## 3. Recommended Next Safe Action

1. **Quick manual 15-second check (zero installs):** Open Windows **Settings → Privacy & security → Device encryption** to confirm whether `C:` is already device-encrypted (important for Docker/CVAT disk volumes!).
2. **Next approved setup step (`Step 1` from Phase 8.2.6):** Approve:
   - Installing **`VeraCrypt`** (requires your manual UAC approval),
   - Creating **`C:\SafeSite_Local_Data\`** **outside `OneDrive\`**, and
   - Creating two AES-256 containers: **`pilot_vault.vc` (`15 GB`)** and **`consents_vault.vc` (`500 MB`)**.
3. **Follow-on steps (separate approvals):** Install `ffmpeg`/`ffprobe` (`Step 2`), create `%USERPROFILE%\.wslconfig` (`memory=5GB`, `swap=3GB` or `memory=6GB`, `swap=2GB` once heavy apps are closed) & start Docker Desktop (`Step 3`), then deploy localhost-only CVAT (`Step 4`) — keeping legal/consent/safety approvals (`G1`, `G2`, `G6`, `G7`) mandatory before recording any real worker or site.

**STOP GATE:** Zero changes were made. Awaiting your explicit approval before executing `Step 1` (or any other step).
